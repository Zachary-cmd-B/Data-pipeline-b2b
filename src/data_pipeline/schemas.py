"""Schémas Pydantic : validation des données entrantes et contrat de sortie de l'API."""

from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr


class ClientIn(BaseModel):
    """Client validé à partir de la source externe."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    id: int
    nom: str
    email: EmailStr
    ville: str
    entreprise: str

    @classmethod
    def from_source(cls, item: dict[str, Any]) -> "ClientIn":
        """Aplatit un enregistrement brut de l'API source vers le format cible."""
        return cls(
            id=item["id"],
            nom=item["name"],
            email=item["email"],
            ville=item["address"]["city"],
            entreprise=item["company"]["name"],
        )


class ClientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    email: str
    ville: str
    entreprise: str


class Status(BaseModel):
    statut: str
    version: str
    documentation: str
