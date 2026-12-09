"""Compatibility exports for approval audit records.

The concrete audit store is WorkspaceRegistry to keep approvals, database
identity, and execution outcomes in one transactional registry.
"""
from ..workspace.registry import WorkspaceRegistry

__all__ = ["WorkspaceRegistry"]
