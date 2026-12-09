from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

from agents import FunctionTool

from .bridge import MCPServerConnection
from .config import config_path, read_configs, remove_config, write_config
from .schemas import MCPServerConfig

logger = logging.getLogger(__name__)


class MCPManager:
    def __init__(self, config_dir: str | Path | None = None) -> None:
        configured_dir = config_dir or os.environ.get("MINDCHAN_MCP_CONFIG_DIR")
        self.config_dir = Path(configured_dir).expanduser() if configured_dir else (
            Path.home() / ".mindchan"
        )
        self.connections: dict[str, MCPServerConnection] = {}
        self._all_tools: list[FunctionTool] = []
        self._lifecycle_lock = asyncio.Lock()

    def load_configs(self) -> list[MCPServerConfig]:
        try:
            return read_configs(self.config_dir)
        except (OSError, ValueError, TypeError) as exc:
            logger.error("Failed to load MCP configuration: %s", exc)
            return []

    async def start_all(self) -> list[FunctionTool]:
        if self.connections:
            return self._all_tools

        for config in self.load_configs():
            connection = MCPServerConnection(config)
            self.connections[config.name] = connection
            try:
                self._all_tools.extend(await connection.connect())
            except Exception:
                logger.exception("Failed to connect to MCP server %s", config.name)
                try:
                    await connection.close()
                except Exception:
                    logger.exception("Failed to clean up MCP server %s", config.name)

        logger.info(
            "MCP manager started with %d tools from %d configured servers",
            len(self._all_tools),
            len(self.connections),
        )
        return self.get_tools()

    def get_tools(self) -> list[FunctionTool]:
        return list(self._all_tools)

    def get_tools_for_server(self, server_name: str) -> list[FunctionTool]:
        connection = self.connections.get(server_name)
        return list(connection.tools) if connection is not None else []

    async def stop_all(self) -> None:
        connections = list(self.connections.items())
        self.connections.clear()
        self._all_tools.clear()
        results = await asyncio.gather(
            *(connection.close() for _, connection in connections),
            return_exceptions=True,
        )
        for (name, _), result in zip(connections, results):
            if isinstance(result, BaseException):
                logger.error(
                    "Failed to stop MCP server %s",
                    name,
                    exc_info=(type(result), result, result.__traceback__),
                )
        logger.info("MCP manager stopped")

    async def restart_server(self, server_name: str) -> list[FunctionTool]:
        async with self._lifecycle_lock:
            connection = self.connections.get(server_name)
            if connection is None:
                config = next(
                    (item for item in self.load_configs() if item.name == server_name),
                    None,
                )
                if config is None:
                    raise ValueError(f"MCP server {server_name!r} not found")
                connection = MCPServerConnection(config)
                self.connections[server_name] = connection
            return await self._connect(connection)

    async def _connect(self, connection: MCPServerConnection) -> list[FunctionTool]:
        self._all_tools = [
            tool for tool in self._all_tools if tool not in connection.tools
        ]
        await connection.close()
        try:
            tools = await connection.connect()
        except Exception:
            logger.exception("Failed to connect to MCP server %s", connection.config.name)
            raise
        self._all_tools.extend(tools)
        return list(tools)

    async def install(self, config: MCPServerConfig) -> dict:
        """Persist a config and make its tools available without restarting."""
        async with self._lifecycle_lock:
            existing = self.connections.get(config.name)
            path = config_path(self.config_dir, config.name)
            backup = None
            if path.is_file():
                backup = await asyncio.to_thread(path.read_bytes)
            candidate = None
            candidate_tools = []
            result = {
                "name": config.name,
                "path": str(path),
                "connected": False,
                "tools": [],
            }
            try:
                if not config.enabled:
                    path = await asyncio.to_thread(write_config, self.config_dir, config)
                    result["path"] = str(path)
                    if existing is not None:
                        self._all_tools = [
                            tool for tool in self._all_tools if tool not in existing.tools
                        ]
                        await existing.close()
                        self.connections.pop(config.name, None)
                    result["message"] = "Configuration saved but disabled."
                    return result
                # Probe the new server before replacing a known-good config.
                # This prevents a failed update from losing a working integration.
                candidate = MCPServerConnection(config)
                candidate_tools = await candidate.connect()
                if existing is not None:
                    self._all_tools = [
                        tool for tool in self._all_tools if tool not in existing.tools
                    ]
                    await existing.close()
                self.connections[config.name] = candidate
                self._all_tools.extend(candidate_tools)
                path = await asyncio.to_thread(write_config, self.config_dir, config)
                result["path"] = str(path)
                tools = candidate_tools
            except Exception as exc:
                # A failed replacement must not silently remove a working server.
                # Probe candidates before replacing the active connection whenever
                # possible; if saving fails after activation, restore its config.
                if candidate is not None:
                    self._all_tools = [
                        tool for tool in self._all_tools if tool not in candidate_tools
                    ]
                    self.connections.pop(config.name, None)
                    await candidate.close()
                if backup is not None:
                    await asyncio.to_thread(path.write_bytes, backup)
                if existing is not None:
                    self.connections[config.name] = existing
                    if existing.session is None:
                        await self._connect(existing)
                    else:
                        self._all_tools = [
                            tool for tool in self._all_tools if tool not in existing.tools
                        ]
                        self._all_tools.extend(existing.tools)
                result["error"] = str(exc)
                result["message"] = (
                    "MCP installation failed; the previous configuration was restored."
                    if backup is not None else "MCP installation failed."
                )
                return result
            result.update({
                "connected": True,
                "tools": [tool.name for tool in tools],
                "message": "MCP server connected. Its tools are available in the next model turn.",
            })
            return result

    async def remove(self, server_name: str) -> bool:
        async with self._lifecycle_lock:
            connection = self.connections.pop(server_name, None)
            if connection is not None:
                self._all_tools = [
                    tool for tool in self._all_tools if tool not in connection.tools
                ]
                await connection.close()
            return await asyncio.to_thread(remove_config, self.config_dir, server_name)

    def server_status(self) -> list[dict]:
        statuses = []
        for config in self.load_configs():
            connection = self.connections.get(config.name)
            statuses.append({
                "name": config.name,
                "command": config.command,
                "args": config.args,
                "connected": connection is not None and connection.session is not None,
                "tools": [tool.name for tool in connection.tools] if connection else [],
            })
        return statuses
