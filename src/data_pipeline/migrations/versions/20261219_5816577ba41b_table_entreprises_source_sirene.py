"""Table entreprises (source API Recherche d'entreprises), remplace la table de démo clients.

Revision ID: 5816577ba41b
Revises: 865e9e0419d4
Create Date: 2026-12-19 21:01:21.414186
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5816577ba41b"
down_revision: str | None = "865e9e0419d4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:

    op.create_table(
        "entreprises",
        sa.Column("siren", sa.String(length=9), nullable=False),
        sa.Column("nom", sa.String(length=255), nullable=False),
        sa.Column("sigle", sa.String(length=100), nullable=True),
        sa.Column("siret_siege", sa.String(length=14), nullable=True),
        sa.Column("adresse", sa.String(length=500), nullable=True),
        sa.Column("code_postal", sa.String(length=10), nullable=True),
        sa.Column("commune", sa.String(length=255), nullable=True),
        sa.Column("departement", sa.String(length=3), nullable=True),
        sa.Column("region", sa.String(length=3), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("code_naf", sa.String(length=10), nullable=True),
        sa.Column("section_naf", sa.String(length=1), nullable=True),
        sa.Column("tranche_effectif", sa.String(length=2), nullable=True),
        sa.Column("effectif_min", sa.Integer(), nullable=True),
        sa.Column("categorie", sa.String(length=10), nullable=True),
        sa.Column("nature_juridique", sa.String(length=4), nullable=True),
        sa.Column("date_creation", sa.Date(), nullable=True),
        sa.Column("nombre_etablissements_ouverts", sa.Integer(), nullable=True),
        sa.Column("chiffre_affaires", sa.BigInteger(), nullable=True),
        sa.Column("resultat_net", sa.BigInteger(), nullable=True),
        sa.Column("annee_finances", sa.Integer(), nullable=True),
        sa.Column(
            "mis_a_jour_le",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("siren"),
    )
    with op.batch_alter_table("entreprises", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_entreprises_code_naf"), ["code_naf"], unique=False)
        batch_op.create_index(batch_op.f("ix_entreprises_code_postal"), ["code_postal"], unique=False)
        batch_op.create_index(batch_op.f("ix_entreprises_departement"), ["departement"], unique=False)
        batch_op.create_index(batch_op.f("ix_entreprises_effectif_min"), ["effectif_min"], unique=False)
        batch_op.create_index(batch_op.f("ix_entreprises_section_naf"), ["section_naf"], unique=False)

    with op.batch_alter_table("clients", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_clients_ville"))

    op.drop_table("clients")


def downgrade() -> None:

    op.create_table(
        "clients",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("nom", sa.VARCHAR(length=255), nullable=False),
        sa.Column("email", sa.VARCHAR(length=255), nullable=False),
        sa.Column("ville", sa.VARCHAR(length=255), nullable=False),
        sa.Column("entreprise", sa.VARCHAR(length=255), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("clients", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_clients_ville"), ["ville"], unique=False)

    with op.batch_alter_table("entreprises", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_entreprises_section_naf"))
        batch_op.drop_index(batch_op.f("ix_entreprises_effectif_min"))
        batch_op.drop_index(batch_op.f("ix_entreprises_departement"))
        batch_op.drop_index(batch_op.f("ix_entreprises_code_postal"))
        batch_op.drop_index(batch_op.f("ix_entreprises_code_naf"))

    op.drop_table("entreprises")
