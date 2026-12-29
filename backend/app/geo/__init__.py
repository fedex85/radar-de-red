"""Ubicación aproximada de publicaciones: centro del municipio que citan.

`municipios.csv` se deriva de los límites municipales del IGN (CC BY 4.0) publicados en el
paquete es-atlas. Son centroides: sirven para señalar una zona, no una parcela.
"""

import csv
import re
import unicodedata
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA_FILE = Path(__file__).with_name("municipios.csv")
_ARTICLE_LAST = re.compile(r"^(.*), (el|la|los|las|les|els|l'|a|o|as|os|es|sa)$")


@dataclass(frozen=True)
class Place:
    municipality: str
    province: str
    lon: float
    lat: float


def _fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.casefold())
    plain = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return " ".join(plain.split())


def _variants(name: str) -> set[str]:
    """Formas de un topónimo: bilingües ("Alacant/Alicante") y con el artículo al final."""
    result: set[str] = set()
    for part in [name, *name.split("/")]:
        folded = _fold(part)
        match = _ARTICLE_LAST.match(folded)
        if match:
            article, rest = match.group(2), match.group(1)
            folded = f"{article}{rest}" if article == "l'" else f"{article} {rest}"
        if folded:
            result.add(folded)
    return result


@lru_cache
def _index() -> Mapping[str, tuple[Place, ...]]:
    index: defaultdict[str, list[Place]] = defaultdict(list)
    with DATA_FILE.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file, delimiter=";"):
            place = Place(row["municipio"], row["provincia"], float(row["lon"]), float(row["lat"]))
            for variant in _variants(place.municipality):
                index[variant].append(place)
    return {name: tuple(places) for name, places in index.items()}


def locate(municipalities: list[str], province: str | None) -> Place | None:
    """Primer municipio reconocido. Si el nombre es ambiguo y no hay provincia, None."""
    provinces = _variants(province) if province else set()
    for name in municipalities:
        found = {place for variant in _variants(name) for place in _index().get(variant, ())}
        if provinces:
            found = {place for place in found if _variants(place.province) & provinces}
        if len(found) == 1:
            return found.pop()
    return None


def locate_entities(entities: Mapping[str, object] | None) -> Place | None:
    """Igual que `locate`, a partir de las entidades que extrajo la IA (JSON sin garantías)."""
    if not entities:
        return None
    raw = entities.get("municipios")
    names = [name for name in raw if isinstance(name, str)] if isinstance(raw, list) else []
    province = entities.get("provincia")
    return locate(names, province if isinstance(province, str) else None)
