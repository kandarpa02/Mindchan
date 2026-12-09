from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from .schemas import MCPServerConfig

logger = logging.getLogger(__name__)


def config_path(config_dir: Path, name: str | None = None) -> Path:
    return config_dir / "mcp.json"


def normalize_config(payload: dict, default_name: str | None = None) -> MCPServerConfig:
    """Accept Claude-style mcpServers JSON or a legacy named server."""
    data = dict(payload)
    servers = data.get("mcpServers")
    if servers is not None:
        if not isinstance(servers, dict) or len(servers) != 1:
            raise ValueError("Provide one MCP server configuration at a time.")
        name, entry = next(iter(servers.items()))
        if not isinstance(entry, dict):
            raise ValueError("MCP server configuration must be a JSON object.")
        data = {**entry, "name": name}
    if "name" not in data and default_name:
        data["name"] = default_name
    return MCPServerConfig.model_validate(data)


def configs_from_payload(payload: dict) -> list[MCPServerConfig]:
    """Read Claude's standard mcpServers object, plus legacy import formats."""
    if "mcpServers" in payload:
        servers = payload["mcpServers"]
        if not isinstance(servers, dict):
            raise ValueError("mcpServers must be a JSON object.")
        configs = []
        for name, entry in servers.items():
            if not isinstance(entry, dict):
                raise ValueError(f"MCP server {name!r} must be a JSON object.")
            configs.append(MCPServerConfig.model_validate({**entry, "name": name}))
        return configs
    if "servers" in payload:
        entries = payload["servers"]
    elif "name" in payload or "command" in payload:
        entries = [payload]
    else:
        raise ValueError("Configuration must contain an mcpServers object.")
    if not isinstance(entries, list):
        raise ValueError("servers must be a JSON array.")
    return [MCPServerConfig.model_validate(entry) for entry in entries]


def read_configs(config_dir: Path, include_disabled: bool = False) -> list[MCPServerConfig]:
    """Read the unified file and legacy per-server files without failing all."""
    configs = []
    seen = set()
    path = config_path(config_dir)
    if path.is_file():
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("mcp.json must contain a JSON object.")
        for config in configs_from_payload(payload):
            configs.append(config)
            seen.add(config.name)
    is_custom_dir = (
        os.environ.get("MINDCHAN_MCP_CONFIG_DIR")
        and Path(os.environ["MINDCHAN_MCP_CONFIG_DIR"]).expanduser() == config_dir
    )
    # Custom directories historically held per-server JSON files. The default
    # only reads its mcp.json and the legacy mcp_servers subdirectory.
    legacy_dirs = [config_dir] if is_custom_dir or config_dir.name == "mcp_servers" else []
    legacy_dir = config_dir / "mcp_servers"
    if legacy_dir != config_dir and legacy_dir.is_dir():
        legacy_dirs.append(legacy_dir)
    elif not path.is_file() and not is_custom_dir:
        # Explicitly constructed managers used to accept a directory containing
        # named configs. Preserve that fallback, but never scan the default
        # ~/.mindchan root when its unified file exists.
        legacy_dirs.append(config_dir)
    for legacy_root in dict.fromkeys(legacy_dirs):
        for legacy in sorted(legacy_root.glob("*.json")):
            if legacy.name == path.name:
                continue
            try:
                config = MCPServerConfig.from_file(legacy)
            except (OSError, ValueError, TypeError) as exc:
                logger.error("Failed to load MCP config %s: %s", legacy, exc)
                continue
            if config.name in seen:
                continue
            configs.append(config)
            seen.add(config.name)
    if not include_disabled:
        configs = [config for config in configs if config.enabled]
    return configs


def write_config(config_dir: Path, config: MCPServerConfig) -> Path:
    write_configs(config_dir, [*read_configs(config_dir, include_disabled=True), config])
    return config_path(config_dir)


def write_configs(config_dir: Path, configs: list[MCPServerConfig]) -> Path:
    """Atomically save all servers in the same Claude-compatible document."""
    by_name = {config.name: config for config in configs}
    if len(by_name) != len(configs):
        raise ValueError("Duplicate MCP server names are not allowed.")
    payload = {
        "mcpServers": {
            name: config.model_dump(mode="json", exclude={"name"})
            for name, config in sorted(by_name.items(), key=lambda item: item[0].casefold())
        }
    }
    destination = config_path(config_dir)
    config_dir.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    # Migrate legacy per-server files only after the complete unified document
    # is safely on disk. Never rewrite a legacy file in place: the old directory
    # remains available as a backup if migration needs to be inspected or undone.
    temporary.replace(destination)
    legacy_dir = (
        config_dir / "mcp_servers"
        if config_dir.name != "mcp_servers"
        else config_dir
    )
    if config_dir.name != "mcp_servers" and legacy_dir.is_dir():
        migrated = legacy_dir.with_name(f"{legacy_dir.name}-migrated-backup")
        if not migrated.exists():
            legacy_dir.rename(migrated)
    return destination


def remove_config(config_dir: Path, name: str) -> bool:
    configs = read_configs(config_dir, include_disabled=True)
    remaining = [config for config in configs if config.name != name]
    if len(remaining) == len(configs):
        return False
    write_configs(config_dir, remaining)
    return True
