from __future__ import annotations

import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
COLUMN_TYPES = {"INTEGER", "REAL", "TEXT", "BLOB", "NUMERIC", "BOOLEAN", "DATE", "DATETIME", "JSON"}


def identifier(value: str, kind: str = "identifier") -> str:
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError(f"Invalid {kind}. Use 1-63 letters, digits, or underscores, starting with a letter or underscore.")
    if value.lower().startswith("sqlite_"):
        raise ValueError(f"Reserved SQLite {kind} names are not allowed.")
    return f'"{value}"'


def sql_literal(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    raise ValueError("Column defaults must be null, boolean, numeric, or text values.")


def column_definition(column: dict) -> str:
    name = identifier(column.get("name", ""), "column name")
    column_type = str(column.get("type", "TEXT")).upper()
    if column_type not in COLUMN_TYPES:
        raise ValueError(f"Unsupported column type: {column_type}")
    sql_type = "TEXT" if column_type == "JSON" else column_type
    parts = [name, sql_type]
    if column.get("primary_key"):
        parts.append("PRIMARY KEY")
        if column.get("autoincrement"):
            if sql_type != "INTEGER":
                raise ValueError("AUTOINCREMENT requires an INTEGER primary key.")
            parts.append("AUTOINCREMENT")
    if column.get("not_null"):
        parts.append("NOT NULL")
    if column.get("unique"):
        parts.append("UNIQUE")
    if "default" in column:
        parts.extend(["DEFAULT", sql_literal(column["default"])])
    reference = column.get("references")
    if reference:
        parts.extend([
            "REFERENCES", identifier(reference.get("table", ""), "referenced table"),
            f"({identifier(reference.get('column', 'id'), 'referenced column')})",
        ])
        if reference.get("on_delete"):
            action = str(reference["on_delete"]).upper()
            if action not in {"CASCADE", "RESTRICT", "SET NULL", "NO ACTION"}:
                raise ValueError("Unsupported foreign-key deletion action.")
            parts.extend(["ON DELETE", action])
    return " ".join(parts)


class DatabaseBackend(ABC):
    backend_name = "unknown"

    @abstractmethod
    def create(self) -> None: ...
    @abstractmethod
    def delete(self) -> None: ...
    @abstractmethod
    def list_tables(self) -> list[dict]: ...
    @abstractmethod
    def describe_table(self, table: str) -> dict: ...
    @abstractmethod
    def execute_operations(self, operations: list[dict]) -> list[dict]: ...
    @abstractmethod
    def backup(self, destination: Path) -> Path: ...
