"""Guardado en lote de subestaciones, puntos de conexión y capacidad (unas 3.000 filas)."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import CapacityKind, CapacitySnapshot, GridNode, Substation
from app.scrapers.base import SaveStats
from app.scrapers.capacity.cnmc_format import CapacityRow

CHUNK_SIZE = 500  # muy por debajo del límite de 65.535 parámetros por sentencia


@dataclass(frozen=True)
class CapacityRecord:
    row: CapacityRow
    node_code: str
    published_on: date
    source_url: str
    kind: CapacityKind = CapacityKind.GENERATION


def _chunks[T](items: Sequence[T], size: int = CHUNK_SIZE) -> Iterator[Sequence[T]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def save_capacity(session: Session, records: list[CapacityRecord], run_id: int) -> SaveStats:
    if not records:
        return SaveStats(new=0, updated=0, unchanged=0)

    substation_ids = _upsert_substations(session, records)
    node_ids = _upsert_nodes(session, records, substation_ids)

    new = 0
    snapshots = [
        {
            "node_id": node_ids[(r.row.operator_code, r.row.substation_code, r.node_code)],
            "kind": r.kind.value,
            "published_on": r.published_on,
            "available_mw": r.row.available_mw,
            "occupied_mw": r.row.occupied_mw,
            "pending_mw": r.row.pending_mw,
            "regulatory_reserved": r.row.regulatory_reserved,
            "scc_limited": r.row.scc_limited,
            "zero_star": r.row.zero_star,
            "positions_occupied": r.row.positions_occupied,
            "positions_free": r.row.positions_free,
            "comments": r.row.comments,
            "source_url": r.source_url,
            "run_id": run_id,
        }
        for r in records
    ]
    for chunk in _chunks(snapshots):
        statement = (
            insert(CapacitySnapshot)
            .values(list(chunk))
            .on_conflict_do_nothing(constraint="uq_capacity_snapshots_node_kind_date")
            .returning(CapacitySnapshot.id)
        )
        new += len(session.execute(statement).all())
    return SaveStats(new=new, updated=0, unchanged=len(records) - new)


def _upsert_substations(
    session: Session, records: list[CapacityRecord]
) -> dict[tuple[str, str], int]:
    # Una fila por subestación (el CSV trae una por punto de conexión).
    latest: dict[tuple[str, str], CapacityRow] = {}
    for record in records:
        latest[(record.row.operator_code, record.row.substation_code)] = record.row

    values: list[dict[str, Any]] = [
        {
            "operator_code": row.operator_code,
            "code": row.substation_code,
            "province": row.province,
            "municipality": row.municipality,
            "transport_node": row.transport_node,
            # UTM ETRS89 → WGS84 lo hace PostGIS: sin librerías extra de proyecciones.
            "location": func.ST_Transform(
                func.ST_SetSRID(func.ST_MakePoint(float(row.utm_x), float(row.utm_y)), row.srid),
                4326,
            ),
        }
        for row in latest.values()
    ]
    ids: dict[tuple[str, str], int] = {}
    for chunk in _chunks(values):
        base = insert(Substation).values(list(chunk))
        statement = base.on_conflict_do_update(
            constraint="uq_substations_operator_code",
            set_={
                "province": base.excluded.province,
                "municipality": base.excluded.municipality,
                "transport_node": base.excluded.transport_node,
                "location": base.excluded.location,
                "updated_at": func.now(),
            },
        ).returning(Substation.id, Substation.operator_code, Substation.code)
        for substation_id, operator_code, code in session.execute(statement):
            ids[(operator_code, code)] = substation_id
    return ids


def _upsert_nodes(
    session: Session,
    records: list[CapacityRecord],
    substation_ids: dict[tuple[str, str], int],
) -> dict[tuple[str, str, str], int]:
    unique: dict[tuple[str, str, str], CapacityRecord] = {}
    for record in records:
        unique[(record.row.operator_code, record.row.substation_code, record.node_code)] = record

    by_substation_id = {substation_id: key for key, substation_id in substation_ids.items()}
    values = [
        {
            "substation_id": substation_ids[(key[0], key[1])],
            "code": key[2],
            "name": record.row.node_name,
            "voltage_kv": record.row.voltage_kv,
        }
        for key, record in unique.items()
    ]
    ids: dict[tuple[str, str, str], int] = {}
    for chunk in _chunks(values):
        base = insert(GridNode).values(list(chunk))
        statement = base.on_conflict_do_update(
            constraint="uq_grid_nodes_substation_code",
            set_={"name": base.excluded.name, "voltage_kv": base.excluded.voltage_kv},
        ).returning(GridNode.id, GridNode.substation_id, GridNode.code)
        for node_id, substation_id, code in session.execute(statement):
            operator_code, substation_code = by_substation_id[substation_id]
            ids[(operator_code, substation_code, code)] = node_id
    return ids
