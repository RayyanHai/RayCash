"""add nudge_log table

Revision ID: e9f0a1b2c3d4
Revises: c7d2e4f8a1b3
Create Date: 2026-06-02 00:01:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e9f0a1b2c3d4"
down_revision: str | None = "c7d2e4f8a1b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "nudge_log",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("period", sa.String(length=7), nullable=False),
        sa.Column("numbers_snapshot", sa.JSON(), nullable=False),
        sa.Column("narrative", sa.Text(), nullable=False),
        sa.Column("risk_flags", sa.JSON(), nullable=False),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("email_sent_to", sa.String(length=255), nullable=True),
        sa.Column("actuals_captured_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_nudge_log_user_id"), "nudge_log", ["user_id"], unique=False)
    op.create_index(op.f("ix_nudge_log_generated_at"), "nudge_log", ["generated_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_nudge_log_generated_at"), table_name="nudge_log")
    op.drop_index(op.f("ix_nudge_log_user_id"), table_name="nudge_log")
    op.drop_table("nudge_log")
