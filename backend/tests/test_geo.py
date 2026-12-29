import pytest

from app.geo import locate, locate_entities


@pytest.mark.parametrize(
    ("municipality", "province", "lon", "lat"),
    [
        ("Usagre", "Badajoz", -6.18, 38.39),
        ("ICOD DE LOS VINOS", "Santa Cruz de Tenerife", -16.69, 28.33),
        ("Realejos, Los", "Santa Cruz de Tenerife", -16.58, 28.35),
        ("Alicante", "Alicante", -0.5, 38.4),
        ("Vitoria-Gasteiz", "Álava", -2.7, 42.85),
    ],
)
def test_locates_municipalities(municipality: str, province: str, lon: float, lat: float) -> None:
    place = locate([municipality], province)

    assert place is not None
    assert place.lon == pytest.approx(lon, abs=0.1)
    assert place.lat == pytest.approx(lat, abs=0.1)


def test_wrong_province_or_unknown_name_is_not_guessed() -> None:
    assert locate(["Usagre"], "Lugo") is None
    assert locate(["Villainventada del Monte"], "Badajoz") is None
    assert locate([], "Badajoz") is None


def test_ambiguous_name_without_province_is_not_guessed() -> None:
    assert locate(["Mieres"], None) is None  # hay uno en Asturias y otro en Girona


def test_tries_the_next_municipality() -> None:
    place = locate(["Desconocido", "Usagre"], "Badajoz")

    assert place is not None and place.municipality == "Usagre"


@pytest.mark.parametrize("entities", [None, {}, {"municipios": "Usagre"}, {"municipios": [3]}])
def test_malformed_entities_are_ignored(entities: dict[str, object] | None) -> None:
    assert locate_entities(entities) is None
