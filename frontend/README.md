# Frontend de Radar de Red

Vue 3 + TypeScript + Vite + MapLibre GL. Ver el README de la raíz para arrancarlo.

```sh
npm install
npm run dev        # http://localhost:5173 (reenvía /api y /health al backend en :8000)
npm run lint
npm run test:unit
npm run build
```

## Tipos de la API

Los tipos de `src/api/schema.d.ts` se generan desde el OpenAPI del backend. Si cambia la API:

```sh
cd ../backend && uv run python -m app.openapi > ../frontend/openapi.json
cd ../frontend && npm run gen:api
```

## Mapa base

Por defecto, el estilo Positron de [OpenFreeMap](https://openfreemap.org) (sin clave de API).
Se puede cambiar con `VITE_MAP_STYLE_URL` en `frontend/.env.local`.
