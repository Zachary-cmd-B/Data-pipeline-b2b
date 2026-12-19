"""API REST FastAPI exposant les entreprises.

Lancement : `uvicorn data_pipeline.api:app --reload`
"""

import csv
import io
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Path, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import Select, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from data_pipeline import __version__
from data_pipeline.database import get_db
from data_pipeline.models import Entreprise
from data_pipeline.schemas import EntrepriseOut, Status
from data_pipeline.security import verify_api_key

app = FastAPI(
    title="Plateforme Data Entreprises",
    description=(
        "API B2B de données d'entreprises françaises (source : API Recherche d'entreprises, data.gouv). "
        "Authentification par clé API (en-tête `X-API-KEY`)."
    ),
    version=__version__,
)

DbSession = Annotated[Session, Depends(get_db)]
EXPORT_MAX = 10_000


@dataclass
class EntrepriseFilters:
    """Filtres communs à la recherche et à l'export."""

    departement: Annotated[str | None, Query(max_length=3, description="Département du siège, ex. 69")] = None
    code_postal: Annotated[str | None, Query(max_length=10)] = None
    commune: Annotated[str | None, Query(max_length=100, description="Recherche partielle")] = None
    section: Annotated[str | None, Query(pattern=r"^[A-Ua-u]$", description="Section NAF, ex. F")] = None
    code_naf: Annotated[str | None, Query(max_length=10, description="Préfixe NAF, ex. 49.4 ou 49.41A")] = (
        None
    )
    effectif_min: Annotated[int | None, Query(ge=0, description="Effectif salarié minimum")] = None
    categorie: Annotated[str | None, Query(pattern=r"^(PME|ETI|GE)$")] = None
    q: Annotated[str | None, Query(max_length=100, description="Recherche dans le nom")] = None

    def apply(self, stmt: Select, inclure_opposees: bool = False) -> Select:
        if not inclure_opposees:
            stmt = stmt.where(Entreprise.opposition_prospection.is_(False))
        if self.departement:
            stmt = stmt.where(Entreprise.departement == self.departement)
        if self.code_postal:
            stmt = stmt.where(Entreprise.code_postal == self.code_postal)
        if self.commune:
            stmt = stmt.where(Entreprise.commune.ilike(f"%{self.commune}%"))
        if self.section:
            stmt = stmt.where(Entreprise.section_naf == self.section.upper())
        if self.code_naf:
            stmt = stmt.where(Entreprise.code_naf.startswith(self.code_naf.upper()))
        if self.effectif_min is not None:
            stmt = stmt.where(Entreprise.effectif_min >= self.effectif_min)
        if self.categorie:
            stmt = stmt.where(Entreprise.categorie == self.categorie)
        if self.q:
            stmt = stmt.where(Entreprise.nom.ilike(f"%{self.q}%"))
        return stmt


Filters = Annotated[EntrepriseFilters, Depends()]


@app.get("/", response_model=Status, tags=["statut"])
def root() -> Status:
    return Status(statut="API active", version=__version__, documentation="/docs")


@app.get("/health", tags=["statut"])
def health() -> dict[str, str]:
    """Sonde de vie pour Docker / l'hébergeur."""
    return {"status": "ok"}


@app.get("/ready", tags=["statut"], responses={503: {"description": "Base de données injoignable"}})
def ready(db: DbSession) -> dict[str, str]:
    """Sonde de disponibilité : vérifie que la base répond avant de recevoir du trafic."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Base indisponible"
        ) from exc
    return {"status": "ready"}


@app.get(
    "/entreprises",
    response_model=list[EntrepriseOut],
    dependencies=[Depends(verify_api_key)],
    tags=["entreprises"],
)
def list_entreprises(
    db: DbSession,
    filters: Filters,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    inclure_opposees: Annotated[
        bool,
        Query(
            description=(
                "Inclure les entreprises opposées à la prospection commerciale (art. 21.2 RGPD). "
                "Réservé à l'analyse de marché : interdit pour du démarchage."
            )
        ),
    ] = False,
) -> list[Entreprise]:
    """Recherche paginée. Le nombre total de résultats est renvoyé dans l'en-tête `X-Total-Count`.

    Par défaut, seules les entreprises prospectables sont renvoyées.
    """
    base = filters.apply(select(Entreprise), inclure_opposees=inclure_opposees)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    response.headers["X-Total-Count"] = str(total)
    return list(db.scalars(base.order_by(Entreprise.nom, Entreprise.siren).offset(offset).limit(limit)))


CSV_COLUMNS = [
    c for c in EntrepriseOut.model_fields if c not in {"latitude", "longitude", "opposition_prospection"}
] + ["effectif"]


@app.get(
    "/entreprises/export.csv",
    dependencies=[Depends(verify_api_key)],
    tags=["entreprises"],
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}}, "description": "Fichier CSV (séparateur ;)"}},
)
def export_entreprises(db: DbSession, filters: Filters) -> StreamingResponse:
    """Export CSV pour la prospection (10 000 lignes max), ouvrable dans Excel.

    Les entreprises opposées à la prospection commerciale n'y figurent jamais.
    """
    stmt = filters.apply(select(Entreprise)).order_by(Entreprise.nom, Entreprise.siren).limit(EXPORT_MAX)
    rows = [EntrepriseOut.model_validate(e).model_dump() for e in db.scalars(stmt)]

    def generate() -> Iterator[str]:
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS, delimiter=";", extrasaction="ignore")
        buffer.write("\ufeff")  # BOM : accents corrects dans Excel
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate()
        yield buffer.getvalue()

    return StreamingResponse(
        generate(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="entreprises.csv"'},
    )


@app.get(
    "/entreprises/{siren}",
    response_model=EntrepriseOut,
    dependencies=[Depends(verify_api_key)],
    tags=["entreprises"],
    responses={404: {"description": "Entreprise introuvable"}},
)
def get_entreprise(siren: Annotated[str, Path(pattern=r"^\d{9}$")], db: DbSession) -> Entreprise:
    entreprise = db.get(Entreprise, siren)
    if entreprise is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entreprise introuvable")
    return entreprise
