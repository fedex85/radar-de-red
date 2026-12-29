from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.api.routes import parse_bbox
from app.capacity_levels import CapacityLevel, capacity_level


@pytest.mark.parametrize(
    ("mw", "level"),
    [
        (None, CapacityLevel.UNKNOWN),
        (Decimal("0"), CapacityLevel.EXHAUSTED),
        (Decimal("0.5"), CapacityLevel.MEDIUM),
        (Decimal("9.99"), CapacityLevel.MEDIUM),
        (Decimal("10"), CapacityLevel.HIGH),
        (Decimal("328.92"), CapacityLevel.HIGH),
    ],
)
def test_capacity_level(mw: Decimal | None, level: CapacityLevel) -> None:
    assert capacity_level(mw) is level


def test_bbox_is_parsed() -> None:
    assert parse_bbox("-6.5,43.0,-5.0,43.7") == (-6.5, 43.0, -5.0, 43.7)
    assert parse_bbox(None) is None


@pytest.mark.parametrize("bbox", ["1,2,3", "a,b,c,d", "10,40,5,45", "-200,0,0,10"])
def test_invalid_bbox_is_rejected(bbox: str) -> None:
    with pytest.raises(HTTPException):
        parse_bbox(bbox)
