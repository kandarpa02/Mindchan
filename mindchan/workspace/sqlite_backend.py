from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .backend import DatabaseBackend, column_definition as base_column_definition, identifier

FILTER_OPERATORS = {
    "eq": "=", "ne": "!=", "lt": "<", "lte": "<=", "gt": ">", "gte": ">=",
    "like": "LIKE", "in": "IN", "is_null": "IS NULL", "is_not_null": "IS NOT NULL",
    "=": "=", "!=": "!=", "<": "<", "<=": "<=", ">": ">", ">=": ">=",
}
READ_ACTIONS = {"query", "count", "find_duplicates"}


def json_value(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"base64": __import__("base64").b64encode(value).decode("ascii")}
    return value


def normalize_value(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return int(value)
    return value


def system_identifier(value: str) -> str:
    """Quote an identifier read from sqlite_master, including SQLite auto-indexes."""
    if not isinstance(value, str) or '"' in value or "\x00" in value:
        raise ValueError("Invalid schema identifier returned by SQLite.")
    return '"' + value + '"'


class SQLiteBackend(DatabaseBackend):
    backend_name = "sqlite"

    def __init__(self, path: Path) -> None:
        self.path = path

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def create(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.execute("PRAGMA journal_mode = WAL")

    def delete(self) -> None:
        with self._connection() as db:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        for suffix in ("", "-wal", "-shm"):
            candidate = Path(str(self.path) + suffix)
            if candidate.exists():
                candidate.unlink()

    def list_tables(self) -> list[dict]:
        with self._connection() as db:
            rows = db.execute(
                "SELECT name, type FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            result = []
            for row in rows:
                count = None
                if row["type"] == "table":
                    count = db.execute(f"SELECT COUNT(*) FROM {system_identifier(row['name'])}").fetchone()[0]
                result.append({"name": row["name"], "type": row["type"], "row_count": count})
            return result

    def describe_table(self, table: str) -> dict:
        quoted = identifier(table, "table name")
        with self._connection() as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone():
                raise ValueError(f"Table '{table}' does not exist.")
            columns = [dict(row) for row in db.execute(f"PRAGMA table_info({quoted})")]
            foreign_keys = [dict(row) for row in db.execute(f"PRAGMA foreign_key_list({quoted})")]
            indexes = []
            for row in db.execute(f"PRAGMA index_list({quoted})"):
                item = dict(row)
                item["columns"] = [
                    value["name"] for value in db.execute(f"PRAGMA index_info({system_identifier(row['name'])})")
                ]
                indexes.append(item)
            create_row = db.execute("SELECT sql FROM sqlite_master WHERE name=?", (table,)).fetchone()
            count = db.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0]
        return {"name": table, "columns": columns, "foreign_keys": foreign_keys,
                "indexes": indexes, "row_count": count, "sql": create_row["sql"]}

    def _where(self, filters: list[dict] | None, ids: list | None,
               match: str = "all", table: str | None = None) -> tuple[str, list]:
        clauses: list[str] = []
        values: list = []
        for item in filters or []:
            column = identifier(item.get("column", ""), "filter column")
            operator = FILTER_OPERATORS.get(item.get("op", "eq"))
            if operator is None:
                raise ValueError("Unsupported filter operator.")
            value = item.get("value")
            if operator in {"IS NULL", "IS NOT NULL"}:
                clauses.append(f"{column} {operator}")
            elif operator == "IN":
                if not isinstance(value, list) or not value or len(value) > 1000:
                    raise ValueError("IN filters require 1-1000 values.")
                clauses.append(f"{column} IN ({','.join('?' for _ in value)})")
                values.extend(normalize_value(entry) for entry in value)
            else:
                clauses.append(f"{column} {operator} ?")
                values.append(normalize_value(value))
        if ids is not None:
            if not ids or len(ids) > 1000 or not all(isinstance(value, int) and not isinstance(value, bool) for value in ids):
                raise ValueError("ids must contain 1-1000 integer rowids.")
            clauses.append(f"rowid IN ({','.join('?' for _ in ids)})")
            values.extend(ids)
        if not clauses:
            return "", []
        joiner = " OR " if match == "any" else " AND "
        return " WHERE " + joiner.join(f"({clause})" for clause in clauses), values

    def _order(self, order_by: list[dict] | None) -> str:
        if not order_by:
            return ""
        parts = []
        for item in order_by:
            direction = str(item.get("direction", "asc")).upper()
            if direction not in {"ASC", "DESC"}:
                raise ValueError("Order direction must be asc or desc.")
            parts.append(f"{identifier(item.get('column', ''), 'order column')} {direction}")
        return " ORDER BY " + ", ".join(parts)

    @staticmethod
    def _limit(value: int | None, default: int = 50) -> int:
        value = default if value is None else value
        if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 1000:
            raise ValueError("limit must be an integer from 1 to 1000.")
        return value

    def _create_table(self, db: sqlite3.Connection, operation: dict) -> dict:
        table = identifier(operation.get("table", ""), "table name")
        columns = operation.get("columns") or []
        if not columns or len(columns) > 100:
            raise ValueError("create_table requires 1-100 columns.")
        primary_keys = [column["name"] for column in columns if column.get("primary_key")]
        definitions = [
            column_definition({**column, "primary_key": False} if len(primary_keys) > 1 else column)
            for column in columns
        ]
        if len(primary_keys) > 1:
            definitions.append("PRIMARY KEY (" + ",".join(identifier(key) for key in primary_keys) + ")")
        db.execute(
            f"CREATE TABLE {'IF NOT EXISTS ' if operation.get('if_not_exists') else ''}{table} ({','.join(definitions)})"
        )
        return {"table": operation["table"], "created": True}

    def _create_index(self, db: sqlite3.Connection, operation: dict) -> dict:
        index = operation.get("index") or {}
        name = identifier(index.get("name", ""), "index name")
        table = identifier(operation.get("table", ""), "table name")
        columns = index.get("columns") or []
        if not columns:
            raise ValueError("create_index requires columns.")
        db.execute(
            f"CREATE {'UNIQUE ' if index.get('unique') else ''}INDEX {name} ON {table} "
            f"({','.join(identifier(column, 'index column') for column in columns)})"
        )
        return {"index": index["name"], "created": True}

    def _rebuild_table(self, db: sqlite3.Connection, table_name: str, new_name: str,
                       columns: list[dict], copy_map: dict[str, str]) -> None:
        old = identifier(table_name)
        temporary_name = f"_mindchan_rebuild_{uuid.uuid4().hex[:10]}"
        temporary = identifier(temporary_name)
        primary_keys = [column["name"] for column in columns if column.get("primary_key")]
        definitions = [
            column_definition({**column, "primary_key": False} if len(primary_keys) > 1 else column)
            for column in columns
        ]
        # Rebuild all indexes/triggers after the original table has been replaced.
        schema_rows = db.execute(
            "SELECT type,name,sql FROM sqlite_master WHERE tbl_name=? AND sql IS NOT NULL AND type IN ('index','trigger')",
            (table_name,),
        ).fetchall()
        if len(primary_keys) > 1:
            definitions.append("PRIMARY KEY (" + ",".join(identifier(key) for key in primary_keys) + ")")
        db.execute(f"CREATE TABLE {temporary} ({','.join(definitions)})")
        new_columns = [column["name"] for column in columns]
        destinations = []
        sources = []
        for destination in new_columns:
            if destination in copy_map:
                destinations.append(identifier(destination))
                sources.append(identifier(copy_map[destination]))
        if destinations:
            db.execute(
                f"INSERT INTO {temporary} ({','.join(destinations)}) SELECT {','.join(sources)} FROM {old}"
            )
        db.execute(f"DROP TABLE {old}")
        db.execute(f"ALTER TABLE {temporary} RENAME TO {identifier(new_name)}")
        for row in schema_rows:
            sql = row["sql"]
            if new_name == table_name:
                db.execute(sql)
            else:
                pattern = re.compile(rf"\bON\s+([\"`\[]?){re.escape(table_name)}\1", re.IGNORECASE)
                db.execute(pattern.sub(f'ON "{new_name}"', sql))

    def _alter_table(self, db: sqlite3.Connection, operation: dict) -> dict:
        table_name = operation.get("table", "")
        quoted = identifier(table_name)
        changes = operation.get("changes") or []
        if len(changes) != 1:
            raise ValueError("Each alter_table operation must contain exactly one schema change.")
        change = changes[0]
        action = change.get("action")
        if action == "add_column":
            db.execute(f"ALTER TABLE {quoted} ADD COLUMN {column_definition(change.get('column') or {})}")
        elif action == "rename_table":
            new_name = identifier(change.get("new_name", ""), "new table name")
            db.execute(f"ALTER TABLE {quoted} RENAME TO {new_name}")
        elif action in {"rename_column", "drop_column", "change_column"}:
            current = [dict(row) for row in db.execute(f"PRAGMA table_info({quoted})")]
            if not current:
                raise ValueError(f"Table '{table_name}' does not exist.")
            columns = []
            copy_map = {}
            for row in current:
                name = row["name"]
                # UNIQUE column constraints are emitted through their auto-indexes.
                unique = any(
                    index["origin"] == "u" and len(index_columns) == 1 and index_columns[0] == name
                    for index in db.execute(f"PRAGMA index_list({quoted})").fetchall()
                    for index_columns in [[entry["name"] for entry in db.execute(
                        f"PRAGMA index_info({system_identifier(index['name'])})"
                    ).fetchall()]]
                )
                new = {
                    "name": name, "type": row["type"] or "TEXT", "not_null": bool(row["notnull"]),
                    "primary_key": bool(row["pk"]), "default": row["dflt_value"], "unique": unique,
                }
                # PRAGMA defaults are already SQL literals and must not be quoted again.
                if new["default"] is not None:
                    new["default"] = _DefaultSQL(row["dflt_value"])
                if action == "drop_column" and name == change.get("column"):
                    if len(current) == 1:
                        raise ValueError("Cannot drop the only column in a table.")
                    continue
                if action == "rename_column" and name == change.get("column"):
                    copy_map[change.get("new_name", "")] = name
                    new["name"] = change.get("new_name", "")
                elif action == "change_column" and name == change.get("column"):
                    replacement = change.get("column_definition") or {}
                    new.update(replacement)
                    new["name"] = name
                else:
                    copy_map[new["name"]] = name
                if action == "rename_column" and name == change.get("column"):
                    pass
                else:
                    copy_map[new["name"]] = name
                columns.append(new)
            for column in columns:
                if column.get("primary_key") and sum(1 for item in current if item["pk"]) == 1:
                    column["autoincrement"] = "AUTOINCREMENT" in (db.execute(
                        "SELECT sql FROM sqlite_master WHERE name=?", (table_name,)
                    ).fetchone()[0] or "").upper()
            self._rebuild_table(db, table_name, table_name, columns, copy_map)
        else:
            raise ValueError(f"Unsupported schema change: {action}")
        return {"table": table_name, "altered": True, "action": action}

    def _write_values(self, values: dict) -> tuple[list[str], list]:
        if not isinstance(values, dict) or not values or len(values) > 100:
            raise ValueError("A non-empty record/value object with at most 100 fields is required.")
        names = [identifier(name, "column name") for name in values]
        return names, [normalize_value(value) for value in values.values()]

    def _execute(self, db: sqlite3.Connection, operation: dict) -> dict:
        action = operation.get("action")
        if action == "create_table":
            return self._create_table(db, operation)
        if action == "alter_table":
            return self._alter_table(db, operation)
        if action == "drop_table":
            db.execute(f"DROP TABLE {identifier(operation.get('table', ''), 'table name')}")
            return {"table": operation["table"], "dropped": True}
        if action == "create_index":
            return self._create_index(db, operation)
        if action == "drop_index":
            index = operation.get("index") or {}
            db.execute(f"DROP INDEX {identifier(index.get('name', ''), 'index name')}")
            return {"index": index["name"], "dropped": True}
        if action in {"insert", "upsert"}:
            records = operation.get("records") or ([operation["values"]] if operation.get("values") else [])
            if not records or len(records) > 1000:
                raise ValueError("insert requires 1-1000 records.")
            names, _ = self._write_values(records[0])
            if any(list(record) != list(records[0]) for record in records):
                raise ValueError("Every inserted record must have the same fields in the same order.")
            values = [normalize_value(value) for record in records for value in record.values()]
            table = identifier(operation.get("table", ""), "table name")
            placeholders = f"({','.join('?' for _ in names)})"
            sql = f"INSERT INTO {table} ({','.join(names)}) VALUES "
            sql += ",".join(placeholders for _ in records)
            conflict = operation.get("conflict")
            if action == "upsert" and not conflict:
                conflict = "update"
            if conflict:
                keys = operation.get("conflict_keys") or []
                if not keys:
                    raise ValueError("Conflict handling requires conflict_keys matching a unique constraint.")
                target = f"({','.join(identifier(key, 'conflict key') for key in keys)})"
                if conflict == "ignore":
                    sql += f" ON CONFLICT {target} DO NOTHING"
                elif conflict == "update":
                    update_columns = [name for name in records[0] if name not in keys]
                    if not update_columns:
                        sql += f" ON CONFLICT {target} DO NOTHING"
                    else:
                        sql += f" ON CONFLICT {target} DO UPDATE SET " + ",".join(
                            f"{identifier(name)}=excluded.{identifier(name)}" for name in update_columns
                        )
                elif conflict != "error":
                    raise ValueError("conflict must be error, ignore, or update.")
            cursor = db.execute(sql, values)
            return {"inserted_or_updated": len(records), "affected_rows": cursor.rowcount,
                    "last_rowid": cursor.lastrowid}
        if action == "query":
            where, values = self._where(operation.get("filters"), operation.get("ids"), operation.get("match", "all"))
            limit = self._limit(operation.get("limit"))
            offset = operation.get("offset", 0)
            if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
                raise ValueError("offset must be a non-negative integer.")
            columns = operation.get("select") or ["*"]
            selection = "*" if columns == ["*"] else ",".join(
                ["rowid AS _rowid"] + [identifier(column, "selected column") for column in columns]
            )
            if selection == "*":
                selection = "rowid AS _rowid,*"
            sql = f"SELECT {selection} FROM {identifier(operation.get('table', ''), 'table name')}{where}{self._order(operation.get('order_by'))} LIMIT ? OFFSET ?"
            rows = db.execute(sql, [*values, limit + 1, offset]).fetchall()
            truncated = len(rows) > limit
            return {"rows": [{key: json_value(value) for key, value in dict(row).items()} for row in rows[:limit]],
                    "count": min(len(rows), limit), "truncated": truncated, "offset": offset}
        if action == "count":
            where, values = self._where(operation.get("filters"), None, operation.get("match", "all"))
            count = db.execute(
                f"SELECT COUNT(*) FROM {identifier(operation.get('table', ''), 'table name')}{where}", values
            ).fetchone()[0]
            return {"count": count}
        if action == "find_duplicates":
            keys = operation.get("conflict_keys") or operation.get("columns") or []
            if not keys:
                raise ValueError("find_duplicates requires conflict_keys.")
            where, values = self._where(operation.get("filters"), None, operation.get("match", "all"))
            grouping = ",".join(identifier(key, "duplicate key") for key in keys)
            sql = f"SELECT rowid AS _rowid,* FROM {identifier(operation.get('table', ''), 'table name')}{where}"
            if not operation.get("include_all"):
                sql = f"SELECT {grouping},COUNT(*) AS duplicate_count FROM {identifier(operation.get('table', ''), 'table name')}{where} GROUP BY {grouping} HAVING COUNT(*)>1"
            rows = db.execute(sql + " LIMIT 1000", values).fetchall()
            return {"duplicates": [dict(row) for row in rows], "count": len(rows)}
        if action == "update":
            names, set_values = self._write_values(operation.get("values") or {})
            where, where_values = self._where(operation.get("filters"), operation.get("ids"), operation.get("match", "all"))
            limit = operation.get("limit")
            suffix = ""
            if limit is not None:
                limited_where, limited_values = self._where(operation.get("filters"), operation.get("ids"), operation.get("match", "all"))
                suffix = f" AND rowid IN (SELECT rowid FROM {identifier(operation['table'])}{limited_where} LIMIT {self._limit(limit, 100)})"
                where_values.extend(limited_values)
                where = where or " WHERE 1=1"
            cursor = db.execute(
                f"UPDATE {identifier(operation.get('table', ''), 'table name')} SET "
                + ",".join(f"{name}=?" for name in names) + where + suffix,
                [*set_values, *where_values],
            )
            return {"updated": cursor.rowcount}
        if action == "delete":
            where, values = self._where(operation.get("filters"), operation.get("ids"), operation.get("match", "all"))
            limit = operation.get("limit")
            suffix = ""
            if limit is not None:
                limited_where, limited_values = self._where(operation.get("filters"), operation.get("ids"), operation.get("match", "all"))
                suffix = f" AND rowid IN (SELECT rowid FROM {identifier(operation['table'])}{limited_where} LIMIT {self._limit(limit, 100)})"
                values.extend(limited_values)
                where = where or " WHERE 1=1"
            cursor = db.execute(
                f"DELETE FROM {identifier(operation.get('table', ''), 'table name')}{where}{suffix}", values
            )
            return {"deleted": cursor.rowcount}
        if action == "vacuum":
            # VACUUM is handled outside an explicit transaction.
            db.execute("VACUUM")
            return {"vacuumed": True}
        if action == "analyze":
            db.execute("ANALYZE")
            return {"analyzed": True}
        if action == "integrity_check":
            rows = db.execute("PRAGMA integrity_check").fetchall()
            if not rows:
                return {"integrity_check": [], "ok": False, "error": "No integrity result returned."}
            return {"integrity_check": [row[0] for row in rows], "ok": all(row[0] == "ok" for row in rows)}
        raise ValueError(f"Unsupported database operation: {action}")

    def execute_operations(self, operations: list[dict]) -> list[dict]:
        if not operations or len(operations) > 100:
            raise ValueError("A transaction requires 1-100 operations.")
        db = self._connect()
        try:
            db.execute("PRAGMA journal_mode = WAL")
            vacuum = len(operations) == 1 and operations[0].get("action") == "vacuum"
            if vacuum:
                return [self._execute(db, operations[0])]
            db.execute("BEGIN IMMEDIATE")
            results = [self._execute(db, operation) for operation in operations]
            db.commit()
            return results
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def backup(self, destination: Path) -> Path:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as source:
            source.execute("PRAGMA wal_checkpoint(FULL)")
            target = sqlite3.connect(destination)
            try:
                source.backup(target)
            finally:
                target.close()
        return destination


class _DefaultSQL:
    """Internal marker for a default expression returned by SQLite PRAGMA."""
    def __init__(self, sql: str) -> None:
        self.sql = sql


def column_definition(column: dict) -> str:
    default = column.get("default")
    if isinstance(default, _DefaultSQL):
        copy = dict(column)
        del copy["default"]
        return base_column_definition(copy) + " DEFAULT " + default.sql
    return base_column_definition(column)
