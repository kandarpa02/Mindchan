from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

from agents import FunctionTool

from .bridge import MCPServerConnection
from .schemas import MCPServerConfig

logger = logging.getLogger(__name__)


class MCPManager:
    def __init__(self, config_dir: str | Path | None = None) -> None:
        configured_dir = config_dir or os.environ.get("PARENTHEYS_MCP_CONFIG_DIR")
        self.config_dir = Path(configured_dir).expanduser() if configured_dir else (
            Path.home() / ".parentheys" / "mcp_servers"
        )
        self.connections: dict[str, MCPServerConnection] = {}
        self._all_tools: list[FunctionTool] = []

    def load_configs(self) -> list[MCPServerConfig]:
        if not self.config_dir.is_dir():
            logger.info("MCP config directory does not exist: %s", self.config_dir)
            return []

        configs: list[MCPServerConfig] = []
        seen_names: set[str] = set()
        for path in sorted(self.config_dir.glob("*.json")):
            try:
                config = MCPServerConfig.from_file(path)
                if not config.enabled:
                    logger.info("Skipping disabled MCP config: %s", config.name)
                    continue
                if config.name in seen_names:
                    raise ValueError(f"duplicate MCP server name {config.name!r}")
                seen_names.add(config.name)
                configs.append(config)
                logger.info("Loaded MCP config: %s", config.name)
            except (OSError, ValueError, TypeError) as exc:
                logger.error("Failed to load MCP config %s: %s", path, exc)
        return configs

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
        connection = self.connections.get(server_name)
        if connection is None:
            raise ValueError(f"MCP server {server_name!r} not found")

        self._all_tools = [
            tool for tool in self._all_tools if tool not in connection.tools
        ]
        await connection.close()
        try:
            tools = await connection.connect()
        except Exception:
            logger.exception("Failed to restart MCP server %s", server_name)
            raise
        self._all_tools.extend(tools)
        return list(tools)
