# Radar de Red — Plan

Versión mínima **real** para portfolio (oferta Full Stack Python: scraping de boletines
oficiales y gestores de red, PostgreSQL, mapas). Criterio: algo pequeño, desplegado y con
tests vale más que algo grande a medias.

## Decisiones

| Tema | Decisión | Motivo |
|---|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, psycopg 3 | Stack de la oferta; ORM + migraciones versionadas |
| Base de datos | PostgreSQL 16 + PostGIS 3.4, SRID 4326, índices GiST | Consultas por bounding box y GeoJSON |
| Frontend | Vue 3 + TypeScript + Vite + MapLibre GL | Vue ya usado en Mimir; MapLibre trae clustering y mapa base vectorial (no hace falta dibujar el contorno de España) |
| Tipos del frontend | Generados desde el OpenAPI de FastAPI | Un solo contrato |
| IA | Groq por defecto, Claude intercambiable con `LLM_PROVIDER` | Gratis en desarrollo; salida JSON validada con Pydantic |
| Umbral de revisión | Configurable (`REVIEW_THRESHOLD`), **0,9** por defecto | Mientras no esté calibrada, la confianza del modelo está inflada: mejor ser estrictos |
| Scheduler | APScheduler en un contenedor `worker` | Todo en el repo y menos piezas que n8n |
| Bot | python-telegram-bot (fase 2) | |
| Infra | Docker Compose; perfil `demo` con `worker` y Caddy | Un solo comando y HTTPS automático |
| Diseño | «Cianotipo»: azul de plano técnico sobre el mapa real | Elegido entre varias propuestas; un único movimiento (barrido de radar), que se apaga con `prefers-reduced-motion` |
| Ubicación de proyectos | Centro del municipio, con la lista del IGN | Sin geocodificador externo; si es ambiguo, no se dibuja |

## Fases

### MVP (pasos 1–6): lo que se enseña en una entrevista

1. ✅ **Esqueleto** — `backend/`, `frontend/`, `docker-compose` con PostGIS, `/health`, migración inicial, CI.
   *Hecho cuando:* `docker compose up` arranca, `/health` devuelve `ok` con versión de PostGIS y la CI pasa.
2. ✅ **Scraper del BOE** — API de datos abiertos para el sumario diario (JSON). El texto completo
   sale de `txt.php`, porque `xml.php` está prohibido en el robots.txt del BOE.
   Prefiltro barato antes de la IA por palabras clave en el título (fotovoltaica, eólica, MW,
   subestación, almacenamiento…). No por departamento: muchos proyectos los publica el "Área de
   Industria y Energía" de cada Delegación del Gobierno, y la mayoría de anuncios de Transición
   Ecológica son concesiones de agua.
   Interfaz común `fetch → parse → normalize → save`; idempotente con `UNIQUE` sobre el
   identificador BOE (`BOE-A-…`/`BOE-B-…`); hash del texto normalizado, no del HTML;
   fixtures reales. Tablas: `sources`, `scraper_runs`, `bulletins`.
3. ✅ **Capacidad de red** — i-DE (Iberdrola, R1-001): CSV mensual en el formato estándar de la
   CNMC (Resolución de 30/04/2025), 2.989 puntos de conexión en 31 provincias. La capacidad se
   publica **por punto de conexión** (varios por subestación, incluso a la misma tensión).
   Tablas: `substations` (código, provincia, municipio, nudo de afección en la red de
   transporte, ubicación en SRID 4326), `grid_nodes` (punto de conexión, tensión) y
   `capacity_snapshots` (disponible, ocupada, admitida y no resuelta MW, reserva por concurso,
   Scc, nudo 0*, posiciones, fecha y fuente). Pendiente: el fichero de demanda (otras columnas)
   y más distribuidoras. En el mapa: aviso de que el dato es orientativo.
