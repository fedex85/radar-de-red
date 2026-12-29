# Radar de Red

[![CI](https://github.com/fedex85/radar-de-red/actions/workflows/ci.yml/badge.svg)](https://github.com/fedex85/radar-de-red/actions/workflows/ci.yml)

Mapa de la capacidad disponible en la red eléctrica española y radar de proyectos detectados en
boletines oficiales (BOE, BOPA, BOJA…), clasificados con IA.

> Estado: **paso 4 de 6** (clasificación con IA). Ver [PLAN.md](PLAN.md) para el plan completo y las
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

## Capacidad de red (i-DE)

Descarga el CSV mensual de capacidad de acceso de generación que publica i-DE (Iberdrola) en
el formato estándar de la CNMC (Resolución de 30/04/2025, BOE-A-2025-9913) y guarda
subestaciones, puntos de conexión y un histórico de capacidad por fecha de publicación.

```sh
uv run python -m app.scrapers ide                    # última publicación
uv run python -m app.scrapers ide --date 2026-09-30  # la vigente en esa fecha (histórico)
```

Notas:
- Las coordenadas vienen en UTM ETRS89 (huso 30, 28 en Canarias y 31 en Baleares) y PostGIS
  las convierte a WGS84 (SRID 4326) al guardar.
- Una subestación tiene varios puntos de conexión, incluso a la misma tensión: la clave es el
  identificador del punto de conexión.
- El parser es común al formato CNMC: otra distribuidora solo necesita su propio `fetch`.
- La capacidad publicada es orientativa: cada solicitud requiere un estudio individual.

## Clasificación con IA

Clasifica las publicaciones guardadas con un LLM (Groq por defecto; Claude con
`LLM_PROVIDER=anthropic`) en una taxonomía cerrada y extrae promotor, potencia, provincia y
municipios. La salida es JSON validado con Pydantic; si no es válida, se devuelve el error al
modelo para que la corrija (hasta 3 intentos) y, si sigue fallando, queda como `failed` y se
reintenta en la siguiente ejecución.

```sh
uv run python -m app.classification --list-models   # modelos de Groq disponibles ahora
uv run python -m app.classification                 # clasifica hasta 20 pendientes
uv run python -m app.classification --limit 100
```

Notas:
- Se envía el título y el principio del texto (`CLASSIFICATION_MAX_INPUT_CHARS`). El texto del
  boletín va entre etiquetas y el prompt indica tratarlo como datos, nunca como instrucciones.
- Se guarda el modelo, la versión del prompt (`PROMPT_VERSION`), los caracteres enviados, un
  hash de la entrada, los intentos y la latencia, para poder auditar cada resultado.
- `model_confidence` es la confianza que declara el modelo, **sin calibrar**. Por debajo de
  `REVIEW_THRESHOLD` la clasificación queda marcada para revisión humana.
  `calibrated_confidence` se rellenará cuando haya revisiones suficientes para calibrarla.
- Cambiar de modelo o de versión de prompt vuelve a clasificar todo (queda el histórico).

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
