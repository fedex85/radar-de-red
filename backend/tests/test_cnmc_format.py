from decimal import Decimal

import pytest

from app.scrapers.base import StructureChangedError
from app.scrapers.capacity.cnmc_format import (
    GENERATION_COLUMNS,
    SRID_BALEARES,
    SRID_CANARIAS,
    SRID_PENINSULA,
    decode,
    parse_generation_csv,
    srid_for_province,
)
from tests.ide_fakes import CSV

HEADER = ";".join(GENERATION_COLUMNS)


def rows() -> list:  # type: ignore[type-arg]
    return parse_generation_csv(decode(CSV))


def test_parses_real_ide_file_with_bom_crlf_and_decimal_comma() -> None:
    parsed = rows()

    assert len(parsed) == 12
    lada = parsed[0]
    assert lada.operator_code == "R1-001"
    assert lada.province == "Asturias"
    assert lada.substation_code == "3844"
    assert lada.voltage_kv == Decimal("132")
    assert lada.available_mw == Decimal("10.2")
    assert lada.utm_x == Decimal("281121.129079669")
    assert lada.srid == SRID_PENINSULA
    assert lada.transport_node == "CT LADA 400"
    # Columnas extra de i-DE, con los espacios de relleno normalizados.
    assert lada.node_name == "LADA 132.00"
    assert lada.node_id == "0012001072"


def test_decimal_voltage_and_empty_positions() -> None:
    ali_t3 = rows()[2]

    assert ali_t3.voltage_kv == Decimal("13.2")
    assert ali_t3.positions_occupied is None
    assert ali_t3.positions_free is None
    assert ali_t3.occupied_mw == Decimal("0.3")


def test_flags_and_comments() -> None:
    by_id = {row.node_id: row for row in rows()}

    reserved = by_id["0025230001"]
    assert reserved.regulatory_reserved is True
    assert reserved.comments == "Nudo de transporte en concurso de generación"
    assert by_id["0025210000"].zero_star is True
    assert by_id["0031002354"].scc_limited is True
    assert by_id["0012001072"].comments is None


def test_several_nodes_share_substation_and_voltage() -> None:
    same = [r for r in rows() if r.substation_code == "3017" and r.voltage_kv == Decimal("30")]

    assert len(same) == 2
    assert {r.node_id for r in same} == {"0025230001", "0025230002"}


@pytest.mark.parametrize(
    ("province", "srid"),
    [
        ("Asturias", SRID_PENINSULA),
        ("Palmas, Las", SRID_CANARIAS),
        ("Santa Cruz de Tenerife", SRID_CANARIAS),
        ("Balears, Illes", SRID_BALEARES),
        ("Melilla", SRID_PENINSULA),
    ],
)
def test_utm_zone_by_province(province: str, srid: int) -> None:
    assert srid_for_province(province) == srid


def test_header_change_is_detected() -> None:
    changed = HEADER.replace("Capacidad disponible (MW)", "Disponible MW")

    with pytest.raises(StructureChangedError, match="Disponible MW"):
        parse_generation_csv(changed + "\n")


def test_file_without_extra_columns_is_accepted() -> None:
    line = "R1-299;Asturias;Oviedo;268000,5;4805000,25;S1;20;1,5;0;0;0;;;TABIELLA 220;0;0;"

    (row,) = parse_generation_csv(f"{HEADER}\n{line}\n")

    assert row.node_id is None
    assert row.node_name is None
    assert row.available_mw == Decimal("1.5")


def test_many_invalid_rows_fail_the_whole_file() -> None:
    bad = "R1-001;Asturias;Oviedo;x;y;S1;20;abc;0;0;0;;;N;0;0;"

    with pytest.raises(StructureChangedError, match="filas no válidas"):
        parse_generation_csv(f"{HEADER}\n{bad}\n")


def test_windows_1252_files_are_decoded() -> None:
    assert decode("Subestación".encode("cp1252")) == "Subestación"
