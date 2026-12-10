from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from contextlib import AsyncExitStack
from typing import Any

from agents import FunctionTool
from mcp import ClientSession
from mcp.client.stdio import stdio_client
from mcp.types import Tool as MCPTool

from ..tools.approval import request_tool_approval
from ..tools.resilience import malformed_arguments_message, repair_tool_arguments
from .schemas import MCPServerConfig

logger = logging.getLogger(__name__)


def _function_tool_name(server_name: str, tool_name: str) -> str:
    original = f"{server_name}\0{tool_name}"
    server = re.sub(r"[^A-Za-z0-9_-]", "_", server_name)
    tool = re.sub(r"[^A-Za-z0-9_-]", "_", tool_name)
    suffix = hashlib.sha256(original.encode("utf-8")).hexdigest()[:8]
    base = f"mcp_{server}_{tool}"
    return f"{base[:55]}_{suffix}"


class MCPServerConnection:
    def __init__(self, config: MCPServerConfig) -> None:
        self.config = config
        self.session: ClientSession | None = None
        self.tools: list[FunctionTool] = []
        self._worker_task: asyncio.Task | None = None
        self._ready: asyncio.Future[list[FunctionTool]] | None = None
        self._close_event: asyncio.Event | None = None
        self._lifecycle_lock = asyncio.Lock()

    async def _run(self) -> None:
        """Own the MCP stdio stack in one task for its entire lifetime."""
        stack = AsyncExitStack()
        try:
            streams = await stack.enter_async_context(
                stdio_client(self.config.to_stdio_params())
            )
            session = await stack.enter_async_context(
                ClientSession(streams[0], streams[1])
            )
            await asyncio.wait_for(session.initialize(), timeout=self.config.timeout)
            listed_tools = await asyncio.wait_for(
                session.list_tools(),
                timeout=self.config.timeout,
            )
            tools = [self._wrap_tool(tool) for tool in listed_tools.tools]
            names = [tool.name for tool in tools]
            if len(names) != len(set(names)):
                raise ValueError(
                    f"MCP server {self.config.name!r} returned colliding tool names"
                )
            self.session = session
            self.tools = tools
            self._ready.set_result(tools)
            logger.info(
                "MCP server %s connected with %d tools",
                self.config.name,
                len(self.tools),
            )
            # AnyIO cancel scopes must be exited by the task that entered them.
            # Waiting here also lets install happen in an agent's tool task while
            # the connection remains alive for subsequent model turns.
            await self._close_event.wait()
        except BaseException as exc:
            if not self._ready.done():
                self._ready.set_exception(exc)
            elif isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            elif self._close_event is not None and self._close_event.is_set():
                logger.debug("MCP server %s closed: %r", self.config.name, exc)
            else:
                logger.error(
                    "MCP server %s connection closed with an error: %r",
                    self.config.name,
                    exc,
                )
        finally:
            self.session = None
            self.tools = []
            await stack.aclose()

    async def connect(self) -> list[FunctionTool]:
        async with self._lifecycle_lock:
            if self.session is not None and self._worker_task is not None:
                if not self._worker_task.done():
                    return self.tools
            if self._worker_task is not None:
                await self._close_worker()
                self._reset_worker()
            self._close_event = asyncio.Event()
            self._ready = asyncio.get_running_loop().create_future()
            self._worker_task = asyncio.create_task(
                self._run(), name=f"mcp-server-{self.config.name}"
            )
        try:
            return await self._ready
        except BaseException:
            await self.close()
            raise

    def _wrap_tool(self, mcp_tool: MCPTool) -> FunctionTool:
        tool_name = _function_tool_name(self.config.name, mcp_tool.name)
        description = f"[{self.config.name}] {mcp_tool.description or mcp_tool.name}"

        async def invoke(_context: Any, raw_arguments: str) -> str:
            repaired_arguments = repair_tool_arguments(
                raw_arguments,
                mcp_tool.input_schema or {"type": "object", "properties": {}},
            )
            if repaired_arguments is None:
                return malformed_arguments_message(tool_name)
            if self.session is None:
                return json.dumps(
                    f"MCP server {self.config.name!r} is not connected. "
                    "Connect the server first or re-establish the connection."
                )

            # Parse arguments — be tolerant so one bad JSON payload never raises.
            try:
                arguments = json.loads(repaired_arguments)
            except json.JSONDecodeError as exc:
                return json.dumps(
                    f"MCP tool {tool_name!r} failed to parse arguments: {exc}. "
                    "Send valid JSON matching the tool's parameter schema and retry."
                )

            if not isinstance(arguments, dict):
                return json.dumps(
                    f"MCP tool {tool_name!r} expected a JSON object, "
                    f"got {type(arguments).__name__}. "
                    "Provide a JSON object (e.g. {{\"key\": \"value\"}}) and retry."
                )

            # Approval — on denial we return a plain message (no raise).
            if not await request_tool_approval(
                tool_name,
                arguments,
                description,
            ):
                return json.dumps(f"User denied the {tool_name} action.")

            # Call the MCP tool — any error from the remote side becomes a string,
            # never a Python exception that kills the turn.
            try:
                result = await asyncio.wait_for(
                    self.session.call_tool(mcp_tool.name, arguments),
                    timeout=self.config.timeout,
                )
            except asyncio.TimeoutError:
                return json.dumps(
                    f"MCP tool {tool_name!r} timed out after {self.config.timeout}s. "
                    "Try again with a shorter command or split the operation."
                )
            except Exception as exc:  # noqa: BLE001 — connection / protocol error
                return json.dumps(
                    f"MCP tool {tool_name!r} error: {exc}. "
                    "Check the server logs and retry."
                )

            # Remote reported an error — return the diagnostic text as a string.
            if result.is_error:
                details = "\n".join(
                    item.text for item in result.content if item.type == "text"
                )
                return json.dumps(
                    f"MCP tool {tool_name!r} failed: {details or 'no error details'}. "
                    "Inspect the error above, fix the inputs/code, and retry the tool."
                )

            texts = [
                item.text for item in result.content if item.type == "text"
            ]
            if texts:
                return "\n".join(texts)
            if result.structured_content is not None:
                return json.dumps(result.structured_content, ensure_ascii=True)
            return "(MCP tool returned no text content.)"

        schema = mcp_tool.input_schema or {"type": "object", "properties": {}}
        return FunctionTool(
            name=tool_name,
            description=description,
            params_json_schema=schema,
            on_invoke_tool=invoke,
            strict_json_schema=False,
            timeout_seconds=self.config.timeout,
        )

    def _reset_worker(self) -> None:
        self._worker_task = None
        self.session = None
        self.tools = []

    async def _close_worker(self) -> None:
        if self._worker_task is not None and self._close_event is not None:
            self._close_event.set()
            await self._worker_task

    async def close(self) -> None:
        async with self._lifecycle_lock:
            await self._close_worker()
            self._reset_worker()
