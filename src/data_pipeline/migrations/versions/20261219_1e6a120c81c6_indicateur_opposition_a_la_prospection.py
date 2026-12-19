"""Indicateur opposition à la prospection commerciale (entreprises conservées, masquées par défaut).

Revision ID: 1e6a120c81c6
Revises: 5816577ba41b
Create Date: 2026-12-19 21:14:50.760821
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "1e6a120c81c6"
down_revision: str | None = "5816577ba41b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("entreprises", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("opposition_prospection", sa.Boolean(), server_default=sa.false(), nullable=False)
        )
        batch_op.create_index(
            batch_op.f("ix_entreprises_opposition_prospection"), ["opposition_prospection"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("entreprises", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_entreprises_opposition_prospection"))
        batch_op.drop_column("opposition_prospection")
