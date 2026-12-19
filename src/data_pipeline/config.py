"""Configuration centralisée, lue depuis les variables d'environnement et le fichier .env."""

from functools import lru_cache
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Base de données : PostgreSQL en production (postgresql+psycopg://user:mdp@host:5432/db),
    # SQLite possible pour un essai rapide en local.
    database_url: str = "sqlite:///./entreprises.db"

    # Clés API acceptées, séparées par des virgules dans le .env (une par client).
    api_keys: Annotated[list[SecretStr], NoDecode] = Field(default_factory=list)

    # Source de l'ETL : API publique Recherche d'entreprises (data.gouv, sans clé).
    sirene_api_url: str = "https://recherche-entreprises.api.gouv.fr"
    http_timeout_seconds: float = 15.0
    http_max_retries: int = 4
    # L'API publique tolère ~7 requêtes/seconde : on reste en dessous.
    request_interval_seconds: float = 0.2

    log_level: str = "INFO"

    @field_validator("database_url")
    @classmethod
    def _normalize_db_url(cls, value: str) -> str:
        # Les hébergeurs (Render, Heroku, Scaleway...) fournissent souvent postgres:// :
        # on force le driver psycopg 3 utilisé par le projet.
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value.removeprefix(prefix)
        return value

    @field_validator("api_keys", mode="before")
    @classmethod
    def _split_keys(cls, value: object) -> object:
        if isinstance(value, str):
            return [k.strip() for k in value.split(",") if k.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
