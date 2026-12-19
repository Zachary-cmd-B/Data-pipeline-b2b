"""Référentiels INSEE utilisés pour interpréter les données Sirene."""

# Tranche d'effectif salarié (code INSEE) -> (borne basse, libellé)
TRANCHES_EFFECTIF: dict[str, tuple[int, str]] = {
    "00": (0, "0 salarié"),
    "01": (1, "1 ou 2 salariés"),
    "02": (3, "3 à 5 salariés"),
    "03": (6, "6 à 9 salariés"),
    "11": (10, "10 à 19 salariés"),
    "12": (20, "20 à 49 salariés"),
    "21": (50, "50 à 99 salariés"),
    "22": (100, "100 à 199 salariés"),
    "31": (200, "200 à 249 salariés"),
    "32": (250, "250 à 499 salariés"),
    "41": (500, "500 à 999 salariés"),
    "42": (1000, "1 000 à 1 999 salariés"),
    "51": (2000, "2 000 à 4 999 salariés"),
    "52": (5000, "5 000 à 9 999 salariés"),
    "53": (10000, "10 000 salariés et plus"),
}


def effectif_min(tranche: str | None) -> int | None:
    """Borne basse de la tranche, None si inconnue ou non employeuse (NN)."""
    if tranche is None or tranche not in TRANCHES_EFFECTIF:
        return None
    return TRANCHES_EFFECTIF[tranche][0]


def libelle_tranche(tranche: str | None) -> str | None:
    if tranche is None or tranche not in TRANCHES_EFFECTIF:
        return None
    return TRANCHES_EFFECTIF[tranche][1]


def tranches_au_moins(minimum: int) -> list[str]:
    """Codes de tranche dont la borne basse est >= minimum (filtre côté source)."""
    return [code for code, (borne, _) in TRANCHES_EFFECTIF.items() if borne >= minimum]
