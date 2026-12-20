"""Clients de l'API : une clé par client, stockée sous forme d'empreinte, révocable sans redémarrage.

Revision ID: 569e7fd80752
Revises: 1e6a120c81c6
Create Date: 2026-12-19 21:31:56.009411
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "569e7fd80752"
down_revision: str | None = "1e6a120c81c6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "api_clients",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nom", sa.String(length=255), nullable=False),
        sa.Column("prefixe_cle", sa.String(length=16), nullable=False),
        sa.Column("empreinte_cle", sa.String(length=64), nullable=False),
        sa.Column("actif", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("cree_le", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("revoque_le", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dernier_appel", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("api_clients", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_api_clients_prefixe_cle"), ["prefixe_cle"], unique=True)


def downgrade() -> None:
    with op.batch_alter_table("api_clients", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_api_clients_prefixe_cle"))
    op.drop_table("api_clients")
