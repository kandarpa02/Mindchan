import hashlib
import json
import re
import threading
import time
import webbrowser
from pathlib import Path

import typer
import uvicorn
from pydantic import ValidationError

from .dashboard import DATABASE_PATH, create_app
from .agents.storage import SQLiteStore
from .mcp import MCPManager, MCPServerConfig

app = typer.Typer(no_args_is_help=True, help="Mindchan assistant commands.")


def _handle_expected_windows_disconnect(loop, context: dict) -> None:
    """Ignore the Proactor shutdown race after a peer forcibly closes a socket."""
    exception = context.get("exception")
    message = context.get("message", "")
    is_windows = getattr(loop, "_proactor", None) is not None
    if (
        is_windows
        and isinstance(exception, ConnectionResetError)
        and getattr(exception, "winerror", None) == 10054
        and "Fatal error on transport" in message
        and context.get("protocol") is not None
        and context.get("transport") is not None
    ):
        return

    loop.default_exception_handler(context)


def _dashboard_loop_factory():
    """Zero-argument loop factory called directly by asyncio.Runner via Uvicorn."""
    from uvicorn.loops.asyncio import asyncio_loop_factory

    loop = asyncio_loop_factory(use_subprocess=False)()
    loop.set_exception_handler(_handle_expected_windows_disconnect)
    return loop


# Uvicorn resolves this configured factory by import path.
@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    reset: bool = typer.Option(
        False,
        "--reset",
        help="Delete the dashboard database and create a fresh one.",
    ),
):
    """Manage Mindchan assistant commands."""
    if not reset:
        if ctx.invoked_subcommand is None:
            typer.echo(ctx.get_help())
        return

    database_path = DATABASE_PATH.expanduser().resolve()
    if not typer.confirm(
        f"Delete the dashboard database at {database_path} and create a fresh one? Close Mindchan first.",
        default=False,
    ):
        typer.echo("Reset cancelled.")
        raise typer.Exit()

    for path in (
        database_path.with_name(database_path.name + "-wal"),
        database_path.with_name(database_path.name + "-shm"),
        database_path.with_name(database_path.name + "-journal"),
        database_path,
    ):
        try:
            path.unlink()
        except FileNotFoundError:
            pass

    store = SQLiteStore(database_path)
    store.close()
    typer.echo(f"Created a fresh Mindchan database at {database_path}.")


@app.command()
def dashboard(
    host: str = typer.Option(
        "127.0.0.1",
        "--host",
        help="Host/IP to bind. Use 0.0.0.0 for LAN access.",
    ),
    port: int = typer.Option(3940, help="Dashboard port."),
    open_browser: bool = typer.Option(True, "--open/--no-open", help="Open the dashboard in your browser."),
):
    """Start the local Mindchan chat dashboard."""
    browser_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    if ":" in browser_host and not browser_host.startswith("["):
        browser_host = f"[{browser_host}]"
    url = f"http://{browser_host}:{port}"
    typer.echo(f"Mindchan dashboard: {url}")
    if host in {"0.0.0.0", "::"}:
        typer.echo("LAN mode: devices on your network can access Mindchan.")
        typer.echo("Only enable this on a trusted network; anyone who can reach it can use your profile and tools.")
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(allow_remote=(host not in {"127.0.0.1", "localhost", "::1"})),
            host=host,
            port=port,
            loop="mindchan.cli:_dashboard_loop_factory",
        )
    )

    if open_browser:
        def open_when_ready():
            while not server.started and not server.should_exit:
                time.sleep(0.05)
            if server.started:
                webbrowser.open(url)

        threading.Thread(target=open_when_ready, daemon=True).start()
    server.run()


def _read_mcp_configs(config_path: Path, multiple: bool) -> list[MCPServerConfig]:
    try:
        if not multiple:
            return [MCPServerConfig.from_file(config_path)]

        payload = json.loads(config_path.read_text(encoding="utf-8"))
        entries = payload.get("servers") if isinstance(payload, dict) else payload
        if not isinstance(entries, list) or not entries:
            raise ValueError(
                "A multi-server config must be a non-empty JSON array or an "
                "object with a non-empty 'servers' array."
            )
        configs = [MCPServerConfig.model_validate(entry) for entry in entries]
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
            for error in exc.errors(include_input=False)
        )
        raise typer.BadParameter(f"Invalid MCP configuration: {details}") from exc
    except (OSError, ValueError, TypeError) as exc:
        raise typer.BadParameter(
            f"Could not read MCP config {config_path}: {exc}"
        ) from exc

    names = [config.name.casefold() for config in configs]
    if len(names) != len(set(names)):
        raise typer.BadParameter("MCP config list contains duplicate server names.")
    return configs


def _mcp_config_filename(name: str) -> str:
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "server"
    suffix = hashlib.sha256(name.encode("utf-8")).hexdigest()[:8]
    return f"mindchan-mcp-{safe_name[:64]}-{suffix}.json"


def _install_mcp_configs(configs: list[MCPServerConfig]) -> list[Path]:
    manager = MCPManager()
    config_dir = manager.config_dir
    existing_names = {
        config.name.casefold() for config in manager.load_configs()
    }
    incoming_names = [config.name.casefold() for config in configs]
    if len(incoming_names) != len(set(incoming_names)):
        raise typer.BadParameter("MCP config list contains duplicate server names.")
    duplicates = sorted(existing_names.intersection(incoming_names))
    if duplicates:
        raise typer.BadParameter(
            f"MCP server already configured: {', '.join(duplicates)}"
        )

    destinations = [
        config_dir / _mcp_config_filename(config.name)
        for config in configs
    ]
    if any(path.exists() for path in destinations):
        raise typer.BadParameter(
            "An MCP config file already exists. Remove or edit it before importing."
        )

    try:
        config_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise typer.BadParameter(
            f"Could not create MCP config directory {config_dir}: {exc}"
        ) from exc

    created: list[Path] = []
    try:
        for config, destination in zip(configs, destinations):
            with destination.open("x", encoding="utf-8") as config_file:
                created.append(destination)
                config_file.write(config.model_dump_json(indent=2))
                config_file.write("\n")
    except OSError as exc:
        cleanup_errors = []
        for path in reversed(created):
            try:
                path.unlink()
            except OSError as cleanup_error:
                cleanup_errors.append(f"{path}: {cleanup_error}")
        details = f"Could not install MCP configs: {exc}"
        if cleanup_errors:
            details += f" Cleanup failed for: {'; '.join(cleanup_errors)}"
        raise typer.BadParameter(details) from exc
    return destinations


@app.command()
def mcp(
    config_file: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="JSON config for one MCP server.",
    ),
) -> None:
    """Add one MCP server config for the dashboard to load."""
    config = _read_mcp_configs(config_file, multiple=False)[0]
    destination = _install_mcp_configs([config])[0]
    typer.echo(f"Added MCP server '{config.name}' to {destination}.")
    typer.echo("Restart the Mindchan dashboard to connect to it.")


@app.command("mcp-list")
def mcp_list(
    configs_file: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="JSON array of MCP server configs or an object containing 'servers'.",
    ),
) -> None:
    """Add multiple MCP server configs from one JSON file."""
    configs = _read_mcp_configs(configs_file, multiple=True)
    destinations = _install_mcp_configs(configs)
    typer.echo(f"Added {len(destinations)} MCP server configs:")
    for config in configs:
        typer.echo(f"  {config.name}")
    typer.echo("Restart the Mindchan dashboard to connect to them.")
