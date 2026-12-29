# Radar de Red

[Español](README.md) · **English**

[![CI](https://github.com/fedex85/radar-de-red/actions/workflows/ci.yml/badge.svg)](https://github.com/fedex85/radar-de-red/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostGIS](https://img.shields.io/badge/PostgreSQL-PostGIS-4169E1?logo=postgresql&logoColor=white)
![Vue 3](https://img.shields.io/badge/Vue-3-4FC08D?logo=vuedotjs&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)

**A map that shows where the Spanish electricity grid still has room, and which energy projects are going
through permitting.** The name means "Grid Radar".

![Tour of Radar de Red: dashboard, map, project detail, table and mobile](docs/img/recorrido.en.gif)

*Real data from 29 December 2026. The interface is in Spanish.*

## The problem it solves

Before building a solar plant, a wind farm or a battery, you need to know two things: whether there is
capacity to connect nearby, and which other projects are under way. It is all public, but scattered:

- **Capacity** is published by each distribution company, in files with thousands of rows.
- **Projects** appear in official gazettes, among hundreds of unrelated notices.

Radar de Red downloads that information every day, uses AI to understand the notices and brings everything
together on one screen.

## What you can do with it

### See where there is capacity

![Map detail with seven numbered elements](docs/img/mapa-explicado.jpg)

| | What it is | What it means |
|:-:|---|---|
| **1** | Ring with a number | Several substations together. The outline shows what share has capacity |
| **2** | Green dot | Substation with 10 MW or more available |
| **3** | Hollow red circle | Substation with no capacity left |
| **4** | White diamond | Project in permitting, with its power |
| **5** | Detail window | Project data and a link to the official notice |
| **6** | Notice | The figure is indicative: every request needs a study |
| **7** | Highlighted row | The project picked on the map, also shown in the table |

### Follow the projects

![Project table with technology, power, location and latest step](docs/img/proyectos.jpg)

Each row brings together all the notices about one project. You can search, sort, filter by technology and
open the permitting history.

### Get a summary by email (optional)

<img src="docs/img/correo.jpg" alt="Radar de Red email with five new projects and links to the official gazette" width="460">

Anyone who would rather not open the dashboard every day can get an email with new projects, permits that
move forward and substations that gain or lose all their capacity. It can be filtered by province and
technology. It is off by default: [how to turn it on](#turning-on-the-email-summary).

## How it works

```mermaid
flowchart TB
    BOE["BOE<br/>open data API"] --> S
    BOPA["BOPA<br/>HTML and PDF"] --> S
    IDE["i-DE<br/>monthly CSV"] --> DB
    S["Scrapers"] --> F["Keyword<br/>filter"]
    F --> C["AI<br/>classification"]
    C --> P["Project<br/>matching"]
    P --> DB[("PostgreSQL<br/>+ PostGIS")]
    DB --> API["API<br/>FastAPI"]
    API --> UI["Dashboard<br/>Vue + MapLibre"]
```

1. **Downloads** the gazettes and grid capacity daily, and catches up on missing days.
2. **Filters** the notices about energy.
3. **Classifies each notice with AI**: which permitting step, which technology, who is behind it, how many
   MW and in which municipality.
4. **Groups** the notices that belong to the same project.
5. **Shows** the result on the map and in the table.

| Source | What it provides | How it is read |
|---|---|---|
| [BOE](https://www.boe.es), Spain's official gazette | Notices from the whole country | Open data API and HTML |
| [BOPA](https://miprincipado.asturias.es/bopa), Asturias regional gazette | Regional permits | HTML and PDF |
| [i-DE](https://www.i-de.es) (Iberdrola) | Capacity of 1,065 substations | Monthly CSV |

<details>
<summary><strong>How does it know that two notices are about the same project?</strong></summary>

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

</details>

## Real problems I solved

| What happened | What it does now |
|---|---|
| The AI read "2,220 MW" (2.22 MW, with a Spanish decimal comma) as 2220 MW, with 97% confidence | The code checks power against the original text and keeps the AI's answer for auditing |
| The same project changes its power from one notice to the next | It is identified by its case number, not by its MW |
| Python's robots.txt parser ignores wildcards and treated forbidden pages as allowed | Custom parser following RFC 9309 |
| On days without a gazette, the BOPA site silently shows the latest one | The date is checked before saving |
| When the AI's daily quota ran out, the process kept trying every notice | It stops, and the next run picks up where it left off |

If one source fails, the others carry on. The AI's confidence is shown as "not calibrated" because it is the
one the model itself reports. Below 90%, the notice is flagged for human review.

## Tech stack

| Part | Tools |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic, APScheduler |
| Data | PostgreSQL 16 with PostGIS |
| Scraping | httpx, BeautifulSoup, pdfplumber |
| AI | Groq by default; Claude by changing an environment variable |
| Frontend | Vue 3, TypeScript, Vite, MapLibre GL; types generated from OpenAPI |
| Infrastructure | Docker Compose, Caddy, GitHub Actions |

More than 200 tests across backend and frontend. CI runs them on every change, checks style and types, and
verifies that the application starts in Docker.

## Try it on your computer

You only need [Docker](https://www.docker.com/products/docker-desktop/).

```sh
git clone https://github.com/fedex85/radar-de-red.git
cd radar-de-red
cp .env.example .env              # PowerShell: Copy-Item .env.example .env
docker compose --profile demo up -d --build
```

Open <http://localhost:8080>. The first time, it takes a few minutes to build the images and download the
data; reload the page to see it arrive.

**To classify notices** you need a free [Groq](https://console.groq.com/keys) key: set it in `.env` as
`GROQ_API_KEY`, along with the model in `GROQ_MODEL`, and repeat the last command. Without a key, the
capacity map still works, but no projects are detected.

<details>
<summary><strong>Development setup</strong></summary>

You need Docker, Node 22 or later and [uv](https://docs.astral.sh/uv/). In `.env`, use the same password in
`POSTGRES_PASSWORD` and inside `DATABASE_URL`.

```sh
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

The first run downloads two weeks of gazettes. Groq's free plan allows about 60 classifications a day; the
rest continues in the next run.

</details>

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

### Turning on the email summary

The preview works without any configuration and sends no email:

```sh
cd backend
uv run python -m app.digest --days 7
uv run python -m app.digest --days 7 --html summary.html   # to view it in the browser
```

To send it, fill in your mail server details in `.env`; the other options are in `.env.example`:

```sh
SMTP_HOST=smtp.example.com
SMTP_USER=
SMTP_PASSWORD=
DIGEST_FROM=radar@example.com
DIGEST_RECIPIENTS=ana@example.com,luis@example.com
DIGEST_PROVINCES=Asturias,León
```

- **By hand:** `uv run python -m app.digest --send`
- **Automatically:** with those details, the worker sends it every day at 9:30 Madrid time
  (`WORKER_DIGEST_CRON`).

It only includes what has not been sent yet, and nothing is sent on days without news.

<details>
<summary><strong>Testing without sending real emails</strong></summary>

`docker compose --profile correo up -d mailpit` opens a test inbox at <http://localhost:8025>. Use
`SMTP_HOST=localhost`, `SMTP_PORT=1025` and `SMTP_SECURITY=none`. If the worker runs in Docker, the server is
`mailpit` instead of `localhost`.

</details>

<details>
<summary><strong>Tests</strong></summary>

```sh
# backend/ (RUN_INTEGRATION=1 adds the tests against PostGIS)
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest

# frontend/
npm run lint && npm run test:unit && npm run build
```

> Integration tests **empty the tables** of the database set in `DATABASE_URL`: use one just for testing.

</details>

<details>
<summary><strong>Publishing it on a server</strong></summary>

With ports 80 and 443 open and a domain pointing to the server, add this to `.env` and run the same Docker
command. The HTTPS certificate is obtained and renewed automatically.

```sh
APP_ENV=production
SITE_ADDRESS=radar.example.com
WEB_HTTP_PORT=80
WEB_HTTPS_PORT=443
```

The database and the API only listen on the server itself, and only the worker receives the AI keys.

</details>

<details>
<summary><strong>Repository structure</strong></summary>

```
backend/    API, scrapers, classification, projects, worker and migrations
frontend/   Dashboard and Caddy configuration
docs/       Images for this document
PLAN.md     Phased plan, decisions and risks (in Spanish)
CLAUDE.md   Rules for AI agents working in the repository (in Spanish)
```

</details>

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
- [ ] Alerts through other channels, such as Teams, Slack or Telegram.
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

## License

[MIT](LICENSE) © 2026 Federico Serra. Data and maps keep the terms set by each source.
