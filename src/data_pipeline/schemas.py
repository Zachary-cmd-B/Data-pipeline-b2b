"""Schémas Pydantic : validation des données Sirene et contrat de sortie de l'API."""

from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, computed_field

from data_pipeline.referentiels import effectif_min, libelle_tranche


def _float(value: Any) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


class EntrepriseIn(BaseModel):
    """Entreprise validée et aplatie à partir d'un résultat de l'API Recherche d'entreprises."""

    model_config = ConfigDict(str_strip_whitespace=True)

    siren: str = Field(pattern=r"^\d{9}$")
    nom: str = Field(min_length=1, max_length=255)
    sigle: str | None = None
    siret_siege: str | None = Field(default=None, pattern=r"^\d{14}$")
    adresse: str | None = None
    code_postal: str | None = None
    commune: str | None = None
    departement: str | None = None
    region: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    code_naf: str | None = None
    section_naf: str | None = Field(default=None, pattern=r"^[A-U]$")
    tranche_effectif: str | None = None
    effectif_min: int | None = None
    categorie: str | None = None
    nature_juridique: str | None = None
    date_creation: date | None = None
    nombre_etablissements_ouverts: int | None = Field(default=None, ge=0)
    chiffre_affaires: int | None = None
    resultat_net: int | None = None
    annee_finances: int | None = None
    opposition_prospection: bool = False

    @classmethod
    def from_source(cls, item: dict[str, Any]) -> "EntrepriseIn":
        siege = item.get("siege") or {}
        tranche = item.get("tranche_effectif_salarie")
        if tranche == "NN":
            tranche = None

        # Dernière année de finances publiée, si disponible.
        finances = {a: v for a, v in (item.get("finances") or {}).items() if a.isdigit() and v}
        annee = max(finances, key=int) if finances else None
        derniere = finances[annee] if annee else {}

        return cls(
            siren=item["siren"],
            nom=item.get("nom_complet") or item.get("nom_raison_sociale") or "",
            sigle=item.get("sigle"),
            siret_siege=siege.get("siret"),
            adresse=siege.get("adresse"),
            code_postal=siege.get("code_postal"),
            commune=siege.get("libelle_commune"),
            departement=siege.get("departement"),
            region=siege.get("region"),
            latitude=_float(siege.get("latitude")),
            longitude=_float(siege.get("longitude")),
            code_naf=item.get("activite_principale"),
            section_naf=item.get("section_activite_principale"),
            tranche_effectif=tranche,
            effectif_min=effectif_min(tranche),
            categorie=item.get("categorie_entreprise"),
            nature_juridique=item.get("nature_juridique"),
            date_creation=item.get("date_creation"),
            nombre_etablissements_ouverts=item.get("nombre_etablissements_ouverts"),
            # Un CA à 0 signifie en pratique « non publié » : on le stocke comme inconnu.
            chiffre_affaires=derniere.get("ca") or None,
            resultat_net=derniere.get("resultat_net"),
            annee_finances=int(annee) if annee else None,
            opposition_prospection=bool(item.get("opposition_diffusion_commerciale")),
        )


class EntrepriseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    siren: str
    nom: str
    sigle: str | None
    siret_siege: str | None
    adresse: str | None
    code_postal: str | None
    commune: str | None
    departement: str | None
    region: str | None
    latitude: float | None
    longitude: float | None
    code_naf: str | None
    section_naf: str | None
    tranche_effectif: str | None
    effectif_min: int | None
    categorie: str | None
    nature_juridique: str | None
    date_creation: date | None
    nombre_etablissements_ouverts: int | None
    chiffre_affaires: int | None
    resultat_net: int | None
    annee_finances: int | None
    opposition_prospection: bool

    @computed_field
    @property
    def effectif(self) -> str | None:
        return libelle_tranche(self.tranche_effectif)


class Status(BaseModel):
    statut: str
    version: str
    documentation: str
