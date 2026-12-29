"""Reglas de emparejamiento, con títulos y expedientes reales del BOE."""

from dataclasses import replace

import pytest

from app.projects.matching import (
    Candidate,
    CaseNumber,
    MatchMethod,
    find_case_number,
    find_match,
    name_similarity,
    quoted_name,
)

HEZE = Candidate(
    case=CaseNumber("PFOT-588", "PFOT-588", "estado"),
    name="Heze",
    promoter="Promotora Ejemplo, S.L.",
    province="Huesca",
    technology="fotovoltaica",
    megawatts=42.48,
)


@pytest.mark.parametrize(
    ("title", "key"),
    [
        (
            'baterías "BAT Núñez de Balboa", Badajoz. Exp.: PFOT-031-ALM.',
            "PFOT-31-ALM",
        ),
        ('fotovoltaica y eólica "Las Quinientas". Expdte. PFot-032-ALM.', "PFOT-32-ALM"),
        ('expediente PFot-539 AC "Parque Fotovoltaico Jaime I"', "PFOT-539"),
        ("en la provincia de Cáceres. Exp.: PFOT-ALM-174 AC.", "PFOT-174-ALM"),
        ("del proyecto PFot-ALM-084-EOL Hibridación Eólica Los Belos", "PFOT-84-ALM-EOL"),
        ("del proyecto PFot-146, que comprende la planta Centaurus VI", "PFOT-146"),
        ("Red Eléctrica de España, expediente SE24/004.", "gobierno de canarias|SE24/004"),
        ("Expediente: 2026/123", "gobierno de canarias|2026/123"),
        ("por la que se aprueba el procedimiento de operación", None),
        ("Plantas de los expedientes PFot-144 y PFot-146", None),  # varios: no se sabe cuál
    ],
)
def test_finds_case_number_in_titles(title: str, key: str | None) -> None:
    case = find_case_number(title, None, "Gobierno de Canarias")

    assert (case.key if case else None) == key


def test_case_number_falls_back_to_the_text() -> None:
    case = find_case_number("Anuncio sin número", "a) Expediente: PFot-209 b) Peticionario", "X")

    assert case and case.key == "PFOT-209"


def test_quoted_name() -> None:
    assert quoted_name('el parque fotovoltaico "Heze" de 42,48 MW') == "Heze"
    assert quoted_name("el parque «Los Vientos I» en Zaragoza") == "Los Vientos I"
    assert quoted_name('baterías "BESS Cáceres 2020 y "BESS Cáceres 2021"') == "BESS Cáceres 2020"
    assert quoted_name("sin comillas") is None


def test_same_name_written_differently() -> None:
    assert name_similarity('Parque Fotovoltaico "Heze"', "PSF Heze") == 1
    assert name_similarity("Núñez de Balboa", "BAT Nuñez de Balboa") == 1


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Centaurus IV", "Centaurus VI"),
        ("Los Vientos I", "Los Vientos"),
        ("Envatios XIII Fase 1", "Envatios XIII Fase 2"),
    ],
)
def test_numbered_plants_are_different(first: str, second: str) -> None:
    assert name_similarity(first, second) == 0


def test_case_number_wins_even_if_power_and_name_change() -> None:
    later = replace(HEZE, name="Heze modificado", megawatts=60.0, province=None)

    assert find_match(later, {7: [HEZE]}) == (7, MatchMethod.CASE_NUMBER, 1.0)


def test_different_numbers_of_one_registry_never_match() -> None:
    other = replace(HEZE, case=CaseNumber("PFOT-1", "PFOT-1", "estado"))

    assert find_match(other, {7: [HEZE]}) is None


def test_without_case_number_name_needs_support() -> None:
    no_case = replace(HEZE, case=None)

    assert find_match(no_case, {7: [HEZE]}) == (7, MatchMethod.NAME, 1.0)
    # La potencia cambió, pero el promotor es el mismo (con otra forma jurídica).
    changed = replace(no_case, megawatts=60.0, promoter="PROMOTORA EJEMPLO S.L.U.")
    assert find_match(changed, {7: [HEZE]}) is not None
    # Otro promotor y otra potencia: solo coincide el nombre.
    assert find_match(replace(changed, promoter="Otra, S.A."), {7: [HEZE]}) is None
    assert find_match(replace(no_case, province="Teruel"), {7: [HEZE]}) is None
    assert find_match(replace(no_case, technology="almacenamiento"), {7: [HEZE]}) is None


def test_ambiguous_or_sample_data_is_kept_apart() -> None:
    no_case = replace(HEZE, case=None)

    assert find_match(no_case, {7: [HEZE], 8: [no_case]}) is None
    assert find_match(replace(HEZE, is_sample=True), {7: [HEZE]}) is None


def test_asturian_case_is_the_same_in_boe_and_bopa() -> None:
    boe = find_case_number(
        "Anuncio … Expediente AUTO/2024/11341 (AT-14012).",
        None,
        "COMUNIDAD AUTÓNOMA DEL PRINCIPADO DE ASTURIAS",
    )
    bopa = find_case_number(
        "Resolución … Expte. AUTO/2026/5361 (AT-14012).", None, "Principado de Asturias. X"
    )

    assert boe and bopa
    assert boe.key == bopa.key == "ASTURIAS|AT-14012"


def test_files_from_different_departments_can_be_one_project() -> None:
    environment = find_case_number(
        "Expte. IA-IA-0101/2026//AUTO/2026/70101.", None, "Principado de Asturias. X"
    )
    assert environment and environment.key == "ASTURIAS|AUTO/2026/70101"

    # Impacto ambiental de un proyecto ya visto en Industria: se compara por nombre.
    match = find_match(replace(HEZE, case=environment), {7: [HEZE]})
    assert match and match[1] is MatchMethod.NAME
