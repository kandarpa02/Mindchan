import threading
import time
import webbrowser

import typer
import uvicorn

from .dashboard import create_app

app = typer.Typer(no_args_is_help=True, help="Orbit assistant commands.")


@app.callback()
def main():
    """Manage Orbit assistant commands."""


@app.command()
def dashboard(
    port: int = typer.Option(3940, help="Dashboard port."),
    open_browser: bool = typer.Option(True, "--open/--no-open", help="Open the dashboard in your browser."),
):
    """Start the local Orbit chat dashboard."""
    url = f"http://127.0.0.1:{port}"
    typer.echo(f"Orbit dashboard: {url}")
    server = uvicorn.Server(
        uvicorn.Config(create_app(), host="127.0.0.1", port=port)
    )
    if open_browser:
        def open_when_ready():
            while not server.started and not server.should_exit:
                time.sleep(0.05)
            if server.started:
                webbrowser.open(url)

        threading.Thread(target=open_when_ready, daemon=True).start()
    server.run()
