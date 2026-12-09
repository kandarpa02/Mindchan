from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..tools.tools_registry import create_tool
from .service import ALL_ACTIONS, WorkspaceDatabaseService


class ManageDatabaseArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str = Field(description="One structured database action, such as list_databases, create_table, query, or delete.")
    database: str | None = Field(default=None, description="Logical database name, never a file path.")
    table: str | None = None
    description: str | None = Field(default=None, max_length=2000)
    columns: list[dict[str, Any]] | None = None
    changes: list[dict[str, Any]] | None = None
    index: dict[str, Any] | None = None
    records: list[dict[str, Any]] | None = Field(default=None, max_length=1000)
    values: dict[str, Any] | None = None
    filters: list[dict[str, Any]] | None = None
    match: Literal["all", "any"] = "all"
    ids: list[int] | None = Field(default=None, max_length=1000)
    select: list[str] | None = None
    order_by: list[dict[str, str]] | None = None
    limit: int | None = Field(default=None, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)
    conflict: Literal["error", "ignore", "update"] | None = None
    conflict_keys: list[str] | None = None
    migration: dict[str, Any] | None = None
    operations: list[dict[str, Any]] | None = Field(default=None, max_length=100)
    all_rows: bool = False
    if_not_exists: bool = False
    approval_id: str | None = Field(default=None, description="One-time ID returned by request_approval for these exact parameters.")


def build_manage_database_tool(service: WorkspaceDatabaseService):
    async def handler(args: ManageDatabaseArgs):
        parameters = args.model_dump(mode="json", exclude_none=True)
        # Defaults that affect fingerprints/execution must be included explicitly.
        parameters["match"] = args.match
        parameters["offset"] = args.offset
        parameters["all_rows"] = args.all_rows
        parameters["if_not_exists"] = args.if_not_exists
        return await service.execute(parameters)

    return create_tool(
        "manage_database",
        (
            "Manage persistent user-owned workspace databases. Always start with list_databases, "
            "then inspect and reuse a suitable database before creating one. SQLite is currently "
            "supported behind a backend interface. Actions: list_databases, describe_database, "
            "create_database, delete_database; list_tables, describe_table, create_table, "
            "alter_table, drop_table, create_index, drop_index; query, count, find_duplicates, "
            "insert, upsert, update, delete; list_migrations, apply_migration; transaction; "
            "backup, vacuum, analyze, integrity_check. Use structured columns, filters, values, "
            "records, and operations; raw SQL and path overrides are not accepted. Check duplicates "
            "with find_duplicates before inserting and use upsert with conflict_keys where suitable. "
            "Destructive operations require human approval even in auto mode and create backups. "
            "Deletion requires ids, filters plus limit, or explicit all_rows=true. High-risk "
            "pre-approval can be obtained with request_approval and passed as approval_id."
        ),
        ManageDatabaseArgs,
        handler,
    )
