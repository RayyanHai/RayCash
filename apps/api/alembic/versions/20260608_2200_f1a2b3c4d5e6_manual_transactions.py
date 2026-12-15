"""allow manual transactions (nullable item_id)

Manual / planned transactions have no Plaid Item behind them, so item_id
must be nullable. plaid_transaction_id stays NOT NULL + unique — manual
rows carry a synthesized "manual_<uuid>" value.

Revision ID: f1a2b3c4d5e6
Revises: e9f0a1b2c3d4
Create Date: 2026-06-08 22:00:00.000000

"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'f1a2b3c4d5e6'
down_revision: str | None = 'e9f0a1b2c3d4'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column('transactions', 'item_id', nullable=True)


def downgrade() -> None:
    op.alter_column('transactions', 'item_id', nullable=False)
