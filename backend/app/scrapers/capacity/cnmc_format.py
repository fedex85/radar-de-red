"""Parser del formato estándar de capacidad de acceso de generación.

Formato fijado por la Resolución de la CNMC de 30 de abril de 2025 (BOE-A-2025-9913): las
17 columnas oficiales en este orden y, opcionalmente, columnas extra a la derecha. Es común a
todas las distribuidoras, así que añadir otra solo requiere saber dónde publica su fichero.
"""

import csv
import io
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.scrapers.base import StructureChangedError, normalize_whitespace

GENERATION_COLUMNS = (
    "Gestor de red",
    "Provincia",
    "Municipio",
    "Coordenada UTM X",
    "Coordenada UTM Y",
    "Subestación",
    "Nivel de Tensión (kV)",
    "Capacidad disponible (MW)",
    "Capacidad comprometida por cuestiones regulatorias",
    "Capacidad ocupada (MW)",
    "Capacidad admitida y no resuelta (MW)",
    "Posiciones ocupadas",
    "Posiciones libres",
    "Nudo Afección RdT",
    "Nudo limitado por Scc",
    "Nudo 0*",
    "Comentarios",
)
# Columnas extra que publican algunas distribuidoras (i-DE) a la derecha de las oficiales.
EXTRA_NODE_NAME = "Denominación del Punto de Conexión"
EXTRA_NODE_ID = "Identificador del Punto de Conexión"

# Huso UTM (ETRS89) según la resolución: 30 en la península, Ceuta y Melilla; 28 en Canarias
# y 31 en Baleares. Se identifica por provincia (nombres del INE).
SRID_PENINSULA = 25830
SRID_CANARIAS = 25828
SRID_BALEARES = 25831
_CANARIAS = {"palmas, las", "las palmas", "santa cruz de tenerife"}
_BALEARES = {"balears, illes", "illes balears", "baleares", "islas baleares"}

MAX_INVALID_ROW_RATIO = 0.01


@dataclass(frozen=True)
class CapacityRow:
    operator_code: str
    province: str
    municipality: str
    utm_x: Decimal
    utm_y: Decimal
    srid: int
    substation_code: str
    voltage_kv: Decimal
    available_mw: Decimal
    regulatory_reserved: bool
    occupied_mw: Decimal | None
    pending_mw: Decimal | None
    positions_occupied: int | None
    positions_free: int | None
    transport_node: str | None
    scc_limited: bool
    zero_star: bool
    comments: str | None
    node_name: str | None
    node_id: str | None


def _fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", normalize_whitespace(value).casefold())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def srid_for_province(province: str) -> int:
    folded = _fold(province)
    if folded in _CANARIAS:
        return SRID_CANARIAS
    if folded in _BALEARES:
        return SRID_BALEARES
    return SRID_PENINSULA


def _decimal(value: str, field: str, *, required: bool = True) -> Decimal | None:
    cleaned = value.strip().replace(".", "").replace(",", ".") if "," in value else value.strip()
    if not cleaned:
        if required:
            raise ValueError(f"{field} vacío")
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"{field} no es un número: {value!r}") from exc


def _required_decimal(value: str, field: str) -> Decimal:
    result = _decimal(value, field)
    if result is None:  # no ocurre con required=True; lo comprobamos para mypy
        raise ValueError(f"{field} vacío")
    return result


def _int(value: str, field: str) -> int | None:
    number = _decimal(value, field, required=False)
    if number is None:
        return None
    if number != number.to_integral_value():
        raise ValueError(f"{field} no es un entero: {value!r}")
    return int(number)


def _flag(value: str, field: str) -> bool:
    stripped = value.strip()
    if stripped in {"0", ""}:
        return False
    if stripped == "1":
        return True
    raise ValueError(f"{field} debe ser 0 o 1: {value!r}")


def _text(value: str) -> str | None:
    cleaned = normalize_whitespace(value)
    return cleaned or None


