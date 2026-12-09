from __future__ import annotations

import asyncio
import os
import signal
import subprocess
from pathlib import Path

from pydantic import BaseModel, Field

from .system import trim_output
from ..workspace.paths import database_root


class ShellArgs(BaseModel):
    command: str = Field(min_length=1, max_length=100_000)
    workdir: str | None = Field(default=None, max_length=4096)
    timeout: int = Field(default=120, ge=1, le=3600)


def shell_invocation(command: str) -> list[str]:
    """Return a native shell command."""
    if os.name == "nt":
        # -Command executes the complete string and waits for native child
        # processes. PowerShell 5.1 treats a script piped on stdin as an
        # interactive session, so do not use -File - here.
        executable = (
            os.environ.get("MINDCHAN_POWERSHELL")
            or next(
                (
                    path
                    for path in (
                        r"C:\Program Files\PowerShell\7\pwsh.exe",
                        r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
                    )
                    if Path(path).is_file()
                ),
                "powershell.exe",
            )
        )
        return [executable, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", command]
    return [os.environ.get("SHELL") or "/bin/sh", "-c", command]


async def _terminate(process: asyncio.subprocess.Process) -> None:
    if process.returncode is not None:
        return
    try:
        if os.name == "nt":
            # CTRL_BREAK reaches PowerShell's foreground process tree when the
            # child was started in a new process group.
            process.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            os.killpg(process.pid, signal.SIGTERM)
    except (OSError, ProcessLookupError, AttributeError):
        process.terminate()
    try:
        await asyncio.wait_for(process.wait(), timeout=3)
    except (asyncio.TimeoutError, ProcessLookupError):
        try:
            if os.name != "nt":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
        except ProcessLookupError:
            pass
        await process.wait()


async def _process_output(process: asyncio.subprocess.Process) -> str:
    stdout, _ = await process.communicate()
    return stdout.decode("utf-8", errors="replace")


async def run_shell(args: ShellArgs) -> str:
    if "\x00" in args.command:
        return "Shell command was not started: it contains a null character."
    command = shell_invocation(args.command)
    cwd = (
        Path(args.workdir).expanduser()
        if args.workdir
        else Path(os.environ.get("MINDCHAN_WORKSPACE", ".")).expanduser()
    )
    try:
        cwd = cwd.resolve(strict=True)
    except OSError as exc:
        return f"Shell command was not started: invalid working directory: {exc}"
    if not cwd.is_dir():
        return f"Shell command was not started: not a directory: {cwd}"

    environment = os.environ.copy()
    # Preserve the existing protection for managed application databases even
    # though ordinary host programs and shell access are intentionally unrestricted.
    environment["MINDCHAN_PROTECTED_DB_ROOT"] = str(database_root())
    guard_path = str(Path(__file__).resolve().parent.parent / "workspace" / "guards")
    environment["PYTHONPATH"] = guard_path + os.pathsep + environment.get("PYTHONPATH", "")
    options = {}
    if os.name == "nt":
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            cwd=cwd,
            env=environment,
            stdin=None,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            **options,
        )
    except OSError as exc:
        raise RuntimeError(f"Shell command could not start: {exc}") from exc

    output_task = asyncio.create_task(_process_output(process))
    try:
        await asyncio.wait_for(process.wait(), timeout=args.timeout)
        output = await output_task
    except asyncio.TimeoutError:
        await _terminate(process)
        output = await output_task
        return f"Command timed out after {args.timeout} seconds and was terminated.\n{trim_output(output)}"
    except asyncio.CancelledError:
        await _terminate(process)
        await output_task
        raise
    return (
        f"Command completed with exit code {process.returncode}\n"
        f"{trim_output(output)}"
    )
