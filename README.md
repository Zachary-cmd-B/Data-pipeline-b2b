# Data Pipeline B2B

Pipeline ETL et API REST pour exposer des données d'entreprises à des clients B2B.

- **Extract** : `httpx` (timeout, retries, contrôle du code HTTP)
- **Transform** : `pydantic` v2 (validation stricte, emails vérifiés, lignes invalides journalisées et écartées)
- **Load** : `SQLAlchemy` 2 (upsert idempotent, SQLite en local, PostgreSQL prêt)
- **API** : `FastAPI` + `Uvicorn`, authentification par clé API (`X-API-KEY`), pagination bornée
- **Qualité** : `pytest` (couverture > 85 %), `ruff`, CI GitHub Actions, image Docker non-root

## Structure

```
src/data_pipeline/
  config.py     # Paramètres lus depuis .env (pydantic-settings)
  models.py     # Table SQL "clients" (une seule définition)
  schemas.py    # Schémas Pydantic d'entrée / sortie
  database.py   # Moteur et sessions SQLAlchemy
  etl.py        # Pipeline Extract -> Transform -> Load
  security.py   # Vérification de la clé API
  api.py        # Application FastAPI
tests/          # Tests unitaires et d'intégration (sans réseau)
examples/       # Démonstrations Pydantic
```

## Démarrage local (Windows / PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -e ".[dev]"

# Configuration : copier le modèle puis y mettre une vraie clé
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(32))"   # coller le résultat dans API_KEYS

# 1. Remplir la base
python -m data_pipeline.etl

# 2. Lancer l'API
uvicorn data_pipeline.api:app --reload
```

Documentation interactive : http://127.0.0.1:8000/docs (bouton **Authorize** pour saisir la clé).

```powershell
Invoke-RestMethod http://127.0.0.1:8000/clients?ville=gwen -Headers @{ "X-API-KEY" = "<ta clé>" }
```

## Configuration (`.env`)

| Variable | Rôle | Défaut |
|---|---|---|
| `API_KEYS` | Clés acceptées, séparées par des virgules (une par client) | aucune (tout est refusé) |
| `DATABASE_URL` | URL SQLAlchemy | `sqlite:///./entreprises.db` |
| `SOURCE_URL` | Source de l'ETL | jsonplaceholder |
| `HTTP_TIMEOUT_SECONDS` / `HTTP_MAX_RETRIES` | Robustesse de l'extraction | `10` / `3` |
| `LOG_LEVEL` | Niveau de logs | `INFO` |

Le fichier `.env` est ignoré par Git : **aucun secret ne doit être commité**.

## API

| Méthode | Route | Auth | Description |
|---|---|---|---|
| GET | `/` | non | Statut et version |
| GET | `/health` | non | Sonde de vie |
| GET | `/clients?ville=&limit=&offset=` | oui | Liste paginée (`limit` entre 1 et 100) |
| GET | `/clients/{id}` | oui | Un client, 404 s'il n'existe pas |

Codes d'erreur : `401` clé absente, `403` clé invalide, `422` paramètre invalide.

## Tests et qualité

```powershell
pytest --cov=data_pipeline
ruff check .
ruff format .
```

## Docker

```powershell
docker compose up --build          # API sur http://localhost:8000
docker compose run --rm etl        # Lancer l'ETL dans le même volume de données
```

## Feuille de route

- PostgreSQL + migrations Alembic
- Clés API stockées hachées en base, avec quotas par client
- Logs structurés JSON et métriques
- Planification de l'ETL (cron / GitHub Actions / Airflow)
- Déploiement (Render, Fly.io ou Scaleway) avec HTTPS
