# Data Pipeline B2B

Pipeline ETL et API REST pour exposer des données d'entreprises à des clients B2B.

- **Extract** : `httpx` (timeout, retries, contrôle du code HTTP)
- **Transform** : `pydantic` v2 (validation stricte, emails vérifiés, lignes invalides journalisées et écartées)
- **Load** : `SQLAlchemy` 2 + **PostgreSQL** (upsert natif `INSERT ... ON CONFLICT`, migrations **Alembic**)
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
  migrate.py    # Applique les migrations Alembic
  migrations/   # Historique versionné du schéma SQL
  security.py   # Vérification de la clé API
  api.py        # Application FastAPI
tests/          # Tests unitaires et d'intégration (sans réseau)
examples/       # Démonstrations Pydantic
```

## Démarrage local (Windows / PowerShell)

Prérequis : Python 3.11+ et Docker Desktop (pour PostgreSQL).

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -e ".[dev]"

# Configuration : copier le modèle puis remplir API_KEYS et POSTGRES_PASSWORD
# (le même mot de passe se retrouve dans DATABASE_URL)
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(32))"

# 1. Démarrer PostgreSQL (port 5432 ouvert uniquement en local)
docker compose up -d db

# 2. Créer / mettre à jour le schéma
python -m data_pipeline.migrate

# 3. Remplir la base
python -m data_pipeline.etl

# 4. Lancer l'API
uvicorn data_pipeline.api:app --reload
```

Sans Docker, on peut faire un essai rapide sur SQLite avec `DATABASE_URL=sqlite:///./entreprises.db`.

Documentation interactive : http://127.0.0.1:8000/docs (bouton **Authorize** pour saisir la clé).

```powershell
Invoke-RestMethod http://127.0.0.1:8000/clients?ville=gwen -Headers @{ "X-API-KEY" = "<ta clé>" }
```

## Configuration (`.env`)

| Variable | Rôle | Défaut |
|---|---|---|
| `API_KEYS` | Clés acceptées, séparées par des virgules (une par client) | aucune (tout est refusé) |
| `DATABASE_URL` | URL de la base (`postgres://` est accepté et converti pour psycopg) | `sqlite:///./entreprises.db` |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | Identifiants du Postgres lancé par Docker Compose | `app` / à définir / `entreprises` |
| `SOURCE_URL` | Source de l'ETL | jsonplaceholder |
| `HTTP_TIMEOUT_SECONDS` / `HTTP_MAX_RETRIES` | Robustesse de l'extraction | `10` / `3` |
| `LOG_LEVEL` | Niveau de logs | `INFO` |

Le fichier `.env` est ignoré par Git : **aucun secret ne doit être commité**.

## API

| Méthode | Route | Auth | Description |
|---|---|---|---|
| GET | `/` | non | Statut et version |
| GET | `/health` | non | Sonde de vie |
| GET | `/ready` | non | Vérifie que la base répond (503 sinon) |
| GET | `/clients?ville=&limit=&offset=` | oui | Liste paginée (`limit` entre 1 et 100) |
| GET | `/clients/{id}` | oui | Un client, 404 s'il n'existe pas |

Codes d'erreur : `401` clé absente, `403` clé invalide, `422` paramètre invalide.

## Tests et qualité

```powershell
pytest --cov=data_pipeline                     # SQLite en mémoire, rapide
$env:TEST_DATABASE_URL = "postgresql+psycopg://app:<mdp>@localhost:5432/entreprises_test"
pytest                                         # mêmes tests sur un vrai PostgreSQL (comme la CI)
# Attention : TEST_DATABASE_URL doit viser une base dédiée aux tests, elle est vidée à chaque test.
# Créer la base : docker compose exec db createdb -U app entreprises_test
ruff check .
ruff format .
```

## Migrations du schéma

Toute modification de `models.py` passe par une migration versionnée :

```powershell
alembic revision --autogenerate -m "ajout colonne siret"   # génère le fichier dans migrations/versions
python -m data_pipeline.migrate                            # l'applique
```

Un test vérifie que les migrations produisent exactement le schéma des modèles.

## Docker

```powershell
docker compose up --build -d       # PostgreSQL + API sur http://localhost:8000 (migrations appliquées au démarrage)
docker compose run --rm etl        # Lancer l'ETL sur la même base
docker compose logs -f api         # Suivre les logs
```

## Feuille de route

- Clés API stockées hachées en base, avec quotas par client
- Logs structurés JSON et métriques
- Planification de l'ETL (cron / GitHub Actions / Airflow)
- Déploiement (Render, Fly.io ou Scaleway) avec HTTPS