def decode(raw: bytes) -> str:
    """UTF-8 (con o sin BOM) y, si no, Windows-1252, que también usan algunas distribuidoras."""
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def parse_generation_csv(text: str) -> list[CapacityRow]:
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample.splitlines()[0] if sample else "", delimiters=";,\t")
        delimiter = dialect.delimiter
    except csv.Error as exc:
        raise StructureChangedError("No se reconoce el separador del CSV de capacidad") from exc

    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=delimiter)
    try:
        header = next(reader)
    except StopIteration as exc:
        raise StructureChangedError("CSV de capacidad vacío") from exc

    expected = [_fold(column) for column in GENERATION_COLUMNS]
    found = [_fold(column) for column in header[: len(GENERATION_COLUMNS)]]
    if found != expected:
        mismatches = [
            f"{i + 1}: esperado {GENERATION_COLUMNS[i]!r}, encontrado {header[i]!r}"
            for i in range(min(len(found), len(expected)))
            if found[i] != expected[i]
        ] or [f"faltan columnas ({len(header)} de {len(GENERATION_COLUMNS)})"]
        raise StructureChangedError(
            "Cabecera distinta al formato CNMC: " + "; ".join(mismatches[:3])
        )

    extras = {_fold(column): index for index, column in enumerate(header)}
    name_index = extras.get(_fold(EXTRA_NODE_NAME))
    id_index = extras.get(_fold(EXTRA_NODE_ID))

    rows: list[CapacityRow] = []
    errors: list[str] = []
    total = 0
    for line_number, values in enumerate(reader, start=2):
        if not any(value.strip() for value in values):
            continue
        total += 1
        try:
            rows.append(_parse_row(values, len(header), name_index, id_index))
        except (ValueError, IndexError) as exc:
            errors.append(f"línea {line_number}: {exc}")

    if total and len(errors) / total > MAX_INVALID_ROW_RATIO:
        raise StructureChangedError(
            f"{len(errors)} de {total} filas no válidas. Primeras: " + "; ".join(errors[:3])
        )
    return rows


def _parse_row(
    values: list[str], width: int, name_index: int | None, id_index: int | None
) -> CapacityRow:
    if len(values) < len(GENERATION_COLUMNS):
        raise ValueError(f"tiene {len(values)} columnas y se esperaban al menos {width}")
    (
        operator_code,
        province,
        municipality,
        utm_x,
        utm_y,
        substation,
        voltage,
        available,
        reserved,
        occupied,
        pending,
        positions_occupied,
        positions_free,
        transport_node,
        scc,
        zero_star,
        comments,
    ) = values[: len(GENERATION_COLUMNS)]

    available_mw = _required_decimal(available, "Capacidad disponible")
    if available_mw < 0:
        raise ValueError(f"capacidad disponible negativa: {available!r}")
    substation_code = normalize_whitespace(substation)
    if not substation_code:
        raise ValueError("subestación vacía")

    return CapacityRow(
        operator_code=normalize_whitespace(operator_code).upper(),
        province=normalize_whitespace(province),
        municipality=normalize_whitespace(municipality),
        utm_x=_required_decimal(utm_x, "Coordenada UTM X"),
        utm_y=_required_decimal(utm_y, "Coordenada UTM Y"),
        srid=srid_for_province(province),
        substation_code=substation_code,
        voltage_kv=_required_decimal(voltage, "Nivel de tensión"),
        available_mw=available_mw,
        regulatory_reserved=_flag(reserved, "Capacidad comprometida"),
        occupied_mw=_decimal(occupied, "Capacidad ocupada", required=False),
        pending_mw=_decimal(pending, "Capacidad admitida y no resuelta", required=False),
        positions_occupied=_int(positions_occupied, "Posiciones ocupadas"),
        positions_free=_int(positions_free, "Posiciones libres"),
        transport_node=_text(transport_node),
        scc_limited=_flag(scc, "Nudo limitado por Scc"),
        zero_star=_flag(zero_star, "Nudo 0*"),
        comments=_text(comments),
        node_name=_text(values[name_index]) if name_index is not None else None,
        node_id=_text(values[id_index]) if id_index is not None else None,
    )
