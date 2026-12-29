"""Fechas en hora de Madrid: los boletines y los horarios del worker se rigen por ella."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("Europe/Madrid")


def today() -> date:
    return datetime.now(TIMEZONE).date()
