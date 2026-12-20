"""Modèles ORM : une seule définition des tables, partagée par l'ETL et l'API."""

from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, Date, DateTime, Float, Integer, String, false, func, true
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Entreprise(Base):
    """Une unité légale (SIREN), décrite par son siège."""

    __tablename__ = "entreprises"

    siren: Mapped[str] = mapped_column(String(9), primary_key=True)
    nom: Mapped[str] = mapped_column(String(255))
    sigle: Mapped[str | None] = mapped_column(String(100))
    siret_siege: Mapped[str | None] = mapped_column(String(14))

    adresse: Mapped[str | None] = mapped_column(String(500))
    code_postal: Mapped[str | None] = mapped_column(String(10), index=True)
    commune: Mapped[str | None] = mapped_column(String(255))
    departement: Mapped[str | None] = mapped_column(String(3), index=True)
    region: Mapped[str | None] = mapped_column(String(3))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)

    code_naf: Mapped[str | None] = mapped_column(String(10), index=True)
    section_naf: Mapped[str | None] = mapped_column(String(1), index=True)
    tranche_effectif: Mapped[str | None] = mapped_column(String(2))
    effectif_min: Mapped[int | None] = mapped_column(Integer, index=True)
    categorie: Mapped[str | None] = mapped_column(String(10))
    nature_juridique: Mapped[str | None] = mapped_column(String(4))
    date_creation: Mapped[date | None] = mapped_column(Date)
    nombre_etablissements_ouverts: Mapped[int | None] = mapped_column(Integer)

    chiffre_affaires: Mapped[int | None] = mapped_column(BigInteger)
    resultat_net: Mapped[int | None] = mapped_column(BigInteger)
    annee_finances: Mapped[int | None] = mapped_column(Integer)

    # Opposition à la prospection commerciale (RNE, art. 21.2 RGPD) : jamais dans un fichier de démarchage.
    opposition_prospection: Mapped[bool] = mapped_column(Boolean, server_default=false(), index=True)

    mis_a_jour_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ApiClient(Base):
    """Un client de l'API. Seule l'empreinte SHA-256 de sa clé est stockée, jamais la clé."""

    __tablename__ = "api_clients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nom: Mapped[str] = mapped_column(String(255))
    prefixe_cle: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    empreinte_cle: Mapped[str] = mapped_column(String(64))
    actif: Mapped[bool] = mapped_column(Boolean, server_default=true())
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoque_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dernier_appel: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
