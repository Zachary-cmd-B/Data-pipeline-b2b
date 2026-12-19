"""Modèles ORM : une seule définition de la table, partagée par l'ETL et l'API."""

from sqlalchemy import String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255))
    ville: Mapped[str] = mapped_column(String(255), index=True)
    entreprise: Mapped[str] = mapped_column(String(255))
