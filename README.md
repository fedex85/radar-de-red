# Radar de Red

Mapa de la capacidad disponible en la red eléctrica española y radar de proyectos detectados en
boletines oficiales (BOE, BOPA, BOJA…), clasificados con IA.

> Estado: **paso 1 de 6** (esqueleto). Ver [PLAN.md](PLAN.md) para el plan completo y las
> decisiones de diseño.

## Stack

FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL 16 + PostGIS · Vue 3 + TypeScript + Vite ·
MapLibre GL · Docker Compose.

## Arrancar en local

Requisitos: Docker Desktop, Node 22+ y [uv](https://docs.astral.sh/uv/) (para el backend fuera
de Docker).

```sh
cp .env.example .env          # en PowerShell: Copy-Item .env.example .env
docker compose up --build     # base de datos + API en http://localhost:8000
```

Comprueba que responde: <http://localhost:8000/health> (y la documentación en
<http://localhost:8000/docs>).

Frontend:

```sh
cd frontend
npm install
npm run dev                   # http://localhost:5173
```

## Tests y calidad

```sh
# Backend
cd backend
uv sync
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest

# Tests de integración contra PostGIS (con `docker compose up db` en marcha)
uv run alembic upgrade head
RUN_INTEGRATION=1 uv run pytest   # PowerShell: $env:RUN_INTEGRATION=1; uv run pytest

# Frontend
cd frontend
npm run lint && npm run test:unit && npm run build
```

## Estructura

```
backend/    API FastAPI, migraciones Alembic y (próximamente) scrapers y clasificación
frontend/   Panel en Vue 3
PLAN.md     Plan por fases, decisiones y riesgos
CLAUDE.md   Reglas para agentes de IA que trabajen en el repo
```
