# Radar de Red

Mapa de la capacidad disponible en la red eléctrica española y radar de proyectos detectados en
boletines oficiales (BOE, BOPA, BOJA…), clasificados con IA.

> Estado: **paso 2 de 6** (scraper del BOE). Ver [PLAN.md](PLAN.md) para el plan completo y las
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

## Scraper del BOE

Descarga el sumario del día con la API de datos abiertos del BOE, se queda con lo relacionado
con energía (filtro por palabras clave en el título) y guarda cada publicación con su texto
completo, sin duplicados. Cada ejecución queda registrada en `scraper_runs`.

```sh
cd backend
uv run alembic upgrade head
uv run python -m app.scrapers boe                              # hoy
uv run python -m app.scrapers boe --date 2026-12-22            # un día
uv run python -m app.scrapers boe --from 2026-12-01 --to 2026-12-22
```

Notas:
- El texto completo se lee de `txt.php` (HTML). La versión `xml.php` está prohibida en el
  robots.txt del BOE.
- Domingos y días sin BOE quedan como `empty`, no como fallo.
- Si cambia la estructura del sumario, la ejecución queda como `failed` con la respuesta
  guardada en `raw_payload` para diagnosticarlo.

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