4. ✅ **Clasificación con IA** — taxonomía cerrada (abajo), prompt versionado, JSON validado con
   Pydantic (`categoria`, `tecnologia`, `confianza`, `resumen`, `entidades`: promotor, MW,
   provincia). Se guarda la entrada, el modelo y la versión del prompt. Si falla: reintento y
   queda como `failed` (sin clasificar) y se reintenta en la siguiente ejecución. Tabla
   `classifications` con `model_confidence` (sin calibrar) y `calibrated_confidence` (pendiente).
   Groq en modo JSON simple: el modo de esquema estricto solo lo admiten algunos modelos.
5. ✅ **Proyectos y duplicados** — `projects` + `project_events`. Manda el número de expediente,
   que el BOE repite en los anuncios de un mismo proyecto. Sin él: nombre + provincia +
   tecnología, y además promotor o MW (±10 %). Los MW no bastan ni son obligatorios: cambian entre
   trámites (PFot-541 pasó de 77 a 97 MW). Se usa `difflib` en lugar de rapidfuzz: con cientos de
   proyectos no hace falta otra dependencia. Ante la duda no se unen.
6. ✅ **API y panel** — `/api/v1/nodes` (GeoJSON, filtro por bbox), `/api/v1/bulletins`,
   `/api/v1/projects`. Panel: KPIs, mapa con clustering y escala accesible (verde/ámbar/rojo/gris
   con leyenda y texto, no solo color), fecha y fuente en cada punto, feed con badge de confianza,
   tabla de proyectos ordenable. Estados de carga, error y vacío. Etiqueta visible
   "Datos de ejemplo" en lo que sea de ejemplo (`is_sample`).

### Fase 2
- ✅ BOPA: sumario HTML y texto en PDF desde `www.asturias.es` (en `miprincipado.asturias.es` el
  robots.txt prohíbe los PDF y la ficha de cada disposición). Los días sin boletín la web muestra el
  último, así que se comprueba la fecha. Pendiente: BOJA.
- Bot de Telegram: `/start`, `/suscribir`, `/ultimos`, `/capacidad`, `/ayuda`; sin duplicados,
  agrupado por lote, silencio nocturno y resumen diario.
- Cola de revisión humana de clasificaciones dudosas.
- Detalle de subestación con histórico de capacidad.

### Fase 3
- Preguntas en lenguaje natural en Telegram, solo con consultas acotadas a la BD (nunca SQL libre).
- Reparación de scrapers con IA: los parsers tienen los selectores en configuración y la IA solo
  propone selectores nuevos; se validan con el HTML nuevo (esquema Pydantic + invariantes) y un
  humano aprueba o rechaza con el diff visible.
- Calibración de la confianza (isotónica/Platt) cuando haya ≥ 200 revisiones humanas.

### Transversal
README con capturas, despliegue de una demo y CI en verde en cada paso.

- ✅ Worker programado y paquete de despliegue (Docker Compose + Caddy).
- ✅ README en español e inglés, con capturas y diagramas.
- Decisión: de momento no hay demo pública. El repositorio hace de presentación (GIF, capturas y arranque
  con un solo comando de Docker). El despliegue queda preparado para más adelante.

## Taxonomía (borrador)

**categoria:** `informacion_publica`, `autorizacion_administrativa_previa`,
`autorizacion_construccion`, `declaracion_utilidad_publica`, `evaluacion_ambiental`,
`concurso_capacidad`, `otro_energia`, `no_relevante`.

**tecnologia:** `fotovoltaica`, `eolica`, `almacenamiento`, `hibrida`, `hidrogeno`,
`linea_subestacion`, `otra`.

## Riesgos

- **Formatos de las distribuidoras:** PDF, Excel o visores web distintos y cambiantes → empezar
  con una sola y con fixtures.
- **Coste de la IA:** cientos de entradas al día en el BOE → prefiltro obligatorio.
- **Datos personales:** los boletines incluyen nombres de particulares → guardar solo lo
  necesario y no indexar personas físicas (RGPD).
- **Términos de uso y robots.txt** de cada fuente.
- **Carpeta en OneDrive:** `node_modules` y entornos virtuales saturan la sincronización →
  mover el proyecto fuera de OneDrive y usar GitHub como copia.
