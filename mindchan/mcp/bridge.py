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
        self._exit_stack: AsyncExitStack | None = None

    async def connect(self) -> list[FunctionTool]:
        if self.session is not None:
            return self.tools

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
        except BaseException:
            try:
                await stack.aclose()
            except BaseException:
                logger.exception("Failed to clean up MCP server %s", self.config.name)
            raise

        self._exit_stack = stack
        self.session = session
        self.tools = tools
        logger.info(
            "MCP server %s connected with %d tools",
            self.config.name,
            len(self.tools),
        )
        return self.tools

    def _wrap_tool(self, mcp_tool: MCPTool) -> FunctionTool:
        tool_name = _function_tool_name(self.config.name, mcp_tool.name)
        description = f"[{self.config.name}] {mcp_tool.description or mcp_tool.name}"

        async def invoke(_context: Any, raw_arguments: str) -> str:
            if self.session is None:
                raise RuntimeError(f"MCP server {self.config.name!r} is not connected")
            arguments = json.loads(raw_arguments)
            if not isinstance(arguments, dict):
                raise ValueError("MCP tool arguments must be a JSON object")
            if not await request_tool_approval(
                tool_name,
                arguments,
                description,
            ):
                return json.dumps(f"User denied the {tool_name} action.")

            result = await asyncio.wait_for(
                self.session.call_tool(mcp_tool.name, arguments),
                timeout=self.config.timeout,
            )
            if result.is_error:
                details = "\n".join(
                    item.text for item in result.content if item.type == "text"
                )
                raise RuntimeError(
                    f"MCP tool {tool_name!r} failed: {details or 'no error details'}"
                )

            texts = [
                item.text for item in result.content
                if item.type == "text"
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

    async def close(self) -> None:
        stack = self._exit_stack
        self._exit_stack = None
        self.session = None
        self.tools = []
        if stack is not None:
            await stack.aclose()
