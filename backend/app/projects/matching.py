"""Reglas para decidir si dos publicaciones hablan del mismo proyecto. Sin base de datos.

El número de expediente manda: el BOE lo repite en los anuncios de un mismo proyecto. Sin él se
compara el nombre, y hacen falta más coincidencias. Ante la duda, dos proyectos separados: un
duplicado se ve y se corrige, una fusión equivocada mezcla datos sin que se note.
"""

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from difflib import SequenceMatcher
from enum import StrEnum

NAME_THRESHOLD = 0.9
MW_TOLERANCE = 0.1

# Expedientes del Ministerio (PFot-588, PEol-407 AC): únicos en toda España. "AC" (acumulado) no
# cambia el proyecto; "ALM" y "EOL" sí: son módulos añadidos a una planta. El BOE los escribe de
# varias formas: PFOT-031-ALM, PFOT-ALM-174 AC, PFot-ALM-084-EOL.
_STATE_CASE = re.compile(
    r"\bP(FOT|EOL)[\s-]{0,2}((?:(?:ALM|EOL)[\s-]{1,2})?)0*(\d{1,5})((?:[\s-]{0,2}(?:ALM|EOL)\b)*)"
)
# Asturias: "AUTO/2024/11341 (AT-14012)". Sale igual en el BOE y en el BOPA. El AT identifica la
# instalación; el AUTO, cada trámite.
_ASTURIAS_CASE = re.compile(r"\bAUTO/(\d{4})/(\d+)(?:\s*\(\s*(AT-\d+)\s*\))?")
# Los demás, solo si el texto los presenta como expediente.
_LABELLED_CASE = re.compile(
    r"\bEXP(?:EDIENTE|DTE|TE)?\.?\s*(?:N[UÚ]M\.?|N\.?\s?[ºO°]\.?)?\s*:?\s*"
    r"([A-Z0-9][A-Z0-9./-]{2,40}[A-Z0-9])"
)
_QUOTED = re.compile(r'"([^"]{3,150})"|«([^»]{3,150})»|“([^”]{3,150})”')
_ORDINAL = re.compile(r"\d+|[ivx]+|[a-z]")

# Palabras que describen el tipo de instalación, no cuál es.
_GENERIC_WORDS = """
a al con de del e el en la las los para por su sus un una y
proyecto denominado denominada instalacion instalaciones parque parques planta plantas
modulo sistema hibridacion infraestructura evacuacion
fotovoltaico fotovoltaica fotovoltaicos fotovoltaicas eolico eolica eolicos eolicas
almacenamiento baterias bateria energia electrica bess bat psf pfv fv pe hib
"""
_GENERIC = frozenset(_GENERIC_WORDS.split())
_LEGAL_FORMS = re.compile(
    r"\b(?:s\s?l\s?u|s\s?a\s?u|s\s?l|s\s?a|sociedad (?:limitada|anonima)|unipersonal)\b"
)


class MatchMethod(StrEnum):
    NEW = "new"  # primera publicación del proyecto
    CASE_NUMBER = "case_number"
    NAME = "name"


@dataclass(frozen=True)
class CaseNumber:
    label: str  # como aparece en el anuncio
    key: str  # normalizado y con el órgano que lo asigna, si no es único en España
    # Dos números distintos de la misma serie son proyectos distintos. Sin serie no se puede
    # saber: un proyecto tiene un expediente en Industria y otro en Medio Ambiente.
    series: str | None = None


@dataclass(frozen=True)
class Candidate:
    """Lo que se sabe de un proyecto a partir de una publicación."""

    case: CaseNumber | None = None
    name: str | None = None
    promoter: str | None = None
    province: str | None = None
    technology: str | None = None
    megawatts: float | None = None
    is_sample: bool = False


def fold(value: str) -> str:
    """Minúsculas, sin tildes y con un solo espacio entre palabras."""
    decomposed = unicodedata.normalize("NFD", value.casefold())
    plain = "".join(
        ch if ch.isalnum() else " " for ch in decomposed if not unicodedata.combining(ch)
    )
    return " ".join(plain.split())


