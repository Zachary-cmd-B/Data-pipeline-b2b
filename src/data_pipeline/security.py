"""Authentification par clé API (en-tête X-API-KEY)."""

import secrets

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader

from data_pipeline.config import Settings, get_settings

api_key_header = APIKeyHeader(name="X-API-KEY", auto_error=False)


def verify_api_key(
    api_key: str | None = Security(api_key_header),
    settings: Settings = Depends(get_settings),
) -> str:
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="En-tête X-API-KEY manquant",
            headers={"WWW-Authenticate": "APIKey"},
        )
    # Comparaison à temps constant sur chaque clé : évite les attaques temporelles.
    valid = False
    for key in settings.api_keys:
        if secrets.compare_digest(api_key.encode(), key.get_secret_value().encode()):
            valid = True
    if not valid:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Clé API invalide")
    return api_key
