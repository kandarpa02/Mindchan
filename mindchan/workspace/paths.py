from __future__ import annotations

import hashlib
import os
from pathlib import Path


def scoped_key(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def database_root(workspace: Path | None = None) -> Path:
    workspace = (workspace or Path(os.getenv("MINDCHAN_WORKSPACE", "."))).expanduser().resolve()
    configured = os.getenv("MINDCHAN_WORKSPACE_DB_ROOT")
    root = (
        Path(configured).expanduser().resolve()
        if configured
        else workspace / ".cache" / "mindchan" / "workspace"
    )
    try:
        root.relative_to(workspace)
    except ValueError as exc:
        raise ValueError("MINDCHAN_WORKSPACE_DB_ROOT must remain inside the Mindchan workspace.") from exc
    root.mkdir(parents=True, exist_ok=True)
    return root


def user_database_dir(root: Path, user_id: str, workspace: Path) -> Path:
    return root / "users" / scoped_key(user_id) / scoped_key(str(workspace.resolve()))


def is_protected_path(path: str | Path, root: Path | None = None) -> bool:
    try:
        candidate = Path(path).expanduser().resolve()
        protected = (root or database_root()).resolve()
        candidate.relative_to(protected)
        return True
    except (OSError, RuntimeError, ValueError):
        return False


def assert_not_protected(path: str | Path, root: Path | None = None) -> None:
    if is_protected_path(path, root):
        raise PermissionError(
            "Workspace database storage is protected. Use manage_database instead of file, shell, Python, or browser operations."
        )


def validate_command_paths(command: list[str], workspace: Path, root: Path | None = None) -> None:
    protected = (root or database_root(workspace)).resolve()
    for raw_token in command[1:]:
        if raw_token in {"-c", "--command", "/c", "-Command", "-encodedcommand", "-enc", "-e", "--eval"}:
            continue
        tokens = [raw_token]
        if "=" in raw_token:
            tokens.append(raw_token.split("=", 1)[1])
        for token in tokens:
            if not token or token.startswith("-"):
                continue
            candidate = Path(token).expanduser()
            if not candidate.is_absolute() and not any(part in token for part in ("/", "\\")):
                candidate = workspace / candidate
            elif not candidate.is_absolute():
                candidate = workspace / candidate
            try:
                resolved = candidate.resolve()
                resolved.relative_to(protected)
            except (OSError, RuntimeError, ValueError):
                continue
            raise PermissionError(
                "Commands cannot access protected workspace database storage. Use manage_database."
            )
