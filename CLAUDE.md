# Instrucciones para agentes de IA

Lee `PLAN.md` antes de empezar. Resumen de las reglas:

- **Forma de trabajar:** antes de programar, resume el plan, los archivos que tocarás y los
  riesgos. Fases verticales (scraper → BD → API → UI), commits pequeños.
- **Definición de hecho:** tests en verde, `ruff check`, `ruff format --check` y `mypy` en el
  backend; `npm run lint`, `npm run test:unit` y `npm run build` en el frontend; README al día.
- **Dependencias:** ninguna nueva sin justificarla.
- **Secretos:** solo en variables de entorno (`.env`, nunca en el repo).
- **Datos:** nunca inventes valores de capacidad ni de boletines; si no hay fuente, no hay dato.
  Todo dato de ejemplo lleva `is_sample = true` y una etiqueta visible.
- **Scraping:** API oficial o feed antes que HTML; idempotente, con reintentos, backoff, rate
  limiting y respeto de robots.txt. El fallo de una fuente no afecta al resto y queda registrado
  como `failed` con el HTML guardado.
- **IA:** salida JSON validada con Pydantic, prompt versionado y auditable. La IA propone, un
  humano aprueba; nunca aplica cambios sola.
- **Seguridad:** sin SQL libre, prevención de inyección SQL, XSS y SSRF; autenticación en las
  acciones de administración; validación del `chat_id` en el bot.
- **Formato de respuesta:** resumen → cambios por archivo → cómo probarlo → riesgos y decisiones
  pendientes.
