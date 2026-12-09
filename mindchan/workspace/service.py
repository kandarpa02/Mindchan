from __future__ import annotations

import asyncio
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..approvals.manager import ApprovalManager, RISK_ORDER, RiskLevel, parameters_hash
from .paths import database_root, user_database_dir
from .registry import WorkspaceRegistry
from .sqlite_backend import SQLiteBackend

DATABASE_ACTIONS = {"create_database", "delete_database", "list_databases", "describe_database"}
SCHEMA_ACTIONS = {"list_tables", "describe_table", "create_table", "alter_table", "drop_table", "create_index", "drop_index"}
RECORD_ACTIONS = {"insert", "upsert", "query", "update", "delete", "count", "find_duplicates"}
READ_ACTIONS = {"list_databases", "describe_database", "list_tables", "describe_table", "list_migrations", "query", "count", "find_duplicates", "integrity_check"}
ALL_ACTIONS = DATABASE_ACTIONS | SCHEMA_ACTIONS | RECORD_ACTIONS | {
    "list_migrations", "apply_migration", "transaction", "backup", "vacuum", "analyze", "integrity_check",
}


def database_name(value: str) -> str:
    if not isinstance(value, str) or value != value.strip() or not 1 <= len(value) <= 63:
        raise ValueError("Database name must contain 1-63 characters without surrounding whitespace.")
    if any(character in value for character in ('/', '\\', '\x00')) or value in {".", ".."}:
        raise ValueError("Database name must be a logical name, not a path.")
    return value


def impact_for(operation: dict, risk: RiskLevel) -> str:
    action = operation["action"]
    table = operation.get("table", "")
    if action == "delete_database":
        return f"Permanently delete database '{operation.get('database')}', all records, and its registry entry. A pre-deletion backup is retained."
    if action == "drop_table":
        return f"Permanently drop table '{table}' and all of its rows. A database backup is created first."
    if action == "delete":
        scope = "all rows" if operation.get("all_rows") else "rows matching the supplied identifiers, filters, and limit"
        return f"Delete {scope} from '{table}'. A pre-deletion database backup is retained."
    if action == "update":
        return f"Modify rows matching the supplied identifiers, filters, and limit in '{table}'."
    if action in {"drop_index", "alter_table", "apply_migration", "transaction"}:
        return f"Apply {action.replace('_', ' ')} with potential schema or data loss. A backup is created for destructive changes."
    return f"Execute {action.replace('_', ' ')} on {table or operation.get('database', 'the selected workspace')}."


