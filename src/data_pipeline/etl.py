"""Pipeline ETL : API Recherche d'entreprises -> validation Pydantic -> base SQL.

Exemples :
    python -m data_pipeline.etl --departement 69 --section F --effectif-min 10
    python -m data_pipeline.etl --naf 49.41A --departement 13 --max-pages 40
"""

import argparse
import logging
import sys
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any

import httpx
from pydantic import ValidationError
from sqlalchemy import Engine, func
from sqlalchemy.dialects import postgresql, sqlite

from data_pipeline.config import Settings, get_settings
from data_pipeline.database import get_engine, get_session_factory
from data_pipeline.models import Entreprise
from data_pipeline.referentiels import tranches_au_moins
from data_pipeline.schemas import EntrepriseIn

logger = logging.getLogger(__name__)

PER_PAGE = 25  # maximum autorisé par l'API
MAX_RESULTS_SOURCE = 10_000  # l'API ne pagine pas au-delà
RETRY_STATUSES = {429, 500, 502, 503, 504}


@dataclass(frozen=True)
class SearchQuery:
    """Critères de recherche transmis à l'API source."""

    departement: str | None = None
    section: str | None = None
    code_naf: str | None = None
    effectif_min: int | None = None
    q: str | None = None
    max_pages: int = 20

    def to_params(self) -> dict[str, str]:
        params: dict[str, str] = {"etat_administratif": "A", "per_page": str(PER_PAGE)}
        if self.departement:
            params["departement"] = self.departement
        if self.section:
            params["section_activite_principale"] = self.section.upper()
        if self.code_naf:
            params["activite_principale"] = self.code_naf.upper()
        if self.effectif_min is not None:
            params["tranche_effectif_salarie"] = ",".join(tranches_au_moins(self.effectif_min))
        if self.q:
            params["q"] = self.q
        if len(params) == 2:
            raise ValueError("Indiquer au moins un critère (département, secteur, NAF, effectif ou texte).")
        return params


@dataclass
class PipelineReport:
    extraits: int = 0
    valides: int = 0
    rejetes: int = 0
    opposees: int = 0  # chargées mais masquées des usages de prospection
    exclus: dict[str, int] = field(default_factory=dict)
    charges: int = 0


def _get(client: httpx.Client, url: str, params: dict[str, str], retries: int) -> dict[str, Any]:
    """GET avec nouvelles tentatives (backoff exponentiel) sur 429 et erreurs 5xx."""
    for attempt in range(retries + 1):
        response = client.get(url, params=params)
        if response.status_code not in RETRY_STATUSES or attempt == retries:
            break
        wait = float(response.headers.get("Retry-After", 2**attempt))
        logger.warning("Source indisponible (%s), nouvel essai dans %.0fs", response.status_code, wait)
        time.sleep(wait)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise ValueError("Réponse inattendue de la source : champ 'results' absent")
    return data


def extract(client: httpx.Client, settings: Settings, query: SearchQuery) -> Iterator[list[dict[str, Any]]]:
    """Itère sur les pages de résultats, en respectant le débit autorisé par l'API."""
    url = f"{settings.sirene_api_url.rstrip('/')}/search"
    params = query.to_params()
    page = 1
    while page <= query.max_pages:
        data = _get(client, url, {**params, "page": str(page)}, settings.http_max_retries)
        if page == 1:
            total = data.get("total_results", 0)
            logger.info("[EXTRACT] %s résultats côté source pour %s", total, params)
            if total >= MAX_RESULTS_SOURCE:
                logger.warning("Plus de %d résultats : affiner les critères pour tout couvrir.", total)
        yield data["results"]
        if page >= data.get("total_pages", page):
            break
        page += 1
        time.sleep(settings.request_interval_seconds)


