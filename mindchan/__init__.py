"""Mindchan public SDK surface."""

from importlib.metadata import PackageNotFoundError, version

from .agents.workflow import MindchanClient
from .storage import (
    InMemorySession,
    InMemoryStore,
    SQLiteStore,
    StorageProvider,
    create_storage,
)
from .tools.base import create_tool

try:
    __version__ = version("mindchan")
except PackageNotFoundError:  # source checkout
    __version__ = "0.1.0"

__all__ = [
    "MindchanClient",
    "create_tool",
    "StorageProvider",
    "InMemoryStore",
    "SQLiteStore",
    "InMemorySession",
    "create_storage",
    "__version__",
]
