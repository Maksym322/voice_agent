"""Strict Tool Boundary for Voice Fleet business actions.

Every tool call from the LLM passes through this module:
- The tool must be explicitly enabled in the pinned snapshot's ``tool_allowlist``.
- Server-owned identity (``session_id``) is bound outside LLM control.
- Arguments are strictly validated by Pydantic schemas.
- Every attempt (allowed or denied) writes a sanitized audit event to ``session_events``.
- Optional Telegram notifications use host-side credentials from ``Settings``, never agent config.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Literal
from uuid import UUID

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from voice_fleet_api.config import Settings
from voice_fleet_api.models import DemoOrder, SessionEvent, SupportTicket
from voice_fleet_api.security import now_utc

logger = logging.getLogger(__name__)

SUPPORTED_TOOLS: tuple[str, ...] = (
    "lookup_order",
    "create_support_ticket",
    "escalate_to_human",
)

_DIGITS = re.compile(r"(\d{3,10})")


class LookupOrderArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_number: str = Field(min_length=1, max_length=32)


class CreateTicketArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_number: str | None = Field(default=None, max_length=32)
    issue_type: Literal["delivery", "return", "damaged", "payment", "general"] = "general"
    summary: str = Field(min_length=3, max_length=600)
    urgency: Literal["low", "normal", "high"] = "normal"


class EscalateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=600)
    urgency: Literal["normal", "high"] = "high"
    order_number: str | None = Field(default=None, max_length=32)


def normalize_order_number(raw: str | None) -> str | None:
    if raw is None:
        return None
    cleaned = raw.strip().upper()
    if not cleaned:
        return None
    if cleaned.startswith("ORD-"):
        return cleaned[:32]
    match = _DIGITS.search(cleaned)
    if match:
        return f"ORD-{match.group(1)}"
    return cleaned[:32]


def _notify_telegram(settings: Settings | None, text: str) -> bool:
    if not settings or not settings.telegram_bot_token or not settings.telegram_chat_id:
        return False
    try:
        response = httpx.post(
            f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
            json={"chat_id": settings.telegram_chat_id, "text": text[:3500]},
            timeout=5.0,
        )
        return response.is_success
    except Exception:
        logger.warning("Telegram notification failed", exc_info=True)
        return False


def _audit(
    db: Session,
    session_id: UUID,
    kind: str,
    details: dict[str, object],
    text: str | None = None,
) -> None:
    db.add(
        SessionEvent(
            session_id=session_id,
            kind=kind,
            source="tool-boundary",
            speaker=None,
            text=text[:500] if text else None,
            details=details,
            created_at=now_utc(),
        )
    )


def execute_tool(
    db: Session,
    *,
    session_id: UUID,
    allowed_tools: list[str] | tuple[str, ...],
    tool_name: str,
    arguments: dict[str, Any],
    settings: Settings | None = None,
) -> dict[str, object]:
    """Execute one allowlisted business tool with strict validation and audit trail."""
    if tool_name not in SUPPORTED_TOOLS or tool_name not in allowed_tools:
        _audit(
            db,
            session_id,
            "tool_denied",
            {"tool": tool_name[:64], "reason": "not_in_allowlist"},
            text=f"Blocked unauthorized tool call: {tool_name[:64]}",
        )
        db.commit()
        return {"ok": False, "error": "Tool is not enabled for this agent."}

    _audit(
        db,
        session_id,
        "tool_call",
        {"tool": tool_name, "arguments": {k: str(v)[:160] for k, v in arguments.items()}},
        text=f"Called {tool_name}",
    )

    try:
        if tool_name == "lookup_order":
            lookup_args = LookupOrderArgs.model_validate(arguments)
            normalized = normalize_order_number(lookup_args.order_number)
            order = db.scalar(select(DemoOrder).where(DemoOrder.order_number == normalized))
            if order is None:
                result: dict[str, object] = {
                    "ok": True,
                    "found": False,
                    "order_number": normalized,
                    "message": f"Order {normalized} was not found.",
                }
            else:
                result = {
                    "ok": True,
                    "found": True,
                    "order_number": order.order_number,
                    "customer_name": order.customer_name,
                    "status": order.status,
                    "items_summary": order.items_summary,
                    "tracking_number": order.tracking_number,
                    "eta": order.eta,
                    "total_uah": order.total_uah,
                }
            _audit(
                db,
                session_id,
                "tool_result",
                {"tool": tool_name, "found": result["found"], "order_number": normalized},
                text=f"lookup_order({normalized}) -> {'found' if result['found'] else 'not_found'}",
            )
            db.commit()
            return result

        if tool_name == "create_support_ticket":
            ticket_args = CreateTicketArgs.model_validate(arguments)
            normalized = normalize_order_number(ticket_args.order_number)
            now = now_utc()
            ticket = SupportTicket(
                session_id=session_id,
                order_number=normalized,
                issue_type=ticket_args.issue_type,
                summary=ticket_args.summary.strip(),
                urgency=ticket_args.urgency,
                escalated=False,
                status="open",
                created_at=now,
                updated_at=now,
            )
            db.add(ticket)
            db.flush()
            ticket_ref = f"TKT-{str(ticket.id)[:6].upper()}"
            notified = _notify_telegram(
                settings,
                f"Новий тікет {ticket_ref}\n"
                f"Замовлення: {normalized or '—'}\n"
                f"Тип: {ticket.issue_type} ({ticket.urgency})\n"
                f"Опис: {ticket.summary}",
            )
            _audit(
                db,
                session_id,
                "tool_result",
                {
                    "tool": tool_name,
                    "ticket_id": str(ticket.id),
                    "ticket_ref": ticket_ref,
                    "order_number": normalized,
                    "issue_type": ticket.issue_type,
                    "telegram_notified": notified,
                },
                text=f"Created ticket {ticket_ref} ({ticket.issue_type})",
            )
            db.commit()
            return {
                "ok": True,
                "ticket_id": str(ticket.id),
                "ticket_ref": ticket_ref,
                "order_number": normalized,
                "status": ticket.status,
            }

        if tool_name == "escalate_to_human":
            escalate_args = EscalateArgs.model_validate(arguments)
            normalized = normalize_order_number(escalate_args.order_number)
            now = now_utc()
            ticket = SupportTicket(
                session_id=session_id,
                order_number=normalized,
                issue_type="escalation",
                summary=escalate_args.reason.strip(),
                urgency=escalate_args.urgency,
                escalated=True,
                status="open",
                created_at=now,
                updated_at=now,
            )
            db.add(ticket)
            db.flush()
            ticket_ref = f"ESC-{str(ticket.id)[:6].upper()}"
            notified = _notify_telegram(
                settings,
                f"ЕСКАЛАЦІЯ {ticket_ref} ({ticket.urgency.upper()})\n"
                f"Замовлення: {normalized or '—'}\n"
                f"Причина: {ticket.summary}",
            )
            _audit(
                db,
                session_id,
                "tool_result",
                {
                    "tool": tool_name,
                    "ticket_id": str(ticket.id),
                    "ticket_ref": ticket_ref,
                    "escalated": True,
                    "urgency": ticket.urgency,
                    "telegram_notified": notified,
                },
                text=f"Escalated to human operator ({ticket_ref})",
            )
            db.commit()
            return {
                "ok": True,
                "ticket_id": str(ticket.id),
                "ticket_ref": ticket_ref,
                "escalated": True,
                "status": "pending_human",
            }
    except ValidationError as exc:
        _audit(
            db,
            session_id,
            "tool_error",
            {"tool": tool_name, "error": "invalid_arguments"},
            text=f"Invalid arguments for {tool_name}",
        )
        db.commit()
        return {"ok": False, "error": f"Invalid arguments: {exc.errors()[0]['msg']}"}

    return {"ok": False, "error": "Unsupported tool."}