def _find_cases(text: str, issuer: str) -> dict[str, CaseNumber]:
    upper = " ".join(text.upper().split())
    found: dict[str, CaseNumber] = {}
    for match in _STATE_CASE.finditer(upper):
        kind, before, number, after = match.groups()
        modules = sorted(set(re.findall(r"ALM|EOL", before + after)))
        key = "-".join([f"P{kind}", number, *modules])
        found.setdefault(key, CaseNumber(match.group(0).strip(), key, "estado"))
    if found:
        return found
    if "asturias" in fold(issuer):
        for match in _ASTURIAS_CASE.finditer(upper):
            installation = match.group(3)
            key = f"ASTURIAS|{installation or match.group(0)}"
            series = "asturias-at" if installation else None
            found.setdefault(key, CaseNumber(match.group(0), key, series))
        if found:
            return found
    for match in _LABELLED_CASE.finditer(upper):
        label = match.group(1)
        if any(ch.isdigit() for ch in label):
            key = f"{fold(issuer)}|{label}"[:200]
            found.setdefault(key, CaseNumber(label, key, fold(issuer)))
    return found


def find_case_number(title: str, text: str | None, issuer: str) -> CaseNumber | None:
    """Expediente del anuncio. Con varios distintos no se puede saber cuál es: None."""
    for source in (title, text or ""):
        cases = _find_cases(source, issuer)
        if cases:
            return next(iter(cases.values())) if len(cases) == 1 else None
    return None


def quoted_name(title: str) -> str | None:
    """Primer nombre entre comillas del título: 'parque fotovoltaico "Heze"' → Heze."""
    match = _QUOTED.search(title)
    name = next((group for group in match.groups() if group), "") if match else ""
    # Comillas sin cerrar en el original: '"BESS Cáceres 2020 y "BESS Cáceres 2021"'.
    return re.sub(r"\s+[ye]\s*$", "", name).strip() or None


def _name_tokens(name: str) -> list[str]:
    tokens = fold(name).split()
    return [token for token in tokens if token not in _GENERIC] or tokens


def name_similarity(first: str, second: str) -> float:
    """De 0 a 1. "Centaurus IV" y "Centaurus VI" son plantas distintas: 0."""
    a, b = _name_tokens(first), _name_tokens(second)
    if {t for t in a if _ORDINAL.fullmatch(t)} != {t for t in b if _ORDINAL.fullmatch(t)}:
        return 0.0
    return SequenceMatcher(None, " ".join(sorted(a)), " ".join(sorted(b)), autojunk=False).ratio()


def _provinces(value: str | None) -> set[str]:
    if not value:
        return set()
    parts = re.split(r"[,/;]|\s+[ye]\s+", re.sub(r"(?i)\bprovincias? de\b", "", value))
    return {fold(part) for part in parts if fold(part)}


def _same_promoter(first: str | None, second: str | None) -> bool:
    if not first or not second:
        return False
    a, b = (" ".join(_LEGAL_FORMS.sub(" ", fold(value)).split()) for value in (first, second))
    return bool(a) and a == b


def _similar_power(first: float | None, second: float | None) -> bool:
    if not first or not second:
        return False
    return abs(first - second) <= MW_TOLERANCE * max(first, second)


def _compatible_technology(first: str | None, second: str | None) -> bool:
    unknown = {None, "otra"}
    return first == second or first in unknown or second in unknown


def name_score(a: Candidate, b: Candidate) -> float:
    """Parecido por nombre, o 0 si el resto de datos no lo respalda."""
    if not a.name or not b.name:
        return 0.0
    if not (_provinces(a.province) & _provinces(b.province)):
        return 0.0
    if not _compatible_technology(a.technology, b.technology):
        return 0.0
    if not (_same_promoter(a.promoter, b.promoter) or _similar_power(a.megawatts, b.megawatts)):
        return 0.0
    score = name_similarity(a.name, b.name)
    return score if score >= NAME_THRESHOLD else 0.0


def find_match(
    candidate: Candidate, projects: Mapping[int, Iterable[Candidate]]
) -> tuple[int, MatchMethod, float] | None:
    """Proyecto al que pertenece la publicación, o None si hay que crear uno."""
    scores: list[tuple[float, int]] = []
    for project_id, members in projects.items():
        members = list(members)
        if any(member.is_sample != candidate.is_sample for member in members):
            continue
        cases = [member.case for member in members if member.case]
        if candidate.case and candidate.case.key in {case.key for case in cases}:
            return project_id, MatchMethod.CASE_NUMBER, 1.0
        series = candidate.case.series if candidate.case else None
        if series and series in {case.series for case in cases}:
            continue  # números distintos del mismo registro
        score = max((name_score(candidate, member) for member in members), default=0.0)
        if score:
            scores.append((score, project_id))
    scores.sort(reverse=True)
    if not scores or (len(scores) > 1 and scores[0][0] == scores[1][0]):
        return None
    return scores[0][1], MatchMethod.NAME, scores[0][0]
