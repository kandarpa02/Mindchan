import json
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
from .mcp.config import configs_from_payload, read_configs, write_configs

class _MCPGroup(typer.core.TyperGroup):
    def parse_args(self, ctx, args):
        if len(args) == 1 and args[0].lower().endswith(".json"):
            args = ["import", *args]
        return super().parse_args(ctx, args)


app = typer.Typer(no_args_is_help=True, help="Mindchan assistant commands.")
mcp_app = typer.Typer(no_args_is_help=True, help="Install and manage MCP servers.", cls=_MCPGroup)
app.add_typer(mcp_app, name="mcp")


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
        payload = json.loads(config_path.read_text(encoding="utf-8"))
        if isinstance(payload, list):
            configs = [MCPServerConfig.model_validate(entry) for entry in payload]
        elif isinstance(payload, dict):
            configs = (
                [MCPServerConfig.from_file(config_path)]
                if "command" in payload and "mcpServers" not in payload
                else configs_from_payload(payload)
            )
        else:
            raise ValueError("MCP configuration must be a JSON object.")
        if not configs:
            raise ValueError("No MCP servers found in configuration.")
        if not multiple and len(configs) != 1:
            raise ValueError("Provide exactly one server or use mcp-list.")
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


def _install_mcp_configs(configs: list[MCPServerConfig]) -> list[Path]:
    manager = MCPManager()
    try:
        existing = read_configs(manager.config_dir, include_disabled=True)
    except (OSError, ValueError) as exc:
        raise typer.BadParameter(f"Could not read installed MCP config: {exc}") from exc
    existing_names = {config.name.casefold() for config in existing}
    incoming_names = [config.name.casefold() for config in configs]
    if len(incoming_names) != len(set(incoming_names)):
        raise typer.BadParameter("MCP config list contains duplicate server names.")
    duplicates = sorted(existing_names.intersection(incoming_names))
    if duplicates:
        raise typer.BadParameter(
            f"MCP server already configured: {', '.join(duplicates)}"
        )
    try:
        destination = write_configs(manager.config_dir, [*existing, *configs])
    except OSError as exc:
        raise typer.BadParameter(f"Could not install MCP configs: {exc}") from exc
    return [destination for _ in configs]


@mcp_app.command("import", hidden=True)
def mcp_import(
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


@mcp_app.command("list")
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


@mcp_app.command(
    "add",
    context_settings={
        "allow_extra_args": True,
        "ignore_unknown_options": True,
        "allow_interspersed_args": True,
    },
)
def mcp_add(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="Name for the MCP server."),
    command: list[str] | None = typer.Argument(
        None,
        help="Executable and arguments after --, e.g. -- npx -y server-package",
        metavar="-- COMMAND [ARGS]...",
    ),
    env: list[str] = typer.Option(
        [],
        "--env",
        "-e",
        help="Environment variable NAME=VALUE; repeat for multiple values.",
    ),
    timeout: float = typer.Option(30.0, "--timeout", min=0.001),
    overwrite: bool = typer.Option(False, "--overwrite", help="Replace an existing server."),
) -> None:
    """Add an MCP server: mindchan mcp add sculta -- npx -y -p sculta-3d sculta-mcp"""
    argv = [*(command or []), *ctx.args]
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    while argv and argv[0] == "--":
        argv = argv[1:]
    if not argv:
        typer.echo(
            "Provide the executable after --, for example: "
            "mindchan mcp add sculta -- npx -y -p sculta-3d sculta-mcp",
            err=True,
        )
        raise typer.Exit(code=2)
    environment = {}
    for item in env:
        key, separator, value = item.partition("=")
        if not separator or not key:
            raise typer.BadParameter("--env expects NAME=VALUE.")
        environment[key] = value
    config = MCPServerConfig(
        name=name,
        command=argv[0],
        args=argv[1:],
        env=environment,
        timeout=timeout,
    )
    if overwrite:
        manager = MCPManager()
        existing = [
            item for item in read_configs(manager.config_dir, include_disabled=True)
            if item.name.casefold() != name.casefold()
        ]
        destination = write_configs(manager.config_dir, [*existing, config])
    else:
        destination = _install_mcp_configs([config])[0]
    typer.echo(f"Added MCP server '{name}' to {destination}.")
    typer.echo("Restart the Mindchan dashboard to connect to it.")


# Keep the original mcp-list command available without the mcp group prefix.
_original_mcp_list = mcp_list
app.command("mcp-list")(_original_mcp_list)
