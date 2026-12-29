import pytest

from app.classification.power import checked_megawatts


@pytest.mark.parametrize(
    ("value", "text", "expected"),
    [
        (2220, "Agrovoltaica Espluga I de 2,220 MW de potencia instalada", 2.22),  # caso real
        (145.024, "FV Cofrentes I de 145,024 MW", 145.024),
        (1240, "un total de 1.240 MW", 1240),
        (57.5, "58,06 MWp / 57,5 MW instalados", 57.5),
        (None, "sin potencia", None),
        (0, "0 MW", None),
        ("57", "57 MW", None),
        (True, "1 MW", None),
    ],
)
def test_power_is_checked_against_the_source(
    value: object, text: str, expected: float | None
) -> None:
    assert checked_megawatts({"potencia_mw": value}, text) == expected
    assert checked_megawatts(None, text) is None
