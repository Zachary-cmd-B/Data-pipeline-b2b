"""Authentification par clé API (en-tête X-API-KEY).

Deux sources de clés :
- les clients, stockés en base (créés et révoqués sans redémarrage, voir `data_pipeline.clients`) ;
- les clés d'administration de la variable API_KEYS, pour toi et pour les tests.
"""

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader
from sqlalchemy.orm import Session

from data_pipeline.clients import find_active_client
from data_pipeline.config import Settings, get_settings
from data_pipeline.database import get_db

api_key_header = APIKeyHeader(name="X-API-KEY", auto_error=False)
LAST_CALL_RESOLUTION = timedelta(minutes=1)  # évite une écriture en base à chaque requête


@dataclass(frozen=True)
class Caller:
    nom: str
    client_id: int | None  # None pour une clé d'administration


def _is_admin_key(api_key: str, settings: Settings) -> bool:
    valid = False
    for key in settings.api_keys:  # comparaison à temps constant sur chaque clé
        if secrets.compare_digest(api_key.encode(), key.get_secret_value().encode()):
            valid = True
    return valid


def verify_api_key(
    api_key: str | None = Security(api_key_header),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> Caller:
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="En-tête X-API-KEY manquant",
            headers={"WWW-Authenticate": "APIKey"},
        )
    if _is_admin_key(api_key, settings):
        return Caller(nom="admin", client_id=None)

    client = find_active_client(db, api_key)
    if client is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Clé API invalide ou révoquée")

    now = datetime.now(UTC)
    last = client.dernier_appel
    if last is not None and last.tzinfo is None:  # SQLite ne conserve pas le fuseau
        last = last.replace(tzinfo=UTC)
    if last is None or now - last > LAST_CALL_RESOLUTION:
        client.dernier_appel = now
        db.commit()
    return Caller(nom=client.nom, client_id=client.id)
