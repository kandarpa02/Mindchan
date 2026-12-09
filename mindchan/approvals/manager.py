from __future__ import annotations

import asyncio
import hashlib
import json
import uuid
from dataclasses import asdict, dataclass
from enum import Enum
from datetime import datetime, timedelta, timezone
from typing import Literal, Protocol

from ..tools.approval import (
    get_tool_permission_mode,
    request_interactive_tool_approval,
)

RiskLevel = Literal["low", "medium", "high", "critical"]
ApprovalStatus = Literal["pending", "approved", "denied", "expired", "cancelled", "consumed"]
RISK_ORDER: dict[RiskLevel, int] = {"low": 0, "medium": 1, "high": 2, "critical": 3}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_time(value: datetime | None = None) -> str:
    return (value or utc_now()).isoformat()


def canonical_parameters(parameters: dict) -> str:
    def normalize(value):
        if isinstance(value, Enum):
            return value.value
        if isinstance(value, dict):
            return {str(key): normalize(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [normalize(item) for item in value]
        return value
    return json.dumps(normalize(parameters), sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def parameters_hash(parameters: dict) -> str:
    return hashlib.sha256(canonical_parameters(parameters).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ApprovalRequest:
    id: str
    user_id: str
    session_id: str | None
    operation: str
    target: str
    parameters: dict
    parameters_hash: str
    risk: RiskLevel
    impact: str
    created_at: str
    expires_at: str

    @property
    def tool(self) -> str:
        return self.operation.split(".", 1)[0].replace("_", " ")

    def as_dict(self) -> dict:
        return asdict(self)


class ApprovalStore(Protocol):
    def create_approval(self, request: ApprovalRequest) -> None: ...
    def set_approval_status(self, approval_id: str, status: str) -> None: ...
    def consume_approval(
        self, approval_id: str, user_id: str, operation: str,
        target: str, fingerprint: str, now: str,
    ) -> bool: ...
    def record_audit(
        self, user_id: str, operation: str, target: str, fingerprint: str,
        risk: str, approval_id: str | None, outcome: str, detail: str = "",
        database_id: str | None = None,
    ) -> None: ...


class ApprovalManager:
    def __init__(
        self,
        store: ApprovalStore,
        user_id: str,
        session_id: str | None = None,
        timeout: int = 300,
        bulk_threshold: int = 100,
    ) -> None:
        self.store = store
        self.user_id = user_id
        self.session_id = session_id
        self.timeout = timeout
        self.bulk_threshold = bulk_threshold

    def _build_request(
        self, operation: str, target: str, parameters: dict,
        risk: RiskLevel, impact: str,
    ) -> ApprovalRequest:
        if risk not in RISK_ORDER:
            raise ValueError(f"Unsupported approval risk: {risk}")
        now = utc_now()
        return ApprovalRequest(
            id=uuid.uuid4().hex,
            user_id=self.user_id,
            session_id=self.session_id,
            operation=operation,
            target=target,
            parameters=parameters,
            parameters_hash=parameters_hash(parameters),
            risk=risk,
            impact=impact,
            created_at=iso_time(now),
            expires_at=iso_time(now + timedelta(seconds=self.timeout)),
        )

    async def _interactive(self, request: ApprovalRequest) -> bool:
        self.store.create_approval(request)
        self.store.record_audit(
            self.user_id, request.operation, request.target,
            request.parameters_hash, request.risk, request.id, "requested", request.impact,
        )
        try:
            remaining = max(0.001, min(
                self.timeout,
                (datetime.fromisoformat(request.expires_at) - utc_now()).total_seconds(),
            ))
            approved = await asyncio.wait_for(
                request_interactive_tool_approval(request), timeout=remaining,
            )
        except asyncio.TimeoutError:
            self.store.set_approval_status(request.id, "expired")
            self.store.record_audit(
                self.user_id, request.operation, request.target,
                request.parameters_hash, request.risk, request.id, "expired", request.impact,
            )
            return False
        except asyncio.CancelledError:
            self.store.set_approval_status(request.id, "cancelled")
            self.store.record_audit(
                self.user_id, request.operation, request.target,
                request.parameters_hash, request.risk, request.id, "cancelled", request.impact,
            )
            raise
        except Exception:
            self.store.set_approval_status(request.id, "cancelled")
            self.store.record_audit(
                self.user_id, request.operation, request.target,
                request.parameters_hash, request.risk, request.id,
                "unavailable", "No interactive approval decision was completed.",
            )
            raise
        status = "approved" if approved else "denied"
        self.store.set_approval_status(request.id, status)
        self.store.record_audit(
            self.user_id, request.operation, request.target,
            request.parameters_hash, request.risk, request.id, status, request.impact,
        )
        return approved

    async def ensure(
        self, operation: str, target: str, parameters: dict,
        risk: RiskLevel, impact: str, approval_id: str | None = None,
    ) -> ApprovalRequest | None:
        request = self._build_request(operation, target, parameters, risk, impact)
        if approval_id is not None:
            request = ApprovalRequest(**{**request.as_dict(), "id": approval_id})
            self.consume(request)
            return request
        required = (
            RISK_ORDER[risk] >= RISK_ORDER["high"]
            or get_tool_permission_mode() == "manual"
            or (risk == "medium" and self.medium_policy == "manual")
        )
        if not required:
            self.store.record_audit(
                self.user_id, operation, target, request.parameters_hash,
                risk, None, "policy_allowed", impact,
            )
            return None
        if not await self._interactive(request):
            raise PermissionError(
                f"Approval was not granted for {operation}. No operation was executed."
            )
        return request

    def consume_inline(self, request: ApprovalRequest) -> None:
        self.consume(request)

    def release(self, request: ApprovalRequest, outcome: str = "released") -> None:
        self.store.set_approval_status(request.id, "approved")
        self.store.record_audit(
            self.user_id, request.operation, request.target,
            request.parameters_hash, request.risk, request.id, outcome, request.impact,
        )

    def consume(self, request: ApprovalRequest) -> None:
        if not self.store.consume_approval(
            request.id, self.user_id, request.operation, request.target,
            request.parameters_hash, iso_time(),
        ):
            self.store.record_audit(
                self.user_id, request.operation, request.target,
                request.parameters_hash, request.risk, request.id,
                "rejected_token", "Approval was expired, consumed, denied, or did not match.",
            )
            raise PermissionError(
                "Approval is invalid, expired, already used, or does not match the exact operation, target, and parameters."
            )
        self.store.record_audit(
            self.user_id, request.operation, request.target,
            request.parameters_hash, request.risk, request.id, "consumed", request.impact,
        )

    async def request(
        self, operation: str, target: str, parameters: dict,
        risk: RiskLevel, impact: str, expires_in: int | None = None,
    ) -> dict:
        if expires_in is not None:
            if not 1 <= expires_in <= 3600:
                raise ValueError("expires_in must be between 1 and 3600 seconds.")
            request = self._build_request(operation, target, parameters, risk, impact)
            request = ApprovalRequest(**{
                **request.as_dict(),
                "expires_at": iso_time(utc_now() + timedelta(seconds=expires_in)),
            })
        else:
            request = self._build_request(operation, target, parameters, risk, impact)
        approved = await self._interactive(request)
        return {
            **request.as_dict(),
            "approved": approved,
            "status": "approved" if approved else "denied",
        }

    @property
    def medium_policy(self) -> str:
        from ..tools.approval import get_medium_risk_policy
        return get_medium_risk_policy()
