# syntax=docker/dockerfile:1

# --- Étape 1 : construction des dépendances ---
FROM python:3.11-slim AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-deps .

# --- Étape 2 : image d'exécution minimale, utilisateur non-root ---
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    DATABASE_URL=sqlite:////app/data/entreprises.db \
    WEB_CONCURRENCY=2 \
    PORT=8000
RUN useradd --create-home --uid 1000 app && mkdir -p /app/data && chown app:app /app/data
COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health')" || exit 1
# Applique les migrations puis démarre l'API.
# PORT est fourni par l'hébergeur (Render, Railway...), WEB_CONCURRENCY = nombre de workers.
CMD ["sh", "-c", "python -m data_pipeline.migrate && exec uvicorn data_pipeline.api:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*' --workers ${WEB_CONCURRENCY}"]
