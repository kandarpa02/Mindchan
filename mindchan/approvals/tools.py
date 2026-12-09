from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from ..tools.tools_registry import create_tool
from ..workspace.service import WorkspaceDatabaseService, impact_for


class RequestApprovalArgs(BaseModel):
    operation: str = Field(min_length=1, max_length=200, description="Exact operation, e.g. manage_database.delete_database.")
    target: str = Field(min_length=1, max_length=1000, description="Exact target URI returned or used by the operation.")
    parameters: dict[str, Any] = Field(description="Complete exact parameters to bind to this approval.")
    risk: Literal["low", "medium", "high", "critical"]
    impact: str = Field(min_length=1, max_length=4000, description="Specific consequences and recoverability.")
    expires_in: int | None = Field(default=None, ge=1, le=3600)


def build_request_approval_tool(service: WorkspaceDatabaseService):
    manager = service.approvals

    async def handler(args: RequestApprovalArgs):
        if args.operation.startswith("manage_database."):
            action = args.operation.split(".", 1)[1]
            operation = dict(args.parameters)
            if operation.get("action") != action:
                raise ValueError("operation must match parameters.action exactly.")
            operation.pop("approval_id", None)
            service._validate(operation)
            metadata = None if action == "create_database" else service._metadata(operation["database"])
            parameters = service._approval_parameters(operation, metadata)
            target = service._target(operation, metadata)
            risk = service.classify_risk(operation)
            if args.risk != risk:
                raise ValueError(f"risk must be '{risk}' for this exact database operation.")
            if args.target != target:
                raise ValueError(f"target must exactly be '{target}'.")
            if args.parameters != parameters:
                raise ValueError(
                    "parameters must exactly match manage_database arguments (without approval_id), including the current database_id."
                )
            return await manager.request(
                args.operation, target, parameters, risk, impact_for(operation, risk), args.expires_in,
            )
        if args.target.startswith("workspace://"):
            raise PermissionError("Only manage_database may request approvals for workspace database targets.")
        return await manager.request(
            args.operation, args.target, args.parameters, args.risk, args.impact, args.expires_in,
        )

    return create_tool(
        "request_approval",
        (
            "Ask a human to approve one exact operation, target resource, and complete parameter "
            "object. Include an accurate risk level and specific potential impact. Approval is "
            "single-use, expires, and cannot be reused for changed parameters. For manage_database, "
            "the target is workspace://<user>/<database-id>[/<table>] and parameters must exactly "
            "match the manage_database arguments including database_id. Usually manage_database "
            "can request approval inline; use this tool only when a separate approval token is needed."
        ),
        RequestApprovalArgs,
        handler,
    )
