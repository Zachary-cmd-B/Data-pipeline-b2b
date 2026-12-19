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

    # Base de données : SQLite en local, PostgreSQL en production
    # (ex. postgresql+psycopg://user:mdp@host:5432/db).
    database_url: str = "sqlite:///./entreprises.db"

    # Clés API acceptées, séparées par des virgules dans le .env (une par client).
    api_keys: Annotated[list[SecretStr], NoDecode] = Field(default_factory=list)

    # Source de données de l'ETL.
    source_url: str = "https://jsonplaceholder.typicode.com/users"
    http_timeout_seconds: float = 10.0
    http_max_retries: int = 3

    log_level: str = "INFO"

    @field_validator("api_keys", mode="before")
    @classmethod
    def _split_keys(cls, value: object) -> object:
        if isinstance(value, str):
            return [k.strip() for k in value.split(",") if k.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
