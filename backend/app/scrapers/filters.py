"""Prefiltro barato de publicaciones relacionadas con energía, antes de usar la IA.

Va por palabras clave en el título y no por departamento: muchos proyectos los publica el
"Área de Industria y Energía" de cada Delegación del Gobierno (Política Territorial) o una
consejería autonómica, y la mayoría de anuncios de Transición Ecológica son de aguas.
"""

import re
import unicodedata

# Se comparan sin tildes y en minúsculas.
_KEYWORDS = (
    "industria y energia",
    "direccion general de energia",
    "politica energetica",
    "secretaria de estado de energia",
    "sector electrico",
    "sistema electrico",
    "energia electrica",
    "fotovoltaic",
    "eolic",
    "aerogenerador",
    "almacenamiento por baterias",
    "almacenamiento de energia",
    "baterias",
    "hibridacion",
    "subestacion",
    "linea aerea",
    "linea subterranea",
    "linea electrica",
    "alta tension",
    "media tension",
    "centro de transformacion",
    "red de transporte",
    "red de distribucion",
    "hidroelectric",
    "termosolar",
    "biogas",
    "biometano",
    "hidrogeno",
    "electrolizador",
    "cogeneracion",
)
_UNITS = re.compile(r"\b\d+(?:[.,]\d+)?\s?(?:mw|mwp|mwn|kv)\b")


def _fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.lower())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def energy_matches(title: str) -> list[str]:
    """Devuelve los términos de energía encontrados en el título (vacío si no es relevante)."""
    folded = _fold(title)
    found = [keyword for keyword in _KEYWORDS if keyword in folded]
    found.extend(match.group(0) for match in _UNITS.finditer(folded))
    return found


def is_energy_related(title: str) -> bool:
    return bool(energy_matches(title))
