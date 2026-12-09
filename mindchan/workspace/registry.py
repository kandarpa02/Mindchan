from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from ..approvals.manager import ApprovalRequest, canonical_parameters, iso_time


class WorkspaceRegistry:
    def __init__(self, root: Path, user_id: str, workspace_id: str) -> None:
        self.root = root
        self.user_id = user_id
        self.workspace_id = workspace_id
        self.path = root / "registry.sqlite3"
        self._initialize()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self.connection() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS workspace_databases (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, workspace_id TEXT NOT NULL,
                    name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                    backend TEXT NOT NULL DEFAULT 'sqlite', relative_path TEXT NOT NULL,
                    schema_version INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, last_used_at TEXT,
                    UNIQUE(user_id, workspace_id, name)
                );
                CREATE TABLE IF NOT EXISTS database_migrations (
                    database_id TEXT NOT NULL, version INTEGER NOT NULL, name TEXT NOT NULL,
                    operations_json TEXT NOT NULL, applied_at TEXT NOT NULL,
                    PRIMARY KEY(database_id, version)
                );
                CREATE TABLE IF NOT EXISTS database_backups (
                    id TEXT PRIMARY KEY, database_id TEXT NOT NULL, relative_path TEXT NOT NULL,
                    reason TEXT NOT NULL, created_at TEXT NOT NULL, size_bytes INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS approval_requests (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, session_id TEXT,
                    operation TEXT NOT NULL, target TEXT NOT NULL, parameters_json TEXT NOT NULL,
                    parameters_hash TEXT NOT NULL, risk TEXT NOT NULL, impact TEXT NOT NULL,
                    status TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
                    decided_at TEXT, consumed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS database_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
                    user_id TEXT NOT NULL, database_id TEXT, operation TEXT NOT NULL,
                    target TEXT NOT NULL, parameters_hash TEXT NOT NULL, risk TEXT NOT NULL,
                    approval_id TEXT, outcome TEXT NOT NULL, detail TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS audit_user_time ON database_audit(user_id, created_at);
                """
            )

    def create_database(self, name: str, description: str, relative_path: str) -> dict:
        database_id = uuid.uuid4().hex
        now = iso_time()
        with self.connection() as db:
            db.execute(
                """INSERT INTO workspace_databases
                (id,user_id,workspace_id,name,description,relative_path,created_at,updated_at,last_used_at)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                (database_id, self.user_id, self.workspace_id, name, description,
                 relative_path, now, now, now),
            )
        return self.get_database(name)

    def get_database(self, name: str) -> dict:
        with self.connection() as db:
            row = db.execute(
                "SELECT * FROM workspace_databases WHERE user_id=? AND workspace_id=? AND name=?",
                (self.user_id, self.workspace_id, name),
            ).fetchone()
        if row is None:
            raise ValueError(f"Database '{name}' does not exist for this user and workspace.")
        return dict(row)

    def list_databases(self) -> list[dict]:
        with self.connection() as db:
            rows = db.execute(
                """SELECT id,name,description,backend,schema_version,created_at,updated_at,last_used_at
                FROM workspace_databases WHERE user_id=? AND workspace_id=? ORDER BY name""",
                (self.user_id, self.workspace_id),
            ).fetchall()
        return [dict(row) for row in rows]

    def touch_database(self, database_id: str) -> None:
        with self.connection() as db:
            db.execute(
                "UPDATE workspace_databases SET last_used_at=?,updated_at=? WHERE id=? AND user_id=? AND workspace_id=?",
                (iso_time(), iso_time(), database_id, self.user_id, self.workspace_id),
            )

    def delete_database(self, database_id: str) -> None:
        with self.connection() as db:
            db.execute(
                "DELETE FROM workspace_databases WHERE id=? AND user_id=? AND workspace_id=?",
                (database_id, self.user_id, self.workspace_id),
            )

    def record_backup(self, database_id: str, relative_path: str, reason: str, size: int) -> dict:
        backup_id = uuid.uuid4().hex
        with self.connection() as db:
            db.execute(
                "INSERT INTO database_backups VALUES (?,?,?,?,?,?)",
                (backup_id, database_id, relative_path, reason, iso_time(), size),
            )
        return {"id": backup_id, "path": relative_path, "reason": reason, "size_bytes": size}

    def record_migration(self, database_id: str, version: int, name: str, operations: list[dict]) -> None:
        with self.connection() as db:
            db.execute(
                "INSERT INTO database_migrations VALUES (?,?,?,?,?)",
                (database_id, version, name, canonical_parameters({"operations": operations}), iso_time()),
            )
            db.execute(
                "UPDATE workspace_databases SET schema_version=?,updated_at=? WHERE id=?",
                (version, iso_time(), database_id),
            )

    def list_migrations(self, database_id: str) -> list[dict]:
        with self.connection() as db:
            rows = db.execute(
                "SELECT * FROM database_migrations WHERE database_id=? ORDER BY version", (database_id,)
            ).fetchall()
        return [{**dict(row), "operations": json.loads(row["operations_json"])["operations"]} for row in rows]

    def create_approval(self, request: ApprovalRequest) -> None:
        with self.connection() as db:
            db.execute(
                """INSERT INTO approval_requests
                (id,user_id,session_id,operation,target,parameters_json,parameters_hash,risk,impact,status,created_at,expires_at)
                VALUES (?,?,?,?,?,?,?,?,?,'pending',?,?)""",
                (request.id, request.user_id, request.session_id, request.operation,
                 request.target, canonical_parameters(request.parameters), request.parameters_hash,
                 request.risk, request.impact, request.created_at, request.expires_at),
            )

    def set_approval_status(self, approval_id: str, status: str) -> None:
        with self.connection() as db:
            if status == "expired":
                db.execute(
                    "UPDATE approval_requests SET status='expired',decided_at=? WHERE id=? AND status='pending'",
                    (iso_time(), approval_id),
                )
            elif status == "cancelled":
                db.execute(
                    "UPDATE approval_requests SET status='cancelled',decided_at=? WHERE id=? AND status='pending'",
                    (iso_time(), approval_id),
                )
            else:
                db.execute(
                    "UPDATE approval_requests SET status=?,decided_at=? WHERE id=? AND status='pending'",
                    (status, iso_time(), approval_id),
                )

    def consume_approval(self, approval_id: str, user_id: str, operation: str,
                         target: str, fingerprint: str, now: str) -> bool:
        with self.connection() as db:
            cursor = db.execute(
                """UPDATE approval_requests SET status='consumed',consumed_at=?
                WHERE id=? AND user_id=? AND operation=? AND target=? AND parameters_hash=?
                  AND status='approved' AND consumed_at IS NULL AND expires_at>?""",
                (now, approval_id, user_id, operation, target, fingerprint, now),
            )
            return cursor.rowcount == 1

    def record_audit(self, user_id: str, operation: str, target: str, fingerprint: str,
                     risk: str, approval_id: str | None, outcome: str, detail: str = "",
                     database_id: str | None = None) -> None:
        with self.connection() as db:
            db.execute(
                """INSERT INTO database_audit
                (created_at,user_id,database_id,operation,target,parameters_hash,risk,approval_id,outcome,detail)
                VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (iso_time(), user_id, database_id, operation, target, fingerprint,
                 risk, approval_id, outcome, detail[:2000]),
            )

    def audit_history(self, limit: int = 100) -> list[dict]:
        with self.connection() as db:
            rows = db.execute(
                "SELECT * FROM database_audit WHERE user_id=? ORDER BY id DESC LIMIT ?",
                (self.user_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]
