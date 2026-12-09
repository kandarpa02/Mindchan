"""Public storage exports for Mindchan SDK consumers."""

from __future__ import annotations

from pathlib import Path

from .agents.storage import (
    InMemorySession,
    InMemoryStore,
    SQLiteStore,
    StorageProvider,
)


def create_storage(path: str | Path | None = None) -> StorageProvider:
    """Return in-memory storage when ``path`` is ``None``, else SQLite storage."""

    return InMemoryStore() if path is None else SQLiteStore(path)


__all__ = [
    "StorageProvider",
    "InMemoryStore",
    "SQLiteStore",
    "InMemorySession",
    "create_storage",
]
