from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from ..tools.base import create_tool
from .config import normalize_config
from .manager import MCPManager


class ManageMCPArgs(BaseModel):
    action: Literal["list", "install", "remove", "restart"]
    config: dict | None = None
    name: str | None = None
    overwrite: bool = False


def build_manage_mcp_tool(manager: MCPManager):
    async def manage_mcp(args: ManageMCPArgs) -> dict:
        if args.action == "list":
            return {"servers": manager.server_status()}
        if args.action == "install":
            if not isinstance(args.config, dict):
                raise ValueError("Provide a JSON MCP server configuration.")
            config = normalize_config(args.config, default_name=args.name)
            if args.name and args.name != config.name:
                raise ValueError("The supplied MCP name conflicts with the configuration name.")
            name = config.name
            existing = {item.name for item in manager.load_configs()}
            if name in existing and not args.overwrite:
                raise ValueError(
                    f"MCP server {name!r} already exists. Inspect it and set "
                    "overwrite=true only when replacing it was requested."
                )
            return await manager.install(config)
        if not args.name:
            raise ValueError("Provide the MCP server name.")
        name = args.name
        if not name:
            raise ValueError("Provide the MCP server name.")
        if args.action == "remove":
            removed = await manager.remove(name)
            if not removed:
                raise ValueError(f"MCP server {name!r} is not configured.")
            return {"removed": True, "name": name}
        tools = await manager.restart_server(name)
        return {"name": name, "connected": True, "tools": [tool.name for tool in tools]}

    return create_tool(
        "manage_mcp",
        (
            "Install and manage Mindchan's own MCP servers without restarting. "
            "Use list to inspect configurations and tools; install with config "
            "containing name, command, args, env, enabled, and timeout to save "
            "and connect a server immediately; restart to retry a saved server; "
            "remove to disconnect and delete its config. A single mcpServers "
            "JSON entry is also accepted. Use ${ENVIRONMENT_VARIABLE} references "
            "for secrets, not literal credentials. Only install servers the user "
            "requested. Use the shell first for any package/runtime installation "
            "or setup steps required by the server. Report connection errors "
            "rather than claiming success. New MCP tools appear in the next model turn."
        ),
        ManageMCPArgs,
        manage_mcp,
        requires_approval=lambda args: args.action in {"install", "remove", "restart"},
        risk="high",
        target=lambda args: args.name or "MCP configuration",
    )
