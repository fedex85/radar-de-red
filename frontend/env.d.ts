/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Estilo del mapa base (MapLibre). Por defecto, Positron de OpenFreeMap. */
  readonly VITE_MAP_STYLE_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
