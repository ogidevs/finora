"""Increase precision of base-currency numeric columns

Revision ID: c7a1f3e9b2d4
Revises: 96ee14c735aa
Create Date: 2026-12-05 14:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c7a1f3e9b2d4"
down_revision: Union[str, Sequence[str], None] = "96ee14c735aa"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Widen amount_base and initial_balance to Numeric(18, 6) and backfill exact base values."""
    with op.batch_alter_table("accounts") as batch_op:
        batch_op.alter_column(
            "initial_balance",
            existing_type=sa.Numeric(precision=14, scale=2),
            type_=sa.Numeric(precision=18, scale=6),
            existing_nullable=False,
        )

    with op.batch_alter_table("transactions") as batch_op:
        batch_op.alter_column(
            "amount_base",
            existing_type=sa.Numeric(precision=14, scale=2),
            type_=sa.Numeric(precision=18, scale=6),
            existing_nullable=False,
        )

    op.execute(
        sa.text(
            """
            UPDATE transactions
            SET amount_base = CASE
                WHEN UPPER(currency) = 'EUR' THEN amount
                WHEN exchange_rate > 0 THEN ROUND(amount / exchange_rate, 6)
                ELSE amount_base
            END
            """
        )
    )


def downgrade() -> None:
    """Revert amount_base and initial_balance precision back to Numeric(14, 2)."""
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.alter_column(
            "amount_base",
            existing_type=sa.Numeric(precision=18, scale=6),
            type_=sa.Numeric(precision=14, scale=2),
            existing_nullable=False,
        )

    with op.batch_alter_table("accounts") as batch_op:
        batch_op.alter_column(
            "initial_balance",
            existing_type=sa.Numeric(precision=18, scale=6),
            type_=sa.Numeric(precision=14, scale=2),
            existing_nullable=False,
        )