class WorkspaceDatabaseService:
    def __init__(
        self,
        user_id: str,
        workspace: Path,
        root: Path | None = None,
        session_id: str | None = None,
        registry: WorkspaceRegistry | None = None,
    ) -> None:
        self.user_id = user_id
        self.workspace = workspace.expanduser().resolve()
        self.root = (root or database_root(self.workspace)).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.root.relative_to(self.workspace)
        self.workspace_id = __import__("hashlib").sha256(str(self.workspace).encode()).hexdigest()[:16]
        self.registry = registry or WorkspaceRegistry(self.root, user_id, self.workspace_id)
        self.approvals = ApprovalManager(
            self.registry, user_id, session_id,
            timeout=int(os.getenv("MINDCHAN_APPROVAL_TIMEOUT", "300")),
            bulk_threshold=int(os.getenv("MINDCHAN_DB_BULK_THRESHOLD", "100")),
        )
        self._locks: dict[str, asyncio.Lock] = {}
        self._locks_guard = asyncio.Lock()

    def _metadata(self, name: str) -> dict:
        return self.registry.get_database(database_name(name))

    def _path(self, metadata: dict, *, require_file: bool = True) -> Path:
        relative = Path(metadata["relative_path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise PermissionError("Invalid database location in the workspace registry.")
        candidate = (self.root / relative).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise PermissionError("Database storage cannot leave the managed workspace root.") from exc
        current = self.root
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise PermissionError("Symbolic links are not allowed in workspace database storage.")
        if require_file and (not candidate.is_file() or candidate.is_symlink()):
            raise FileNotFoundError("The managed database file is missing or is not a regular file.")
        return candidate

    def _backend(self, metadata: dict) -> SQLiteBackend:
        if metadata["backend"] != "sqlite":
            raise ValueError(f"Backend '{metadata['backend']}' is not available in this installation.")
        return SQLiteBackend(self._path(metadata, require_file=False))

    async def _lock(self, database_id: str) -> asyncio.Lock:
        async with self._locks_guard:
            return self._locks.setdefault(database_id, asyncio.Lock())

    def _validate(self, operation: dict) -> None:
        action = operation["action"]
        if action not in ALL_ACTIONS:
            raise ValueError(f"Unsupported manage_database action: {action}")
        if action not in {"list_databases", "create_database"} and not operation.get("database"):
            raise ValueError("database is required for this action.")
        if action in (SCHEMA_ACTIONS | RECORD_ACTIONS) - {"list_tables"} and not operation.get("table"):
            raise ValueError("table is required for this action.")
        if action == "delete":
            if operation.get("all_rows"):
                if operation.get("ids") or operation.get("filters") or operation.get("limit") is not None:
                    raise ValueError("all_rows cannot be combined with ids, filters, or limit.")
            elif not operation.get("ids") and not operation.get("filters"):
                raise ValueError("delete requires ids, filters with a limit, or explicit all_rows=true.")
            elif not operation.get("ids") and operation.get("limit") is None:
                raise ValueError("Filtered deletion requires an explicit limit.")
        if action == "update" and not operation.get("ids") and not operation.get("filters"):
            raise ValueError("Unfiltered update is not supported; use explicit filters and an appropriate limit.")
        if action in {"apply_migration", "transaction"}:
            operations = operation.get("operations")
            if not operations:
                raise ValueError(f"{action} requires a non-empty operations list.")
            nested_actions = {
                "insert", "upsert", "query", "update", "delete", "count", "find_duplicates",
                "create_table", "alter_table", "drop_table", "create_index", "drop_index",
                "analyze", "integrity_check",
            }
            for nested in operations:
                if nested.get("action") not in nested_actions:
                    raise ValueError("Transactions support only schema, record, analyze, and integrity_check operations.")
                if nested.get("action") != "create_table" and not (nested.get("table") or operation.get("table")):
                    raise ValueError("Every nested operation requires a table.")
                nested_operation = {
                    **nested, "database": operation["database"],
                    "table": nested.get("table") or operation.get("table"),
                }
                if nested.get("action") in {"delete", "update"}:
                    self._validate(nested_operation)


    def _flatten(self, operation: dict) -> list[dict]:
        if operation["action"] in {"apply_migration", "transaction"}:
            return [{**nested, "database": operation["database"]} for nested in operation["operations"]]
        return [operation]

    def classify_risk(self, operation: dict) -> RiskLevel:
        self._validate(operation)
        highest: RiskLevel = "low"
        for nested in self._flatten(operation):
            action = nested["action"]
            risk: RiskLevel = "low"
            if action == "delete_database" or (action == "delete" and nested.get("all_rows")):
                risk = "critical"
            elif action in {"drop_table", "drop_index"}:
                risk = "high"
            elif action == "alter_table" and any(
                change.get("action") in {"drop_column", "change_column"}
                for change in nested.get("changes", [])
            ):
                risk = "high"
            elif action in {"delete", "update"}:
                bounded_ids = nested.get("ids") and len(nested["ids"]) <= self.approvals.bulk_threshold
                bounded_limit = nested.get("limit") is not None and nested["limit"] <= self.approvals.bulk_threshold
                risk = "medium" if bounded_ids or bounded_limit else "high"
            elif action not in READ_ACTIONS:
                risk = "medium"
            if RISK_ORDER[risk] > RISK_ORDER[highest]:
                highest = risk
        return highest

    def _approval_parameters(self, operation: dict, metadata: dict | None) -> dict:
        parameters = {key: value for key, value in operation.items() if key != "approval_id"}
        if metadata:
            parameters["database_id"] = metadata["id"]
        return parameters

    def _target(self, operation: dict, metadata: dict | None) -> str:
        database = metadata["id"] if metadata else operation.get("database", "workspace")
        return f"workspace://{self.user_id}/{database}" + (f"/{operation['table']}" if operation.get("table") else "")

    def _is_destructive(self, operation: dict) -> bool:
        return any(
            nested["action"] in {"drop_table", "drop_index", "delete"}
            or (nested["action"] == "alter_table" and any(change.get("action") in {"drop_column", "change_column"} for change in nested.get("changes", [])))
            for nested in self._flatten(operation)
        )

    async def _backup(self, metadata: dict, reason: str) -> dict:
        backend = self._backend(metadata)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        relative = Path("backups") / metadata["id"] / f"{stamp}-{uuid.uuid4().hex[:8]}-{reason}.sqlite3"
        destination = (self.root / relative).resolve()
        destination.relative_to(self.root)
        await asyncio.to_thread(backend.backup, destination)
        return self.registry.record_backup(metadata["id"], relative.as_posix(), reason, destination.stat().st_size)

    async def execute(self, operation: dict) -> dict:
        operation = dict(operation)
        self._validate(operation)
        action = operation["action"]
        if action == "list_databases":
            return {"databases": self.registry.list_databases()}
        metadata = None if action == "create_database" else self._metadata(operation["database"])
        risk = self.classify_risk(operation)
        parameters = self._approval_parameters(operation, metadata)
        target = self._target(operation, metadata)
        impact = impact_for(operation, risk)
        approval = await self.approvals.ensure(
            f"manage_database.{action}", target, parameters, risk, impact,
            approval_id=operation.get("approval_id"),
        )
        approval_id = approval.id if approval else None
        supplied_approval = operation.get("approval_id") is not None
        # Approval has succeeded; the id is not part of the operation executed by SQLite.
        operation = {key: value for key, value in operation.items() if key != "approval_id"}
        consumed_inline = supplied_approval
        try:
            if action == "create_database":
                if approval is not None and not supplied_approval:
                    self.approvals.consume_inline(approval)
                try:
                    result = await self._create_database(operation)
                except Exception:
                    if approval is not None:
                        self.approvals.release(approval, "execution_failed")
                    raise
                self.registry.record_audit(
                    self.user_id, f"manage_database.{action}", target, parameters_hash(parameters),
                    risk, approval_id, "executed", impact,
                )
                return result
            assert metadata is not None
            lock = await self._lock(metadata["id"])
            async with lock:
                # Re-resolve and consume immediately before any execution/backup.
                metadata = self._metadata(operation["database"])
                if metadata["id"] != parameters.get("database_id"):
                    raise PermissionError("Database identity changed after approval; request approval again.")
                self._path(metadata)
                if approval is not None and not supplied_approval:
                    self.approvals.consume_inline(approval)
                    consumed_inline = True
                backup = None
                if action in {"delete_database", "vacuum"} or self._is_destructive(operation):
                    backup = await self._backup(metadata, action)
                if action == "delete_database":
                    await asyncio.to_thread(self._backend(metadata).delete)
                    self.registry.delete_database(metadata["id"])
                    result = {"database": metadata["name"], "deleted": True, "backup": backup}
                elif action == "backup":
                    result = {"database": metadata["name"], "backup": await self._backup(metadata, "manual")}
                elif action == "describe_database":
                    result = {**{key: value for key, value in metadata.items() if key not in {"user_id", "workspace_id", "relative_path"}},
                              "tables": await asyncio.to_thread(self._backend(metadata).list_tables),
                              "path": ".cache/mindchan/workspace (managed location hidden; use the logical name)"}
                elif action == "list_tables":
                    result = {"tables": await asyncio.to_thread(self._backend(metadata).list_tables)}
                elif action == "describe_table":
                    result = await asyncio.to_thread(self._backend(metadata).describe_table, operation["table"])
                elif action == "list_migrations":
                    result = {"migrations": self.registry.list_migrations(metadata["id"])}
                elif action == "apply_migration":
                    migration = operation.get("migration") or {}
                    version = migration.get("version")
                    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
                        raise ValueError("Migration version must be a positive integer.")
                    existing = self.registry.list_migrations(metadata["id"])
                    if any(item["version"] == version for item in existing):
                        raise ValueError(f"Migration version {version} has already been applied.")
                    nested = [{**item, "table": item.get("table") or operation.get("table")} for item in operation["operations"]]
                    results = await asyncio.to_thread(self._backend(metadata).execute_operations, nested)
                    self.registry.record_migration(metadata["id"], version, migration.get("name", f"migration_{version}"), operation["operations"])
                    result = {"version": version, "applied": True, "results": results, "backup": backup}
                elif action == "transaction":
                    nested = [{**item, "table": item.get("table") or operation.get("table")} for item in operation["operations"]]
                    result = {"results": await asyncio.to_thread(self._backend(metadata).execute_operations, nested), "committed": True, "backup": backup}
                else:
                    results = await asyncio.to_thread(self._backend(metadata).execute_operations, [operation])
                    result = {**results[0], "backup": backup}
                if action not in READ_ACTIONS:
                    self.registry.touch_database(metadata["id"])
            self.registry.record_audit(
                self.user_id, f"manage_database.{action}", target, parameters_hash(parameters),
                risk, approval_id, "executed", impact, metadata["id"],
            )
            return {**result, "action": action, "database": metadata["name"], "risk": risk}
        except asyncio.CancelledError:
            if approval is not None and not consumed_inline:
                self.approvals.release(approval, "execution_cancelled")
            self.registry.record_audit(
                self.user_id, f"manage_database.{action}", target, parameters_hash(parameters),
                risk, approval_id, "cancelled", impact, metadata["id"] if metadata else None,
            )
            raise
        except Exception as exc:
            if approval is not None and not consumed_inline:
                self.approvals.release(approval, "execution_failed")
            self.registry.record_audit(
                self.user_id, f"manage_database.{action}", target, parameters_hash(parameters),
                risk, approval_id, "failed", str(exc), metadata["id"] if metadata else None,
            )
            raise

    async def _create_database(self, operation: dict) -> dict:
        name = database_name(operation["database"])
        directory = user_database_dir(self.root, self.user_id, self.workspace)
        directory.mkdir(parents=True, exist_ok=True)
        relative = directory.relative_to(self.root) / f"{uuid.uuid4().hex}.sqlite3"
        try:
            metadata = self.registry.create_database(name, operation.get("description", ""), relative.as_posix())
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"Database '{name}' already exists. Inspect and reuse it instead of creating a duplicate.") from exc
        try:
            backend = self._backend(metadata)
            await asyncio.to_thread(backend.create)
        except Exception:
            self.registry.delete_database(metadata["id"])
            backend_path = self._path(metadata)
            for suffix in ("", "-wal", "-shm"):
                candidate = Path(str(backend_path) + suffix)
                if candidate.exists():
                    candidate.unlink()
            raise
        return {"action": "create_database", "database": name, "id": metadata["id"],
                "backend": "sqlite", "created": True, "persistent": True}
