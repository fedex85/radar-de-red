# Fixtures de i-DE (capacidad de acceso de generación)

Datos **reales** recortados. El CSV conserva la cabecera completa, la codificación (UTF-8 con
BOM), el separador `;`, la coma decimal y los saltos de línea CRLF del original, con una
selección de 12 de sus 2.989 filas que cubre los casos raros: varios puntos de conexión en la
misma subestación y tensión, tensión decimal (13,2 kV), posiciones vacías, nudo 0*, nudo
limitado por Scc y capacidad reservada por concurso.

| Archivo | Origen | Fecha |
|---|---|---|
| `2026_12_03_R1-001_Generacion_recortado.csv` | `https://www.i-de.es/documents/d/guest/2026_12_03_r1-001_generacion-1-` | 03/12/2026 |
| `mapa_capacidad_recortado.html` | `https://www.i-de.es/conexion-red-electrica/produccion-energia/mapa-capacidad-acceso` | 28/12/2026 |

Formato: Resolución de la CNMC de 30 de abril de 2025 (BOE-A-2025-9913). No contiene datos
personales.
