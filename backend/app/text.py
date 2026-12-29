"""Normalización de texto para comparar nombres y títulos."""

import unicodedata


def without_accents(value: str) -> str:
    """Minúsculas y sin tildes. Conserva la puntuación y los espacios."""
    decomposed = unicodedata.normalize("NFD", value.casefold())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def fold(value: str) -> str:
    """Solo las palabras: minúsculas, sin tildes ni puntuación y separadas por un espacio."""
    plain = (ch if ch.isalnum() else " " for ch in without_accents(value))
    return " ".join("".join(plain).split())
