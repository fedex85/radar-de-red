"""Nivel de capacidad de una subestación para colorear el mapa.

Se usa la mayor capacidad disponible entre sus puntos de conexión: es la mejor opción real
que tendría un promotor en esa subestación. Los umbrales son orientativos (una planta
fotovoltaica media en distribución ronda los 5 a 50 MW).
"""

from decimal import Decimal
from enum import StrEnum

HIGH_THRESHOLD_MW = Decimal("10")


class CapacityLevel(StrEnum):
    HIGH = "high"  # ≥ 10 MW disponibles en algún punto de conexión
    MEDIUM = "medium"  # algo disponible, pero menos de 10 MW
    EXHAUSTED = "exhausted"  # 0 MW en todos sus puntos de conexión
    UNKNOWN = "unknown"  # sin dato publicado


def capacity_level(max_available_mw: Decimal | None) -> CapacityLevel:
    if max_available_mw is None:
        return CapacityLevel.UNKNOWN
    if max_available_mw <= 0:
        return CapacityLevel.EXHAUSTED
    if max_available_mw < HIGH_THRESHOLD_MW:
        return CapacityLevel.MEDIUM
    return CapacityLevel.HIGH