def transform(
    items: list[dict[str, Any]], query: SearchQuery
) -> tuple[list[EntrepriseIn], int, dict[str, int]]:
    """Valide chaque entreprise et écarte celles qu'on ne doit pas (ou ne veut pas) stocker."""
    valides: list[EntrepriseIn] = []
    rejetes = 0
    exclus: dict[str, int] = {}

    def exclure(raison: str) -> None:
        exclus[raison] = exclus.get(raison, 0) + 1

    for item in items:
        # Diffusion partielle (INSEE) : les données ne doivent pas être rediffusées.
        # L'opposition à la prospection, elle, est stockée comme indicateur (voir EntrepriseIn).
        if item.get("statut_diffusion", "O") != "O":
            exclure("diffusion_restreinte")
            continue
        try:
            entreprise = EntrepriseIn.from_source(item)
        except (KeyError, TypeError, ValidationError) as exc:
            rejetes += 1
            logger.warning("Entreprise rejetée (siren=%s) : %s", item.get("siren"), exc)
            continue
        # Le filtre "departement" de la source porte sur les établissements :
        # on ne garde que les entreprises dont le siège est dans la zone demandée.
        if query.departement and entreprise.departement != query.departement:
            exclure("siege_hors_departement")
            continue
        valides.append(entreprise)
    return valides, rejetes, exclus


def load(entreprises: list[EntrepriseIn], engine: Engine) -> int:
    """Upsert idempotent par SIREN, en une requête (INSERT ... ON CONFLICT DO UPDATE)."""
    rows = list({e.siren: e.model_dump() for e in entreprises}.values())  # dédoublonnage
    if not rows:
        return 0
    dialect = engine.dialect.name
    with get_session_factory(engine)() as session, session.begin():
        if dialect in ("postgresql", "sqlite"):
            insert = postgresql.insert if dialect == "postgresql" else sqlite.insert
            stmt = insert(Entreprise).values(rows)
            update_cols: dict[str, Any] = {c: stmt.excluded[c] for c in rows[0] if c != "siren"}
            update_cols["mis_a_jour_le"] = func.now()
            session.execute(stmt.on_conflict_do_update(index_elements=[Entreprise.siren], set_=update_cols))
        else:  # repli générique pour d'autres moteurs
            for row in rows:
                session.merge(Entreprise(**row))
    return len(rows)


def run_pipeline(
    query: SearchQuery,
    settings: Settings | None = None,
    http_client: httpx.Client | None = None,
    engine: Engine | None = None,
) -> PipelineReport:
    settings = settings or get_settings()
    engine = engine or get_engine()
    report = PipelineReport()

    owns_client = http_client is None
    if http_client is None:
        http_client = httpx.Client(
            timeout=settings.http_timeout_seconds,
            headers={"User-Agent": "data-pipeline-b2b/1.3"},
            transport=httpx.HTTPTransport(retries=2),
        )
    try:
        for page in extract(http_client, settings, query):
            valides, rejetes, exclus = transform(page, query)
            report.extraits += len(page)
            report.valides += len(valides)
            report.opposees += sum(e.opposition_prospection for e in valides)
            report.rejetes += rejetes
            for raison, n in exclus.items():
                report.exclus[raison] = report.exclus.get(raison, 0) + n
            report.charges += load(valides, engine)  # chargement page par page
    finally:
        if owns_client:
            http_client.close()

    logger.info("Pipeline terminé : %s", report)
    return report


def parse_args(argv: Sequence[str] | None = None) -> SearchQuery:
    parser = argparse.ArgumentParser(
        description="Importe des entreprises depuis l'API Recherche d'entreprises."
    )
    parser.add_argument("--departement", help="Département du siège, ex. 69, 2A, 974")
    parser.add_argument("--section", help="Section NAF (lettre A à U), ex. F = construction")
    parser.add_argument("--naf", dest="code_naf", help="Code NAF précis, ex. 49.41A")
    parser.add_argument("--effectif-min", type=int, help="Effectif salarié minimum, ex. 10")
    parser.add_argument("--q", help="Recherche textuelle (nom, adresse...)")
    parser.add_argument("--max-pages", type=int, default=20, help="Pages de 25 résultats (défaut : 20)")
    args = parser.parse_args(argv)
    return SearchQuery(
        departement=args.departement,
        section=args.section,
        code_naf=args.code_naf,
        effectif_min=args.effectif_min,
        q=args.q,
        max_pages=args.max_pages,
    )


def main(argv: Sequence[str] | None = None) -> int:
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )
    try:
        query = parse_args(argv)
        run_pipeline(query, settings)
    except (httpx.HTTPError, ValueError):
        logger.exception("Échec du pipeline")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
