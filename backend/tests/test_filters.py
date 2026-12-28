import pytest

from app.scrapers.filters import energy_matches, is_energy_related


@pytest.mark.parametrize(
    "title",
    [
        "Anuncio del Área de Industria y Energía de la Delegación del Gobierno en Extremadura ...",
        "Resolución de la Dirección General de Energía por la que se concede ...",
        "Parque eólico de 49,5 MW y su infraestructura de evacuación",
        "Planta FOTOVOLTAICA Los Llanos",
        "Línea de evacuación a 220 kV",
        "Instalación de almacenamiento por baterías",
    ],
)
def test_detects_energy_titles(title: str) -> None:
    assert is_energy_related(title)


@pytest.mark.parametrize(
    "title",
    [
        "Anuncio de la Confederación Hidrográfica del Duero, O.A, de información pública de la "
        "concesión de un aprovechamiento de aguas subterráneas",
        "Anuncio de la Facultad de Economía y Empresa sobre extravío de título universitario.",
        "AGENCIA TRIBUTARIA CANARIA",
        "Real Decreto-ley 47/2026, de medidas urgentes en materia económica y empresarial.",
    ],
)
def test_ignores_non_energy_titles(title: str) -> None:
    assert not is_energy_related(title)


def test_matches_ignore_accents_and_case() -> None:
    assert "subestacion" in energy_matches("SUBESTACIÓN Bienvenida")


def test_units_need_a_number() -> None:
    assert energy_matches("Potencia instalada de 12,6 MWp") == ["12,6 mwp"]
    assert energy_matches("Ministerio de Hacienda (KV Asesores)") == []
