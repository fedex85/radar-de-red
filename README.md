# Radar de Red

[![CI](https://github.com/fedex85/radar-de-red/actions/workflows/ci.yml/badge.svg)](https://github.com/fedex85/radar-de-red/actions/workflows/ci.yml)

Mapa de la capacidad disponible en la red eléctrica española y radar de proyectos detectados en
boletines oficiales (BOE, BOPA, BOJA…), clasificados con IA.

> Estado: scrapers, clasificación con IA, proyectos, API, panel y actualización automática en
> marcha. Ver [PLAN.md](PLAN.md) para el plan completo y las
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
- Si se agota el cupo diario del LLM, se detiene sin marcar fallos y la siguiente pasada retoma lo
  pendiente. Con el plan gratuito de Groq (200.000 tokens al día para `openai/gpt-oss-120b`) caben
  unas 60 publicaciones al día.
- Cambiar de modelo o de versión de prompt vuelve a clasificar todo (queda el histórico).

## Proyectos

Un proyecto aparece en varios anuncios a lo largo de su tramitación. El worker los agrupa después
de clasificar; a mano:

```sh
uv run python -m app.projects            # añade lo nuevo
uv run python -m app.projects --rebuild  # reagrupa desde cero (cambian los identificadores)
```

Reglas, en este orden (`app/projects/matching.py`):
1. **Mismo expediente** (`PFot-588`, `PFOT-031-ALM`…): mismo proyecto, aunque cambien el nombre o
   la potencia. Expedientes distintos nunca se unen.
2. Sin expediente en alguno de los dos: nombre casi idéntico, misma provincia, tecnología
   compatible y, además, mismo promotor o una potencia parecida (±10 %).
3. Ante la duda, proyectos separados. «Centaurus IV» y «Centaurus VI» no se unen.

Cada unión guarda la regla que la causó (`project_events.match_method`) y se ve en el panel.

## Worker: datos al día

Un proceso aparte (APScheduler) descarga el BOE a las 8:30 y a las 12:30, clasifica lo nuevo y
comprueba la capacidad de i-DE a las 9:15, hora de Madrid. También hace una pasada al arrancar.

```sh
uv run python -m app.worker --once   # una pasada completa y termina
uv run python -m app.worker          # se queda en marcha
```

Notas:
- Recupera los días del BOE que falten (`WORKER_LOOKBACK_DAYS`, 14 por defecto). La primera
  pasada descarga dos semanas y gasta llamadas al LLM.
- Un solo hilo: las tareas no se solapan. Si el BOE falla dos veces seguidas, espera a la
  siguiente hora programada.
- Sin clave de LLM, descarga igualmente y deja las publicaciones sin clasificar.

## Panel

- Cada anillo del mapa agrupa subestaciones y reparte su contorno entre los niveles de
  capacidad. Se distinguen también por forma y texto, no solo por color.
- Los rombos son proyectos del BOE situados en el **centro del municipio** que extrajo la IA. Si
  el municipio es ambiguo o no se reconoce, el proyecto no se dibuja.

## Desplegar la demo

Un servidor con Docker, los puertos 80 y 443 abiertos y un dominio que apunte a su IP:

```sh
git clone https://github.com/fedex85/radar-de-red.git && cd radar-de-red
cp .env.example .env     # clave de base de datos, claves de Groq y las variables de abajo
docker compose --profile demo up -d --build
```

```sh
APP_ENV=production
SITE_ADDRESS=radar.ejemplo.es
WEB_HTTP_PORT=80
WEB_HTTPS_PORT=443
```

Caddy sirve el panel, reenvía `/api` y `/health` al backend y gestiona el certificado HTTPS. La
base de datos y el backend solo escuchan en el propio servidor. Para probarlo en local basta el
último comando con los valores por defecto: <http://localhost:8080>.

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
backend/    API FastAPI, migraciones Alembic, scrapers, clasificación, proyectos y worker
frontend/   Panel en Vue 3 (y Caddy para servirlo en la demo)
PLAN.md     Plan por fases, decisiones y riesgos
CLAUDE.md   Reglas para agentes de IA que trabajen en el repo
```

## Fuentes y atribuciones

- Boletines: Agencia Estatal Boletín Oficial del Estado (datos abiertos).
- Capacidad de red: i-DE Redes Eléctricas Inteligentes.
- Límites administrativos y municipios: © Instituto Geográfico Nacional, CC-BY 4.0, a través de
  [es-atlas](https://github.com/martgnz/es-atlas).
- Mapa base: OpenFreeMap © OpenMapTiles, datos de OpenStreetMap.
