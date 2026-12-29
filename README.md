# Radar de Red

**Español** · [English](README.en.md)

[![CI](https://github.com/fedex85/radar-de-red/actions/workflows/ci.yml/badge.svg)](https://github.com/fedex85/radar-de-red/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostGIS](https://img.shields.io/badge/PostgreSQL-PostGIS-4169E1?logo=postgresql&logoColor=white)
![Vue 3](https://img.shields.io/badge/Vue-3-4FC08D?logo=vuedotjs&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)

**Un mapa que muestra dónde queda sitio en la red eléctrica española y qué proyectos de energía se
están tramitando.**

![Recorrido por Radar de Red: panel, mapa, detalle de un proyecto, tabla y móvil](docs/img/recorrido.es.gif)

*Datos reales del 29 de diciembre de 2026.*

## Qué problema resuelve

Para construir una planta solar, un parque eólico o unas baterías hay que saber dos cosas: si queda
capacidad para conectarse cerca y qué otros proyectos hay en marcha. Todo eso es público, pero está
repartido:

- La **capacidad** la publica cada distribuidora en ficheros con miles de filas.
- Los **proyectos** aparecen en boletines oficiales, entre cientos de anuncios sin relación.

Radar de Red descarga esa información cada día, usa IA para entender los anuncios y lo reúne todo en
una pantalla.

## Qué puedes hacer con él

### Ver dónde hay capacidad

![Detalle del mapa con siete elementos numerados](docs/img/mapa-explicado.jpg)

| | Qué es | Qué significa |
|:-:|---|---|
| **1** | Anillo con un número | Varias subestaciones juntas. El contorno muestra qué parte tiene capacidad |
| **2** | Punto verde | Subestación con 10 MW o más disponibles |
| **3** | Círculo rojo hueco | Subestación sin capacidad |
| **4** | Rombo blanco | Proyecto en tramitación, con su potencia |
| **5** | Ventana de detalle | Datos del proyecto y enlace al anuncio oficial |
| **6** | Aviso | El dato es orientativo: cada solicitud requiere un estudio |
| **7** | Fila destacada | El proyecto elegido en el mapa, también en la tabla |

### Seguir los proyectos

![Tabla de proyectos con tecnología, potencia, ubicación y último trámite](docs/img/proyectos.jpg)

Cada fila reúne todos los anuncios de un proyecto. Se puede buscar, ordenar, filtrar por tecnología y
abrir el historial de trámites.

### Recibir un resumen por correo (opcional)

<img src="docs/img/correo.jpg" alt="Correo de Radar de Red con cinco proyectos nuevos y sus enlaces al BOE" width="460">

Quien no quiera entrar cada día en el panel puede recibir un correo con los proyectos nuevos, los trámites
que avanzan y las subestaciones que ganan o pierden toda su capacidad. Se puede filtrar por provincia y
tecnología. Viene apagado: [así se activa](#activar-el-resumen-por-correo).

## Cómo funciona

```mermaid
flowchart TB
    BOE["BOE<br/>API de datos abiertos"] --> S
    BOPA["BOPA<br/>HTML y PDF"] --> S
    IDE["i-DE<br/>CSV mensual"] --> DB
    S["Scrapers"] --> F["Filtro por<br/>palabras clave"]
    F --> C["Clasificación<br/>con IA"]
    C --> P["Agrupación<br/>por proyecto"]
    P --> DB[("PostgreSQL<br/>+ PostGIS")]
    DB --> API["API<br/>FastAPI"]
    API --> UI["Panel<br/>Vue + MapLibre"]
```

1. **Descarga** los boletines y la capacidad de red a diario, y recupera los días que falten.
2. **Filtra** los anuncios que hablan de energía.
3. **Clasifica con IA** cada anuncio: qué trámite es, qué tecnología, quién lo promueve, cuántos MW y
   en qué municipio.
4. **Agrupa** los anuncios que son del mismo proyecto.
5. **Muestra** el resultado en el mapa y en la tabla.

| Fuente | Qué aporta | Cómo se lee |
|---|---|---|
| [BOE](https://www.boe.es) | Anuncios de todo el Estado | API de datos abiertos y HTML |
| [BOPA](https://miprincipado.asturias.es/bopa) | Autorizaciones de Asturias | HTML y PDF |
| [i-DE](https://www.i-de.es) (Iberdrola) | Capacidad de 1.065 subestaciones | CSV mensual |

<details>
<summary><strong>¿Cómo sabe que dos anuncios son del mismo proyecto?</strong></summary>

```mermaid
flowchart TD
    A["Anuncio nuevo"] --> B{"¿Mismo número<br/>de expediente?"}
    B -- Sí --> J["Se une al proyecto"]
    B -- No --> C{"¿Otro número del<br/>mismo registro?"}
    C -- Sí --> N["Proyecto nuevo"]
    C -- No --> D{"¿Coinciden nombre,<br/>provincia y tecnología?"}
    D -- No --> N
    D -- Sí --> E{"¿Y además promotor<br/>o potencia ±10 %?"}
    E -- Sí --> J
    E -- No --> N
```

Ante la duda no se unen: un duplicado se ve y se corrige, pero una fusión equivocada mezcla datos sin
que nadie lo note. El panel muestra por qué se unió cada anuncio.

</details>

## Problemas reales que resolví

| Lo que pasaba | Lo que hace ahora |
|---|---|
| La IA leyó "2,220 MW" como 2.220 MW, con un 97 % de confianza | El código contrasta la potencia con el texto original y conserva la respuesta de la IA para auditarla |
| El mismo proyecto cambia de potencia entre un anuncio y otro | Se identifica por su número de expediente, no por los MW |
| El lector de robots.txt de Python ignora los comodines y daba por permitidas páginas prohibidas | Lector propio según la RFC 9309 |
| Los días sin boletín, la web del BOPA muestra el último sin avisar | Se comprueba la fecha antes de guardar |
| Al agotar el cupo diario de la IA, el proceso insistía con cada anuncio | Se detiene y la siguiente pasada continúa donde se quedó |

Además, si una fuente falla no afecta a las demás, y la confianza de la IA se muestra como "sin calibrar"
porque es la que declara el propio modelo. Por debajo del 90 %, el anuncio se marca para revisión humana.

## Tecnologías

| Parte | Herramientas |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic, APScheduler |
| Datos | PostgreSQL 16 con PostGIS |
| Scraping | httpx, BeautifulSoup, pdfplumber |
| IA | Groq por defecto; Claude con una variable de entorno |
| Frontend | Vue 3, TypeScript, Vite, MapLibre GL; tipos generados desde OpenAPI |
| Infraestructura | Docker Compose, Caddy, GitHub Actions |

Más de 200 tests entre backend y frontend. La CI los ejecuta en cada cambio, revisa el estilo y los tipos,
y comprueba que la aplicación arranca en Docker.

## Probarlo en tu ordenador

Solo necesitas [Docker](https://www.docker.com/products/docker-desktop/).

```sh
git clone https://github.com/fedex85/radar-de-red.git
cd radar-de-red
cp .env.example .env              # PowerShell: Copy-Item .env.example .env
docker compose --profile demo up -d --build
```

Abre <http://localhost:8080>. La primera vez tarda unos minutos en construir las imágenes y descargar los
datos; recarga la página para verlos llegar.

**Para clasificar los anuncios** hace falta una clave gratuita de [Groq](https://console.groq.com/keys):
ponla en `.env` como `GROQ_API_KEY`, junto con el modelo en `GROQ_MODEL`, y repite el último comando. Sin
clave, el mapa de capacidad funciona igual, pero no se detectan proyectos.

<details>
<summary><strong>Instalación para desarrollar</strong></summary>

Necesitas Docker, Node 22 o posterior y [uv](https://docs.astral.sh/uv/). En `.env`, usa la misma
contraseña en `POSTGRES_PASSWORD` y dentro de `DATABASE_URL`.

```sh
docker compose up -d db

cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.worker --once          # descarga, clasifica y agrupa
uv run uvicorn app.main:app --reload        # API en http://localhost:8000/docs
```

En otra terminal:

```sh
cd frontend
npm install
npm run dev                                 # panel en http://localhost:5173
```

La primera pasada descarga dos semanas de boletines. Con el plan gratuito de Groq caben unas 60
clasificaciones al día; el resto continúa en la siguiente pasada.

</details>

<details>
<summary><strong>Lanzar cada paso por separado</strong></summary>

```sh
uv run python -m app.scrapers boe                                    # hoy
uv run python -m app.scrapers bopa --date 2026-12-17                 # un día
uv run python -m app.scrapers boe --from 2026-12-01 --to 2026-12-22  # un periodo
uv run python -m app.scrapers ide                                    # última capacidad publicada
uv run python -m app.scrapers ide --date 2026-09-30                  # la vigente en esa fecha

uv run python -m app.classification --limit 100     # clasifica lo pendiente
uv run python -m app.projects                       # agrupa lo nuevo
uv run python -m app.projects --rebuild             # reagrupa desde cero

uv run python -m app.worker                         # se queda en marcha y sigue el horario
```

Repetir cualquiera de estos comandos no crea duplicados.

</details>

### Activar el resumen por correo

La vista previa funciona sin configurar nada y no envía ningún correo:

```sh
cd backend
uv run python -m app.digest --days 7
uv run python -m app.digest --days 7 --html resumen.html   # para verlo en el navegador
```

Para enviarlo, rellena los datos de tu servidor de correo en `.env`; el resto de opciones está en
`.env.example`:

```sh
SMTP_HOST=smtp.example.com
SMTP_USER=
SMTP_PASSWORD=
DIGEST_FROM=radar@example.com
DIGEST_RECIPIENTS=ana@example.com,luis@example.com
DIGEST_PROVINCES=Asturias,León
```

- **A mano:** `uv run python -m app.digest --send`
- **Automático:** con esos datos, el worker lo envía cada día a las 9:30 (`WORKER_DIGEST_CRON`).

Solo incluye lo que no se ha enviado ya, y los días sin novedades no manda nada.

<details>
<summary><strong>Probar el envío sin mandar correos reales</strong></summary>

`docker compose --profile correo up -d mailpit` abre un buzón de pruebas en <http://localhost:8025>. Usa
`SMTP_HOST=localhost`, `SMTP_PORT=1025` y `SMTP_SECURITY=none`. Si el worker está en Docker, el servidor es
`mailpit` en lugar de `localhost`.

</details>

<details>
<summary><strong>Tests</strong></summary>

```sh
# backend/ (RUN_INTEGRATION=1 añade los tests contra PostGIS)
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest

# frontend/
npm run lint && npm run test:unit && npm run build
```

> Los tests de integración **vacían las tablas** de la base de datos que indique `DATABASE_URL`: usa una
> solo para pruebas.

</details>

<details>
<summary><strong>Publicarlo en un servidor</strong></summary>

Con los puertos 80 y 443 abiertos y un dominio que apunte al servidor, añade esto a `.env` y lanza el mismo
comando de Docker. El certificado HTTPS se obtiene y se renueva solo.

```sh
APP_ENV=production
SITE_ADDRESS=radar.ejemplo.es
WEB_HTTP_PORT=80
WEB_HTTPS_PORT=443
```

La base de datos y la API solo escuchan en el propio servidor, y las claves de IA solo las recibe el
worker.

</details>

<details>
<summary><strong>Estructura del repositorio</strong></summary>

```
backend/    API, scrapers, clasificación, proyectos, worker y migraciones
frontend/   Panel y configuración de Caddy
docs/       Imágenes de este documento
PLAN.md     Plan por fases, decisiones y riesgos
CLAUDE.md   Reglas para agentes de IA que trabajen en el repositorio
```

</details>

## Limitaciones y mejoras

**Limitaciones actuales**

- Solo hay datos de capacidad de i-DE: las zonas de otras distribuidoras salen vacías.
- Se muestra la capacidad para generación, no para demanda.
- Los proyectos se sitúan en el centro del municipio, no en su parcela.
- La confianza de la IA no está calibrada.

**Próximas funciones**

- [ ] Más distribuidoras y más boletines autonómicos (BOJA, DOGC…).
- [ ] Cola de revisión humana con inicio de sesión.
- [ ] Calibrar la confianza cuando haya unas 200 revisiones.
- [ ] Detalle de subestación con el histórico de capacidad; la API ya lo ofrece.
- [ ] Avisos por otros canales, como Teams, Slack o Telegram.
- [ ] Reparación de scrapers propuesta por IA y aprobada por una persona.

**Optimizaciones pendientes**

- [ ] Paginar los proyectos en el servidor: el panel carga hasta 500 de una vez.
- [ ] Guardar en caché las respuestas de la API, que solo cambian un par de veces al día.
- [ ] Enviar a la IA solo los párrafos útiles, para gastar menos tokens por anuncio.
- [ ] Reducir el peso del mapa (unos 270 kB comprimidos), que ya se carga aparte.

## Fuentes y atribuciones

- Boletines: Agencia Estatal Boletín Oficial del Estado y Boletín Oficial del Principado de Asturias.
- Capacidad de red: i-DE Redes Eléctricas Inteligentes.
- Límites administrativos y municipios: © Instituto Geográfico Nacional, CC-BY 4.0, a través de
  [es-atlas](https://github.com/martgnz/es-atlas).
- Mapa base: OpenFreeMap © OpenMapTiles, datos de OpenStreetMap.

Proyecto personal sin relación con estos organismos. La información oficial es la que publica cada
fuente.

## Licencia

[MIT](LICENSE) © 2026 Federico Serra. Los datos y mapas conservan las condiciones de cada fuente.
