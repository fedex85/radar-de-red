# Radar de Red

[Español](README.md) · **English**

[![CI](https://github.com/fedex85/radar-de-red/actions/workflows/ci.yml/badge.svg)](https://github.com/fedex85/radar-de-red/actions/workflows/ci.yml)

Radar de Red ("Grid Radar") answers two questions about the Spanish electricity grid:

1. **Where is there capacity left** to connect a new power plant?
2. **Which energy projects are going through permitting**, and what stage are they at?

The information is public, but it is scattered across distribution companies' files and hundreds of
daily notices in official gazettes. The application downloads it every day, classifies the notices with
AI, groups them by project and shows everything on a map.

![Radar de Red dashboard with key figures, capacity map and gazette feed](docs/img/panel.jpg)

*Real data from 29 December 2026. The interface is in Spanish.*

## Contents

- [What the dashboard shows](#what-the-dashboard-shows)
- [How it works](#how-it-works)
- [Decisions worth explaining](#decisions-worth-explaining)
- [Tech stack](#tech-stack)
- [Getting started](#getting-started)
- [Deploying the demo](#deploying-the-demo)
- [Tests and quality](#tests-and-quality)
- [Limitations and improvements](#limitations-and-improvements)
- [Sources and attribution](#sources-and-attribution)

## What the dashboard shows

### The map

![Map detail with seven numbered elements](docs/img/mapa-explicado.jpg)

1. **Ring:** several nearby substations. The number says how many, and the outline shows what share has
   high, medium or no capacity. Clicking it zooms in.
2. **Solid green dot:** a substation with 10 MW or more available at its best connection point.
3. **Hollow red circle:** a substation with no capacity left. Both colour and shape change, so it also
   works for colour-blind users.
4. **Diamond:** a project in permitting, with its power.
5. **Detail:** project data and a link to the official notice.
6. **Notice:** published capacity is indicative; every request needs a study by the grid operator.
7. **Link to the table:** the project picked on the map is highlighted in the table, and vice versa.

### The projects

![Project table with technology, power, location and latest step](docs/img/proyectos.jpg)

A project appears in several notices while it is being processed. The table brings them together in a
single row, with the latest step and the history. It can be sorted, filtered by technology and searched
by name, developer, province or case number.

### On mobile

<img src="docs/img/movil.jpg" alt="Radar de Red map on a phone" width="300">

## How it works

```mermaid
flowchart LR
    BOE["BOE<br/>open data API"] --> S
    BOPA["BOPA<br/>HTML and PDF"] --> S
    IDE["i-DE<br/>monthly CSV"] --> S
    subgraph W["Scheduled worker"]
        S["Scrapers"] --> F["Keyword<br/>filter"]
        F --> C["AI<br/>classification"]
        C --> P["Project<br/>matching"]
    end
    S --> DB[("PostgreSQL<br/>+ PostGIS")]
    C --> DB
    P --> DB
    DB --> API["API<br/>FastAPI"]
    API --> UI["Dashboard<br/>Vue + MapLibre"]
```

1. **Download.** The worker checks the gazettes twice a day and grid capacity once a day. If it has been
   down, it catches up on the missing days.
2. **Filter.** Only notices with energy terms in the title reach the AI.
3. **Classification.** An LLM assigns the permitting step and technology, and extracts developer, power
   and municipality. The answer is validated JSON; if it is wrong, the error is sent back so the model
   can fix it.
4. **Matching.** The notice is checked against the projects that already exist.
5. **Access.** The API serves GeoJSON and key figures, and the dashboard displays them.

### Current sources

| Source | What it provides | How it is read |
|---|---|---|
| BOE (Spain's official gazette) | Notices and decisions from the whole country | Open data API; text in HTML |
| BOPA (Asturias regional gazette) | Regional permits | HTML summary; text in PDF |
| i-DE (Iberdrola's distribution company) | Capacity of 1,065 substations and 2,989 connection points | CSV in the common format set by the regulator (CNMC) |

### When two notices are the same project

```mermaid
flowchart TD
    A["New notice"] --> B{"Same case<br/>number?"}
    B -- Yes --> J["Joins the project"]
    B -- No --> C{"A different number from<br/>the same registry?"}
    C -- Yes --> N["New project"]
    C -- No --> D{"Do name, province<br/>and technology match?"}
    D -- No --> N
    D -- Yes --> E{"And also developer<br/>or power ±10%?"}
    E -- Yes --> J
    E -- No --> N
```

When in doubt, they stay apart: a duplicate can be seen and fixed, but a wrong merge mixes data without
anyone noticing. The dashboard shows why each notice was joined.

## Decisions worth explaining

- **The AI proposes and the code checks.** The BOE published a plant of "2,220 MW", with a Spanish
  decimal comma (2.22 MW). The model read 2220 MW, with 97% confidence. Power is now checked against the
  original text, and the AI's answer is kept unchanged so it can be audited.
- **Confidence is not calibrated, and the dashboard says so.** The percentage is the one the model
  reports. Below 90%, the notice is flagged for human review.
- **robots.txt is truly respected.** Python's standard parser does not understand the wildcards used by
  the BOPA site and treated forbidden pages as allowed. The project has its own parser, following
  RFC 9309, plus pauses between requests and retries.
- **Days without a gazette cause no mix-ups.** On those days the BOPA site silently shows the latest
  issue. The scraper checks the date in the heading before saving anything.
- **One failure does not stop the rest.** Every run is logged. If a site changes its structure, the
  response is stored so the problem can be diagnosed.
- **No made-up data.** If a municipality is ambiguous, the project is not drawn on the map.

## Tech stack

| Part | Tools |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic, APScheduler |
| Data | PostgreSQL 16 with PostGIS |
| Scraping | httpx, BeautifulSoup, pdfplumber |
| AI | Groq by default; Claude by changing an environment variable |
| Frontend | Vue 3, TypeScript, Vite, MapLibre GL; types generated from OpenAPI |
| Infrastructure | Docker Compose, Caddy, GitHub Actions |

```
backend/    API, scrapers, classification, projects, worker and migrations
frontend/   Dashboard and Caddy configuration
docs/       Images for this document
PLAN.md     Phased plan, decisions and risks (in Spanish)
CLAUDE.md   Rules for AI agents working in the repository (in Spanish)
```

## Getting started

You need Docker, Node 22 or later and [uv](https://docs.astral.sh/uv/). To classify notices you also need
a free [Groq](https://console.groq.com/keys) key.

```sh
cp .env.example .env              # PowerShell: Copy-Item .env.example .env
docker compose up -d db

cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.worker --once          # download, classify and match
uv run uvicorn app.main:app --reload        # API at http://localhost:8000/docs
```

In another terminal:

```sh
cd frontend
npm install
npm run dev                                 # dashboard at http://localhost:5173
```

In `.env`, set the database password (also inside `DATABASE_URL`), `GROQ_API_KEY` and `GROQ_MODEL`. List
the available models with `uv run python -m app.classification --list-models`.

> The first run downloads two weeks of gazettes. Groq's free plan allows about 60 classifications a day;
> if the quota runs out, the worker stops and the next run picks up where it left off.

<details>
<summary><strong>Running each step on its own</strong></summary>

```sh
uv run python -m app.scrapers boe                                    # today
uv run python -m app.scrapers bopa --date 2026-12-17                 # one day
uv run python -m app.scrapers boe --from 2026-12-01 --to 2026-12-22  # a period
uv run python -m app.scrapers ide                                    # latest published capacity
uv run python -m app.scrapers ide --date 2026-09-30                  # the one in force on that date

uv run python -m app.classification --limit 100     # classify what is pending
uv run python -m app.projects                       # match what is new
uv run python -m app.projects --rebuild             # match again from scratch

uv run python -m app.worker                         # keep running on schedule
```

Running any of these commands again does not create duplicates.

</details>

## Deploying the demo

The `demo` profile in Docker Compose starts the database, the API, the worker and the dashboard served by
Caddy:

```sh
docker compose --profile demo up -d --build         # http://localhost:8080
```

On a server with ports 80 and 443 open and a domain pointing to its IP, add this to `.env` and run the
same command. The HTTPS certificate is obtained and renewed automatically.

```sh
APP_ENV=production
SITE_ADDRESS=radar.example.com
WEB_HTTP_PORT=80
WEB_HTTPS_PORT=443
```

The database and the API only listen on the server itself, and only the worker receives the AI keys.

## Tests and quality

More than 200 tests across backend and frontend. Scraping tests use trimmed real responses (and sample PDFs), so they do
not depend on the network. CI runs everything on every change and checks that the demo starts in Docker.

```sh
# backend/ (RUN_INTEGRATION=1 adds the tests against PostGIS; use a database just for testing)
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest

# frontend/
npm run lint && npm run test:unit && npm run build
```

> Integration tests **empty the tables** of the database set in `DATABASE_URL`.

## Limitations and improvements

**Current limitations**

- Only i-DE capacity data is available: areas served by other companies appear empty.
- It shows capacity for generation, not for demand.
- Projects are placed at the centre of the municipality, not on their plot.
- The AI's confidence is not calibrated.

**Next features**

- [ ] More distribution companies and regional gazettes (BOJA, DOGC…).
- [ ] Human review queue with login.
- [ ] Calibrate confidence once there are about 200 reviews.
- [ ] Substation detail with capacity history; the API already provides it.
- [ ] Telegram bot with alerts and queries.
- [ ] Scraper repairs proposed by AI and approved by a person.

**Pending optimisations**

- [ ] Paginate projects on the server: the dashboard loads up to 500 at once.
- [ ] Cache API responses, which only change a couple of times a day.
- [ ] Send only the useful paragraphs to the AI, to use fewer tokens per notice.
- [ ] Reduce the size of the map code (about 270 kB compressed), which is already loaded separately.

## Sources and attribution

- Gazettes: Agencia Estatal Boletín Oficial del Estado and Boletín Oficial del Principado de Asturias.
- Grid capacity: i-DE Redes Eléctricas Inteligentes.
- Administrative boundaries and municipalities: © Instituto Geográfico Nacional, CC-BY 4.0, via
  [es-atlas](https://github.com/martgnz/es-atlas).
- Base map: OpenFreeMap © OpenMapTiles, data from OpenStreetMap.

Personal project, not affiliated with any of these organisations. The official information is the one
published by each source.
