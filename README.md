# Data Pipeline B2B

API de **données d'entreprises françaises** pour la prospection B2B : on importe les entreprises
d'une zone et d'un secteur depuis l'API publique [Recherche d'entreprises](https://recherche-entreprises.api.gouv.fr/docs/)
(Sirene, data.gouv), on les nettoie et on les sert via une API sécurisée, avec export CSV pour Excel.

Exemple : *« toutes les entreprises du BTP de plus de 10 salariés dont le siège est dans le Rhône »*.

- **Extract** : `httpx` (pagination, respect du débit de l'API, nouvelles tentatives sur 429 / 5xx)
- **Transform** : `pydantic` v2 (SIREN/SIRET validés, effectifs et finances interprétés)
- **Conformité** : entreprises opposées à la prospection masquées par défaut et jamais exportées, diffusion restreinte exclue, aucun dirigeant stocké
- **Load** : `SQLAlchemy` 2 + **PostgreSQL** (upsert par SIREN `INSERT ... ON CONFLICT`, migrations **Alembic**)
- **API** : `FastAPI`, clé API (`X-API-KEY`), filtres secteur / zone / effectif, pagination, export CSV
- **Qualité** : `pytest` (couverture > 90 %), `ruff`, CI GitHub Actions sur PostgreSQL, image Docker non-root

## Structure

```
src/data_pipeline/
  config.py     # Paramètres lus depuis .env (pydantic-settings)
  models.py     # Table SQL "entreprises" (une seule définition)
  referentiels.py # Tranches d'effectif INSEE
  schemas.py    # Schémas Pydantic d'entrée / sortie
  database.py   # Moteur et sessions SQLAlchemy
  etl.py        # Pipeline Extract -> Transform -> Load
  migrate.py    # Applique les migrations Alembic
  migrations/   # Historique versionné du schéma SQL
  security.py   # Vérification de la clé API
  clients.py    # Création / révocation des clés client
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

# 3. Importer des entreprises (ici : BTP, siège dans le Rhône, 10 salariés et plus)
python -m data_pipeline.etl --departement 69 --section F --effectif-min 10

# 4. Lancer l'API
uvicorn data_pipeline.api:app --reload
```

Sans Docker, on peut faire un essai rapide sur SQLite avec `DATABASE_URL=sqlite:///./entreprises.db`.

Documentation interactive : http://127.0.0.1:8000/docs (bouton **Authorize** pour saisir la clé).

```powershell
$h = @{ "X-API-KEY" = "<ta clé>" }
Invoke-RestMethod "http://127.0.0.1:8000/entreprises?departement=69&effectif_min=20" -Headers $h
Invoke-WebRequest "http://127.0.0.1:8000/entreprises/export.csv?section=F" -Headers $h -OutFile entreprises.csv
```

## Configuration (`.env`)

| Variable | Rôle | Défaut |
|---|---|---|
| `API_KEYS` | Clés d'administration, séparées par des virgules (les clients sont en base) | aucune |
| `DATABASE_URL` | URL de la base (`postgres://` est accepté et converti pour psycopg) | `sqlite:///./entreprises.db` |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | Identifiants du Postgres lancé par Docker Compose | `app` / à définir / `entreprises` |
| `SIRENE_API_URL` | Source de l'ETL | API Recherche d'entreprises |
| `HTTP_TIMEOUT_SECONDS` / `HTTP_MAX_RETRIES` | Robustesse de l'extraction | `15` / `4` |
| `REQUEST_INTERVAL_SECONDS` | Pause entre deux pages (limite de débit de la source) | `0.2` |
| `LOG_LEVEL` | Niveau de logs | `INFO` |

Le fichier `.env` est ignoré par Git : **aucun secret ne doit être commité**.

## Clients et clés API

Chaque client a sa propre clé. Seule son empreinte SHA-256 est stockée en base : une fuite de la base ne révèle aucune clé.

```powershell
python -m data_pipeline.clients creer "ACME Prospection"   # affiche la clé UNE seule fois
python -m data_pipeline.clients lister                     # préfixe, état, dernier appel
python -m data_pipeline.clients revoquer dpb_Ab12Cd34      # effet immédiat, sans redémarrage
```

Les clés de la variable `API_KEYS` restent valables : ce sont tes clés d'administration.
Pour gérer les clients de l'API en ligne, lancer ces commandes en local avec `DATABASE_URL` pointant vers la base distante.

## Import (ETL)

```powershell
python -m data_pipeline.etl --departement 69 --section F --effectif-min 10   # BTP du Rhône, 10+ salariés
python -m data_pipeline.etl --naf 49.41A --departement 13 --max-pages 40     # transport routier de fret, 13
python -m data_pipeline.etl --help
```

| Option | Rôle |
|---|---|
| `--departement` | Département du **siège** (la source filtre sur les établissements, l'ETL ne garde que les sièges de la zone) |
| `--section` | Section NAF : `F` construction, `H` transport, `G` commerce, `J` information-communication, `M` conseil, etc. |
| `--naf` | Code NAF précis, ex. `62.01Z` (programmation informatique) |
| `--effectif-min` | Effectif salarié minimum (tranches INSEE) |
| `--q` | Recherche textuelle |
| `--max-pages` | Pages de 25 résultats (défaut 20, soit 500 entreprises). La source plafonne à 10 000 résultats par recherche |

Relancer un import met à jour les entreprises existantes, sans doublon.

## API

| Méthode | Route | Auth | Description |
|---|---|---|---|
| GET | `/` | non | Statut et version |
| GET | `/health` | non | Sonde de vie |
| GET | `/ready` | non | Vérifie que la base répond (503 sinon) |
| GET | `/entreprises` | oui | Recherche paginée (`limit` 1 à 100, `offset`), total dans l'en-tête `X-Total-Count`. `inclure_opposees=true` pour l'analyse de marché |
| GET | `/entreprises/export.csv` | oui | Fichier de prospection : mêmes filtres, CSV `;` pour Excel (10 000 lignes max), sans les entreprises opposées |
| GET | `/entreprises/{siren}` | oui | Une entreprise, 404 si absente |

Filtres : `departement`, `code_postal`, `commune` (partiel), `section`, `code_naf` (préfixe, ex. `49.4`),
`effectif_min`, `categorie` (`PME`, `ETI`, `GE`), `q` (nom).

Codes d'erreur : `401` clé absente, `403` clé invalide, `404` introuvable, `422` paramètre invalide.

## Données et conformité

- Source : base Sirene de l'INSEE via l'API Recherche d'entreprises (licence ouverte Etalab, à citer).
- Environ 70 % des entreprises ont fait **opposition à la prospection commerciale** (RNE, art. 21.2 RGPD,
  art. R.123-320 du Code de commerce). Elles sont importées avec l'indicateur `opposition_prospection`,
  **masquées par défaut** et **jamais présentes dans l'export CSV**. `inclure_opposees=true` les rend visibles
  pour l'analyse de marché ou les statistiques, usages autorisés, mais pas pour du démarchage.
- Les entreprises à **diffusion partielle** (INSEE, `statut_diffusion = P`) ne sont pas importées.
- Les **dirigeants** (personnes physiques) ne sont pas stockés. Attention : pour un entrepreneur individuel,
  le nom de l'entreprise est le nom d'une personne, et le RGPD s'applique à son usage en prospection.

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
docker compose run --rm etl --departement 69 --section F   # Lancer un import
docker compose logs -f api         # Suivre les logs
```

## Mise en ligne (Render)

Le fichier `render.yaml` décrit l'infrastructure : une base PostgreSQL et l'API (image Docker), à Francfort.

1. Sur https://render.com, se connecter avec GitHub, puis **New > Blueprint** et choisir ce dépôt.
2. Render demande la valeur de `API_KEYS` : y coller une ou plusieurs clés générées
   (`python -c "import secrets; print(secrets.token_urlsafe(32))"`).
3. Render crée la base, construit l'image, applique les migrations au démarrage et publie l'API en HTTPS
   (`https://data-pipeline-api.onrender.com/docs`). Chaque merge sur `main` avec une CI verte redéploie.
4. Premier import : copier l'**External Database URL** de la base (Dashboard > data-pipeline-db > Connect),
   puis en local :

```powershell
$env:DATABASE_URL = "<External Database URL>"
python -m data_pipeline.etl --departement 69 --section F --effectif-min 10
```

Plans gratuits pour démarrer (l'API se met en veille après 15 min sans trafic, la base gratuite est temporaire).
Pour un client payant : `0.5c-512mb` pour l'API et `0.1c-256mb` pour la base, à changer dans `render.yaml`.

## Feuille de route

- Quotas, limites de débit et journal des appels par client
- Enrichissement : établissements secondaires, conventions collectives, labels (RGE, Qualiopi)
- Logs structurés JSON et métriques
- Planification de l'ETL (cron / GitHub Actions / Airflow)
- Import planifié (cron Render) pour garder les données à jour
