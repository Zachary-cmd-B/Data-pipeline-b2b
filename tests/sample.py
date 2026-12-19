"""Échantillon réaliste (structure relevée sur l'API Recherche d'entreprises, valeurs fictives)."""

from copy import deepcopy
from typing import Any

BASE: dict[str, Any] = {
    "siren": "552100554",
    "nom_complet": "BATI RHONE CONSTRUCTION",
    "nom_raison_sociale": "BATI RHONE CONSTRUCTION",
    "sigle": "BRC",
    "nombre_etablissements_ouverts": 3,
    "siege": {
        "siret": "55210055400013",
        "adresse": "12 RUE DE LA REPUBLIQUE 69002 LYON",
        "code_postal": "69002",
        "libelle_commune": "LYON",
        "departement": "69",
        "region": "84",
        "latitude": "45.7603",
        "longitude": "4.8357",
    },
    "activite_principale": "41.20A",
    "section_activite_principale": "F",
    "categorie_entreprise": "PME",
    "nature_juridique": "5710",
    "date_creation": "2004-03-15",
    "etat_administratif": "A",
    "tranche_effectif_salarie": "12",
    "statut_diffusion": "O",
    "opposition_diffusion_commerciale": False,
    "dirigeants": [{"nom": "DUPONT", "prenoms": "JEAN", "type_dirigeant": "personne physique"}],
    "finances": {
        "2023": {"ca": 3200000, "resultat_net": 150000},
        "2024": {"ca": 3500000, "resultat_net": 180000},
    },
}


def entreprise(**overrides: Any) -> dict[str, Any]:
    data = deepcopy(BASE)
    siege = overrides.pop("siege", None)
    data.update(overrides)
    if siege:
        data["siege"].update(siege)
    return data


def page(results: list[dict[str, Any]], page: int = 1, total_pages: int = 1) -> dict[str, Any]:
    return {
        "results": results,
        "total_results": len(results) * total_pages,
        "page": page,
        "per_page": 25,
        "total_pages": total_pages,
    }
