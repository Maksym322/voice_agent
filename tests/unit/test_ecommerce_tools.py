"""Unit tests for e-commerce voice tools and Strict Tool Boundary."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session, sessionmaker
from voice_fleet_api.agent_schema import AgentConfig
from voice_fleet_api.models import DemoOrder, SessionEvent, SupportTicket
from voice_fleet_api.tools import execute_tool, normalize_order_number
from voice_fleet_worker.worker import build_agent_tools


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(_type: object, _compiler: object, **_kw: object) -> str:
    return "JSON"


def _sqlite_session() -> Session:
    """Create an isolated in-memory SQLite session for the tool tables only."""
    engine = create_engine("sqlite:///:memory:")
    for table in (DemoOrder.__table__, SupportTicket.__table__, SessionEvent.__table__):
        table.create(engine, checkfirst=True)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    return factory()


def test_normalize_order_number() -> None:
    assert normalize_order_number("1042") == "ORD-1042"
    assert normalize_order_number("ord-1042") == "ORD-1042"
    assert normalize_order_number("замовлення №1045") == "ORD-1045"
    assert normalize_order_number("   ") is None
    assert normalize_order_number(None) is None


def test_build_agent_tools_respects_allowlist() -> None:
    session_id = uuid4()
    empty = AgentConfig(instructions="Test")
    assert build_agent_tools(session_id, empty) == []

    partial = AgentConfig(instructions="Test", tool_allowlist=["lookup_order"])
    tools = build_agent_tools(session_id, partial)
    assert len(tools) == 1

    full = AgentConfig(
        instructions="Test",
        tool_allowlist=["lookup_order", "create_support_ticket", "escalate_to_human"],
    )
    assert len(build_agent_tools(session_id, full)) == 3


def test_execute_tool_blocks_unauthorized_tool_and_audits() -> None:
    db = _sqlite_session()
    session_id = uuid4()
    result = execute_tool(
        db,
        session_id=session_id,
        allowed_tools=["lookup_order"],
        tool_name="escalate_to_human",
        arguments={"reason": "refund"},
    )
    assert result["ok"] is False
    events = db.scalars(select(SessionEvent)).all()
    assert len(events) == 1
    assert events[0].kind == "tool_denied"
    assert events[0].details["tool"] == "escalate_to_human"


def test_lookup_order_create_ticket_and_escalate() -> None:
    db = _sqlite_session()
    now = datetime.now(UTC)
    db.add(
        DemoOrder(
            order_number="ORD-1042",
            customer_name="Марія Шевченко",
            status="delayed",
            items_summary="New Balance 530 White (38 EU)",
            tracking_number="20450981234562",
            eta="Затримка +1-2 дні",
            total_uah=4850,
            updated_at=now,
        )
    )
    db.commit()

    session_id = uuid4()
    allowed = ["lookup_order", "create_support_ticket", "escalate_to_human"]

    found = execute_tool(
        db,
        session_id=session_id,
        allowed_tools=allowed,
        tool_name="lookup_order",
        arguments={"order_number": "1042"},
    )
    assert found["ok"] is True
    assert found["found"] is True
    assert found["status"] == "delayed"

    created = execute_tool(
        db,
        session_id=session_id,
        allowed_tools=allowed,
        tool_name="create_support_ticket",
        arguments={
            "order_number": "1042",
            "issue_type": "delivery",
            "summary": "Посилка затримується на терміналі",
            "urgency": "high",
        },
    )
    assert created["ok"] is True
    assert str(created["ticket_ref"]).startswith("TKT-")

    esc = execute_tool(
        db,
        session_id=session_id,
        allowed_tools=allowed,
        tool_name="escalate_to_human",
        arguments={"reason": "Клієнт просить живого менеджера", "order_number": "1042"},
    )
    assert esc["ok"] is True
    assert esc["escalated"] is True
    assert str(esc["ticket_ref"]).startswith("ESC-")

    tickets = db.scalars(select(SupportTicket)).all()
    assert len(tickets) == 2
    assert sum(1 for t in tickets if t.escalated) == 1
    assert all(t.session_id == session_id for t in tickets)

    events = db.scalars(select(SessionEvent)).all()
    kinds = [e.kind for e in events]
    assert kinds.count("tool_call") == 3
    assert kinds.count("tool_result") == 3
