"""API REST FastAPI exposant les clients.

Lancement : `uvicorn data_pipeline.api:app --reload`
"""

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, status
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from data_pipeline import __version__
from data_pipeline.database import get_db
from data_pipeline.models import Client
from data_pipeline.schemas import ClientOut, Status
from data_pipeline.security import verify_api_key

app = FastAPI(
    title="Plateforme Data Entreprises",
    description="API B2B protégée par clé API (en-tête `X-API-KEY`).",
    version=__version__,
)

DbSession = Annotated[Session, Depends(get_db)]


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
    "/clients",
    response_model=list[ClientOut],
    dependencies=[Depends(verify_api_key)],
    tags=["clients"],
)
def list_clients(
    db: DbSession,
    ville: Annotated[
        str | None, Query(max_length=100, description="Filtre partiel, insensible à la casse")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Client]:
    stmt = select(Client).order_by(Client.id)
    if ville:
        stmt = stmt.where(Client.ville.ilike(f"%{ville}%"))
    return list(db.scalars(stmt.offset(offset).limit(limit)))


@app.get(
    "/clients/{client_id}",
    response_model=ClientOut,
    dependencies=[Depends(verify_api_key)],
    tags=["clients"],
    responses={404: {"description": "Client introuvable"}},
)
def get_client(client_id: int, db: DbSession) -> Client:
    client = db.get(Client, client_id)
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client introuvable")
    return client
