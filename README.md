# Radar de Red

**Español** · [English](README.en.md)

[![CI](https://github.com/fedex85/radar-de-red/actions/workflows/ci.yml/badge.svg)](https://github.com/fedex85/radar-de-red/actions/workflows/ci.yml)

Radar de Red responde a dos preguntas sobre la red eléctrica española:

1. **¿Dónde queda capacidad** para conectar una planta nueva?
2. **¿Qué proyectos de energía se están tramitando**, y en qué fase están?

La información es pública, pero está repartida entre los ficheros de las distribuidoras y cientos
de anuncios diarios en boletines oficiales. La aplicación la descarga cada día, clasifica los
anuncios con IA, los agrupa por proyecto y lo muestra todo en un mapa.

![Panel de Radar de Red con indicadores, mapa de capacidad y boletines](docs/img/panel.jpg)

*Datos reales del 29 de diciembre de 2026.*

## Contenido

- [Qué se ve en el panel](#qué-se-ve-en-el-panel)
- [Cómo funciona](#cómo-funciona)
- [Decisiones que merece la pena explicar](#decisiones-que-merece-la-pena-explicar)
- [Tecnologías](#tecnologías)
- [Ponerlo en marcha](#ponerlo-en-marcha)
- [Desplegar la demo](#desplegar-la-demo)
- [Tests y calidad](#tests-y-calidad)
- [Limitaciones y mejoras](#limitaciones-y-mejoras)
- [Fuentes y atribuciones](#fuentes-y-atribuciones)

## Qué se ve en el panel

### El mapa

![Detalle del mapa con siete elementos numerados](docs/img/mapa-explicado.jpg)

1. **Anillo:** varias subestaciones cercanas. El número dice cuántas y el contorno, qué parte tiene
   capacidad alta, media o agotada. Al pulsarlo, el mapa se acerca.
2. **Punto verde relleno:** subestación con 10 MW o más disponibles en su mejor punto de conexión.
3. **Círculo rojo hueco:** subestación sin capacidad. Cambian el color y la forma, para que se
   distinga también con daltonismo.
4. **Rombo:** proyecto en tramitación, con su potencia.
5. **Detalle:** datos del proyecto y enlace al anuncio oficial.
6. **Aviso:** la capacidad publicada es orientativa; cada solicitud requiere un estudio del gestor.
7. **Enlace con la tabla:** el proyecto elegido en el mapa se destaca en la tabla, y al revés.

### Los proyectos

![Tabla de proyectos con tecnología, potencia, ubicación y último trámite](docs/img/proyectos.jpg)

Un proyecto aparece en varios anuncios durante su tramitación. La tabla los reúne en una sola fila,
con el último trámite y el historial. Se puede ordenar, filtrar por tecnología y buscar por nombre,
promotor, provincia o expediente.

### En el móvil

<img src="docs/img/movil.jpg" alt="Mapa de Radar de Red en un móvil" width="300">

## Cómo funciona

```mermaid
flowchart LR
    BOE["BOE<br/>API de datos abiertos"] --> S
    BOPA["BOPA<br/>HTML y PDF"] --> S
    IDE["i-DE<br/>CSV mensual"] --> S
    subgraph W["Worker programado"]
        S["Scrapers"] --> F["Filtro por<br/>palabras clave"]
        F --> C["Clasificación<br/>con IA"]
        C --> P["Agrupación<br/>por proyecto"]
    end
    S --> DB[("PostgreSQL<br/>+ PostGIS")]
    C --> DB
    P --> DB
    DB --> API["API<br/>FastAPI"]
    API --> UI["Panel<br/>Vue + MapLibre"]
```

1. **Descarga.** El worker consulta los boletines dos veces al día y la capacidad de red una vez. Si
   ha estado parado, recupera los días que falten.
2. **Filtro.** Solo pasan a la IA los anuncios con términos de energía en el título.
3. **Clasificación.** Un LLM asigna trámite y tecnología, y extrae promotor, potencia y municipio. La
   respuesta es JSON validado; si no es correcta, se le devuelve el error para que la corrija.
4. **Agrupación.** Se decide si el anuncio pertenece a un proyecto que ya existe.
5. **Consulta.** La API sirve GeoJSON e indicadores, y el panel los muestra.

### Fuentes actuales

| Fuente | Qué aporta | Cómo se lee |
|---|---|---|
| BOE | Anuncios y resoluciones de todo el Estado | API de datos abiertos; texto en HTML |
| BOPA (Asturias) | Autorizaciones autonómicas | Sumario HTML; texto en PDF |
| i-DE (Iberdrola) | Capacidad de 1.065 subestaciones y 2.989 puntos de conexión | CSV en el formato común de la CNMC |

### Cuándo dos anuncios son el mismo proyecto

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

## Decisiones que merece la pena explicar

- **La IA propone y el código comprueba.** El BOE publicó una planta de "2,220 MW" y el modelo leyó
  2.220 MW, con un 97 % de confianza. La potencia se contrasta ahora con el texto original, y la
  respuesta de la IA se conserva sin cambios para poder auditarla.
- **La confianza no está calibrada, y se dice.** El porcentaje es el que declara el modelo. Por debajo
  del 90 %, el anuncio queda marcado para revisión humana.
- **El robots.txt se respeta de verdad.** El lector estándar de Python no entiende los comodines que
  usa la web del BOPA y daba por permitidas páginas prohibidas. El proyecto tiene uno propio según la
  RFC 9309, además de pausas entre peticiones y reintentos.
- **Los días sin boletín no engañan.** La web del BOPA muestra entonces el último publicado, sin
  avisar. El scraper comprueba la fecha del encabezado antes de guardar nada.
- **Un fallo no detiene el resto.** Cada ejecución queda registrada. Si una web cambia de estructura,
  se guarda la respuesta recibida para poder diagnosticarlo.
- **No se inventan datos.** Si un municipio es ambiguo, el proyecto no se dibuja en el mapa.

## Tecnologías

| Parte | Herramientas |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic, APScheduler |
| Datos | PostgreSQL 16 con PostGIS |
| Scraping | httpx, BeautifulSoup, pdfplumber |
| IA | Groq por defecto; Claude con una variable de entorno |
| Frontend | Vue 3, TypeScript, Vite, MapLibre GL; tipos generados desde OpenAPI |
| Infraestructura | Docker Compose, Caddy, GitHub Actions |

```
backend/    API, scrapers, clasificación, proyectos, worker y migraciones
frontend/   Panel y configuración de Caddy
docs/       Imágenes de este documento
PLAN.md     Plan por fases, decisiones y riesgos
CLAUDE.md   Reglas para agentes de IA que trabajen en el repositorio
```

## Ponerlo en marcha

Necesitas Docker, Node 22 o posterior y [uv](https://docs.astral.sh/uv/). Para clasificar, además, una
clave gratuita de [Groq](https://console.groq.com/keys).

```sh
cp .env.example .env              # PowerShell: Copy-Item .env.example .env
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

En `.env` hay que poner la contraseña de la base de datos (también dentro de `DATABASE_URL`),
`GROQ_API_KEY` y `GROQ_MODEL`. Los modelos disponibles se ven con
`uv run python -m app.classification --list-models`.

> La primera pasada descarga dos semanas de boletines. Con el plan gratuito de Groq caben unas 60
> clasificaciones al día; si se agota el cupo, el worker se detiene y la siguiente pasada continúa
> donde se quedó.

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

## Desplegar la demo

El perfil `demo` de Docker Compose levanta la base de datos, la API, el worker y el panel servido con
Caddy:

```sh
docker compose --profile demo up -d --build         # http://localhost:8080
```

En un servidor con los puertos 80 y 443 abiertos y un dominio que apunte a su IP, añade esto a `.env` y
ejecuta el mismo comando. El certificado HTTPS se obtiene y se renueva solo.

```sh
APP_ENV=production
SITE_ADDRESS=radar.ejemplo.es
WEB_HTTP_PORT=80
WEB_HTTPS_PORT=443
```

La base de datos y la API solo escuchan en el propio servidor, y las claves de IA solo las recibe el
worker.

## Tests y calidad

Más de 200 tests entre backend y frontend. Los de scraping usan respuestas reales recortadas (y PDF de prueba), así que
no dependen de la red. La CI ejecuta todo en cada cambio y comprueba que la demo arranca en Docker.

```sh
# backend/ (RUN_INTEGRATION=1 añade los tests contra PostGIS; usa una base de datos solo para pruebas)
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest

# frontend/
npm run lint && npm run test:unit && npm run build
```

> Los tests de integración **vacían las tablas** de la base de datos que indique `DATABASE_URL`.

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
- [ ] Bot de Telegram con avisos y consultas.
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
