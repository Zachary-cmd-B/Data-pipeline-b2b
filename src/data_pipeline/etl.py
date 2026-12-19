"""Pipeline ETL : Extract (httpx) -> Transform (Pydantic) -> Load (SQLAlchemy).

Lancement : `python -m data_pipeline.etl`
"""

import logging
import sys
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import ValidationError
from sqlalchemy import Engine
from sqlalchemy.dialects import postgresql, sqlite

from data_pipeline.config import Settings, get_settings
from data_pipeline.database import get_engine, get_session_factory
from data_pipeline.models import Client
from data_pipeline.schemas import ClientIn

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PipelineReport:
    extraits: int
    valides: int
    rejetes: int
    charges: int


def extract(client: httpx.Client, url: str) -> list[dict[str, Any]]:
    """Récupère les données brutes. Lève une erreur si la source répond mal."""
    response = client.get(url)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, list):
        raise ValueError(f"Réponse inattendue de la source : liste attendue, reçu {type(data).__name__}")
    return data


def transform(items: list[dict[str, Any]]) -> tuple[list[ClientIn], int]:
    """Valide chaque enregistrement. Les lignes invalides sont journalisées puis écartées."""
    valides: list[ClientIn] = []
    rejetes = 0
    for item in items:
        try:
            valides.append(ClientIn.from_source(item))
        except (KeyError, TypeError, ValidationError) as exc:
            rejetes += 1
            item_id = item.get("id") if isinstance(item, dict) else None
            logger.warning("Enregistrement rejeté (id=%s) : %s", item_id, exc)
    return valides, rejetes


def load(clients: list[ClientIn], engine: Engine) -> int:
    """Upsert idempotent en une requête (INSERT ... ON CONFLICT DO UPDATE).

    Relancer le pipeline met à jour les lignes existantes sans dupliquer ni tout effacer.
    """
    if not clients:
        return 0
    rows = [c.model_dump() for c in clients]
    dialect = engine.dialect.name
    with get_session_factory(engine)() as session, session.begin():
        if dialect in ("postgresql", "sqlite"):
            insert = postgresql.insert if dialect == "postgresql" else sqlite.insert
            stmt = insert(Client).values(rows)
            update_cols = {col: stmt.excluded[col] for col in rows[0] if col != "id"}
            session.execute(stmt.on_conflict_do_update(index_elements=[Client.id], set_=update_cols))
        else:  # repli générique pour d'autres moteurs
            for row in rows:
                session.merge(Client(**row))
    return len(rows)


def run_pipeline(
    settings: Settings | None = None,
    http_client: httpx.Client | None = None,
    engine: Engine | None = None,
) -> PipelineReport:
    settings = settings or get_settings()
    engine = engine or get_engine()

    owns_client = http_client is None
    if http_client is None:
        http_client = httpx.Client(
            timeout=settings.http_timeout_seconds,
            transport=httpx.HTTPTransport(retries=settings.http_max_retries),
        )
    try:
        logger.info("[EXTRACT] %s", settings.source_url)
        raw = extract(http_client, settings.source_url)
    finally:
        if owns_client:
            http_client.close()

    logger.info("[TRANSFORM] %d enregistrements reçus", len(raw))
    valides, rejetes = transform(raw)

    logger.info("[LOAD] %d clients valides, %d rejetés", len(valides), rejetes)
    charges = load(valides, engine)

    report = PipelineReport(extraits=len(raw), valides=len(valides), rejetes=rejetes, charges=charges)
    logger.info("Pipeline terminé : %s", report)
    return report


def main() -> int:
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )
    try:
        run_pipeline(settings)
    except (httpx.HTTPError, ValueError):
        logger.exception("Échec du pipeline")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
