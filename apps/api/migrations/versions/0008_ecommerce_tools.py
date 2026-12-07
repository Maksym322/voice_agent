"""Add e-commerce demo orders and support tickets for voice tool workflows.

Revision ID: 0008_ecommerce_tools
Revises: 0007_phone_route_lifecycle
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_ecommerce_tools"
down_revision: str | None = "0007_phone_route_lifecycle"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SEED_ORDERS = [
    {
        "order_number": "ORD-1041",
        "customer_name": "Олександр Коваленко",
        "status": "shipped",
        "items_summary": "Nike Air Max 90 (43 EU), шкарпетки спортивні",
        "tracking_number": "20450981234561",
        "eta": "Завтра, відділення НП №14",
        "total_uah": 5490,
    },
    {
        "order_number": "ORD-1042",
        "customer_name": "Марія Шевченко",
        "status": "delayed",
        "items_summary": "New Balance 530 White (38 EU)",
        "tracking_number": "20450981234562",
        "eta": "Затримка на сортувальному терміналі (+1-2 дні)",
        "total_uah": 4850,
    },
    {
        "order_number": "ORD-1043",
        "customer_name": "Дмитро Бондар",
        "status": "delivered",
        "items_summary": "Adidas Samba OG Black (42 EU)",
        "tracking_number": "20450981234563",
        "eta": "Доставлено 2 дні тому",
        "total_uah": 4390,
    },
    {
        "order_number": "ORD-1044",
        "customer_name": "Ірина Мельник",
        "status": "processing",
        "items_summary": "Asics Gel-Kayano 14 (39 EU), спрей-захист",
        "tracking_number": None,
        "eta": "Комплектується на складі, відправка сьогодні ввечері",
        "total_uah": 6790,
    },
    {
        "order_number": "ORD-1045",
        "customer_name": "Андрій Ткаченко",
        "status": "awaiting_payment",
        "items_summary": "Salomon XT-6 Gore-Tex (44 EU)",
        "tracking_number": None,
        "eta": "Очікує підтвердження оплати",
        "total_uah": 8200,
    },
]


def upgrade() -> None:
    op.create_table(
        "demo_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("order_number", sa.String(32), nullable=False, unique=True),
        sa.Column("customer_name", sa.String(120), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("items_summary", sa.String(300), nullable=False),
        sa.Column("tracking_number", sa.String(64), nullable=True),
        sa.Column("eta", sa.String(64), nullable=True),
        sa.Column("total_uah", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('processing', 'shipped', 'delivered', 'delayed', 'awaiting_payment')",
            name="ck_demo_orders_status",
        ),
    )
    op.create_table(
        "support_tickets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("voice_sessions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("order_number", sa.String(32), nullable=True),
        sa.Column("issue_type", sa.String(32), nullable=False),
        sa.Column("summary", sa.String(600), nullable=False),
        sa.Column("urgency", sa.String(16), nullable=False, server_default="normal"),
        sa.Column("escalated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "issue_type IN ('delivery', 'return', 'damaged', 'payment', 'general', 'escalation')",
            name="ck_support_tickets_issue_type",
        ),
        sa.CheckConstraint(
            "urgency IN ('low', 'normal', 'high')",
            name="ck_support_tickets_urgency",
        ),
        sa.CheckConstraint(
            "status IN ('open', 'in_progress', 'resolved')",
            name="ck_support_tickets_status",
        ),
    )
    op.create_index("ix_support_tickets_created_at", "support_tickets", ["created_at"])
    op.create_index("ix_support_tickets_session_id", "support_tickets", ["session_id"])

    now = datetime.now(UTC)
    demo_orders = sa.table(
        "demo_orders",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("order_number", sa.String(32)),
        sa.column("customer_name", sa.String(120)),
        sa.column("status", sa.String(32)),
        sa.column("items_summary", sa.String(300)),
        sa.column("tracking_number", sa.String(64)),
        sa.column("eta", sa.String(64)),
        sa.column("total_uah", sa.Integer()),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    op.bulk_insert(
        demo_orders,
        [{**row, "id": uuid4(), "updated_at": now} for row in SEED_ORDERS],
    )


def downgrade() -> None:
    op.drop_index("ix_support_tickets_session_id", table_name="support_tickets")
    op.drop_index("ix_support_tickets_created_at", table_name="support_tickets")
    op.drop_table("support_tickets")
    op.drop_table("demo_orders")
