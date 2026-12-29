"""Proyectos contra PostGIS real. Se ejecuta con RUN_INTEGRATION=1."""

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db import get_session
from app.main import app
from app.models import Bulletin, Classification, Project, ProjectEvent, Source
from app.projects.service import run
from tests.conftest import requires_db

pytestmark = requires_db
ENTITIES = {
    "proyecto": "Heze",
    "promotor": "Promotora Ejemplo, S.L.",
    "potencia_mw": 42.48,
    "provincia": "Huesca",
    "municipios": ["Fraga"],
}


class Boletin:
    """Crea publicaciones clasificadas en la base de datos de pruebas."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self.sessions = sessions
        self.clock = datetime(2026, 1, 1, tzinfo=UTC)
        with sessions() as session:
            source = Source(code="boe", name="BOE", base_url="x", scraper_type="api")
            session.add(source)
            session.commit()
            self.source_id = source.id

    def publish(self, title: str, day: date, **classification: Any) -> int:
        with self.sessions() as session:
            count = session.scalar(select(func.count()).select_from(Bulletin)) or 0
            bulletin = Bulletin(
                source_id=self.source_id,
                external_id=f"T-{count + 1}",
                published_on=day,
                section="5B",
                department="MINISTERIO",
                title=title,
                url="https://www.boe.es/x",
                content_hash="x" * 64,
            )
            session.add(bulletin)
            session.commit()
            self.classify(bulletin.id, **classification)
            return bulletin.id

    def classify(self, bulletin_id: int, **overrides: Any) -> None:
        self.clock += timedelta(minutes=1)
        entities = {**ENTITIES, **overrides.pop("entities", {})}
        values: dict[str, Any] = {
            "status": "ok",
            "category": "informacion_publica",
            "technology": "fotovoltaica",
            "model_confidence": 0.95,
            "summary": "Resumen",
            "entities": entities,
            "provider": "fake",
            "model": "m",
            "prompt_version": "1",
            "input_chars": 1,
            "input_hash": "x",
            "attempts": 1,
            "latency_ms": 1,
            "created_at": self.clock,
        }
        with self.sessions() as session:
            session.add(Classification(bulletin_id=bulletin_id, **{**values, **overrides}))
            session.commit()


@pytest.fixture
def boletin(session_factory: sessionmaker[Session]) -> Boletin:
    return Boletin(session_factory)


@pytest.fixture
def client(session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    def session_override() -> Iterator[Session]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_announcements_of_one_case_become_one_project(boletin: Boletin, client: TestClient) -> None:
    boletin.publish('Parque "Heze". Expte. PFot-588.', date(2022, 11, 22))
    boletin.publish(
        "Modificación del expediente PFot-588 AC",
        date(2024, 7, 29),
        category="autorizacion_construccion",
        entities={"potencia_mw": 60.0, "promotor": None},
    )
    boletin.publish("Parque de otro expediente, PFot-589", date(2024, 7, 30))
    boletin.publish("Precios del gas", date(2024, 7, 30), category="otro_energia")

    first = run(boletin.sessions)
    again = run(boletin.sessions)

    assert (first.created, first.linked) == (2, 1)
    assert (again.created, again.linked) == (0, 0)
    page = client.get("/api/v1/projects").json()
    assert page["total"] == 2
    heze = page["items"][1]
    assert heze["name"] == "Heze"
    assert heze["case_number"] == "PFOT-588"
    assert heze["capacity_mw"] == 60.0  # la última publicada
    assert heze["promoter"] == "Promotora Ejemplo, S.L."  # no consta en la última
    assert heze["stage"] == "autorizacion_construccion"
    assert (heze["first_published_on"], heze["last_published_on"]) == ("2022-11-22", "2024-07-29")
    assert heze["municipality"] == "Fraga"
    lon, lat = heze["coordinates"]
    assert 0 < lon < 0.6 and 41.3 < lat < 41.7
    assert [event["match_method"] for event in heze["events"]] == ["case_number", "new"]
    bulletins = client.get("/api/v1/bulletins").json()["items"]
    assert [b["project_id"] is None for b in bulletins].count(True) == 1  # el del gas


def test_reclassification_updates_or_removes_the_project(boletin: Boletin) -> None:
    kept = boletin.publish('Parque "Heze". Expte. PFot-588.', date(2026, 11, 22))
    dropped = boletin.publish("Otro parque, PFot-600", date(2026, 11, 23))
    run(boletin.sessions)
    with boletin.sessions() as session:
        original = session.scalar(select(ProjectEvent.project_id).filter_by(bulletin_id=kept))

    boletin.classify(kept, entities={"proyecto": "Heze Solar"})
    boletin.classify(dropped, category="no_relevante")
    run(boletin.sessions)

    with boletin.sessions() as session:
        project = session.scalars(select(Project)).one()
    assert project.id == original  # el identificador no cambia
    assert project.name == "Heze Solar"


def test_failed_reclassification_keeps_the_previous_one(
    boletin: Boletin, client: TestClient
) -> None:
    bulletin = boletin.publish('Parque "Heze". Expte. PFot-588.', date(2026, 11, 22))
    boletin.classify(
        bulletin, status="failed", category=None, technology=None, model_confidence=None
    )

    assert run(boletin.sessions).created == 1
    assert client.get("/api/v1/bulletins").json()["items"][0]["classification"]["status"] == "ok"


def test_unidentified_and_filters(boletin: Boletin, client: TestClient) -> None:
    boletin.publish("Línea sin nombre ni número", date(2026, 11, 1), entities={"proyecto": None})
    boletin.publish('Parque "Heze"', date(2026, 11, 2))
    summary = run(boletin.sessions)

    assert (summary.created, summary.unidentified) == (1, 1)
    eolica = client.get("/api/v1/projects", params={"technology": "eolica"}).json()
    assert (eolica["total"], eolica["items"]) == (0, [])
    assert client.get("/api/v1/projects", params={"technology": "x"}).status_code == 422


def test_rebuild_gives_the_same_grouping(boletin: Boletin) -> None:
    for day in (1, 2):
        boletin.publish('Parque "Heze". Expte. PFot-588.', date(2026, 11, day))
    run(boletin.sessions)

    summary = run(boletin.sessions, rebuild=True)

    assert (summary.created, summary.linked) == (1, 1)


def test_case_number_found_later_joins_the_existing_project(boletin: Boletin) -> None:
    boletin.publish('Parque "Heze". Expte. PFot-588.', date(2026, 11, 1))
    late = boletin.publish(
        "Anuncio sin número en el título",
        date(2026, 11, 2),
        entities={"proyecto": "Otro nombre", "promotor": None, "potencia_mw": None},
    )
    assert run(boletin.sessions).created == 2

    with boletin.sessions() as session:  # se descarga por fin el texto, con el expediente
        session.get_one(Bulletin, late).text = "a) Expediente: PFot-588."
        session.commit()
    boletin.classify(late)
    run(boletin.sessions)

    with boletin.sessions() as session:
        project = session.scalars(select(Project)).one()
        assert session.scalar(select(func.count()).select_from(ProjectEvent)) == 2
    assert project.case_key == "PFOT-588"
