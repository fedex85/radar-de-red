"""Comprueba contra el anuncio la potencia que extrajo la IA."""

import re
from collections.abc import Mapping

_DECIMAL_MW = re.compile(r"\b(\d{1,3}),(\d{3})\s*MW", re.IGNORECASE)


def checked_megawatts(entities: Mapping[str, object] | None, source_text: str) -> float | None:
    """Potencia en MW, o None si no consta.

    En los boletines "2,220 MW" son 2,22 MW, pero a veces el modelo lee 2220. Se corrige al leer
    y no al guardar: en la base de datos queda lo que respondió la IA, para poder auditarla.
    """
    value = (entities or {}).get("potencia_mw")
    if isinstance(value, bool) or not isinstance(value, int | float) or value <= 0:
        return None
    for whole, decimals in _DECIMAL_MW.findall(source_text):
        if value == int(whole + decimals):
            return float(f"{whole}.{decimals}")
    return float(value)
