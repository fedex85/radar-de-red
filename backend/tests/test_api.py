"""API contra PostGIS real con datos de las fixtures. Se ejecuta con RUN_INTEGRATION=1."""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.classification.classifier import classify
from app.classification.prompt import PROMPT_VERSION
from app.classification.repository import pending_bulletins, save_result
from app.db import get_session
from app.main import app
from app.models import ScraperRun, Source
from app.scrapers.runner import run_scraper
from tests.boe_fakes import ENERGY_IDS, FakeBoe
from tests.conftest import requires_db
from tests.ide_fakes import FakeIde
from tests.llm_fakes import FakeLLM, valid_json

pytestmark = requires_db


@pytest.fixture
def client(session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    def session_override() -> Iterator[Session]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def loaded(session_factory: sessionmaker[Session]) -> None:
    run_scraper(FakeIde().scraper(), session_factory, date(2026, 10, 1))  # histórico
    run_scraper(FakeIde().scraper(), session_factory, date(2026, 12, 28))
    run_scraper(FakeBoe().scraper(), session_factory, date(2026, 12, 22))
    # Una clasificación con poca confianza y el resto normales.
    llm = FakeLLM(valid_json(confianza=0.55))
    with session_factory() as session:
        for bulletin in pending_bulletins(
            session, prompt_version=PROMPT_VERSION, model=llm.model, limit=50
        ):
            save_result(
                session, classify(bulletin, llm, max_input_chars=6000, review_threshold=0.9)
            )
        session.commit()


@pytest.mark.usefixtures("loaded")
def test_substations_geojson(client: TestClient) -> None:
    body = client.get("/api/v1/substations").json()

    assert body["type"] == "FeatureCollection"
    assert len(body["features"]) == 8
    lada = next(f for f in body["features"] if f["properties"]["code"] == "3844")
    lon, lat = lada["geometry"]["coordinates"]
    assert -5.75 < lon < -5.65 and 43.27 < lat < 43.33
    props = lada["properties"]
    assert props["max_available_mw"] == 10.2
    assert props["level"] == "high"
    assert props["nodes"] == 2
    assert props["published_on"] == "2026-12-03"  # el más reciente, no el histórico
    assert props["source_url"].endswith("_r1-001_generacion-1-")


@pytest.mark.usefixtures("loaded")
def test_levels_cover_exhausted_and_medium(client: TestClient) -> None:
    levels = {
        f["properties"]["code"]: f["properties"]["level"]
        for f in client.get("/api/v1/substations").json()["features"]
    }

    assert levels["3204"] == "exhausted"  # Elgea: 0 MW
    assert levels["4030"] == "medium"  # Getafe: 1,97 MW
    assert levels["3583"] == "high"  # Madrid: 328,92 MW


@pytest.mark.usefixtures("loaded")
def test_bbox_filters_substations(client: TestClient) -> None:
    asturias = client.get("/api/v1/substations", params={"bbox": "-7.2,42.9,-4.5,43.7"}).json()

    assert [f["properties"]["code"] for f in asturias["features"]] == ["3844"]
    assert client.get("/api/v1/substations", params={"bbox": "x"}).status_code == 422


@pytest.mark.usefixtures("loaded")
def test_substation_detail_with_history(client: TestClient) -> None:
    features = client.get("/api/v1/substations").json()["features"]
    ali = next(f for f in features if f["properties"]["code"] == "3017")

    detail = client.get(f"/api/v1/substations/{ali['id']}").json()

    assert len(detail["nodes"]) == 4
    node = detail["nodes"][0]
    assert node["voltage_kv"] == 30.0
    assert [p["published_on"] for p in node["history"]] == ["2026-12-03", "2026-09-04"]
    assert client.get("/api/v1/substations/999999").status_code == 404


@pytest.mark.usefixtures("loaded")
def test_bulletins_with_latest_classification(client: TestClient) -> None:
    page = client.get("/api/v1/bulletins").json()

    assert page["total"] == len(ENERGY_IDS)
    first = page["items"][0]
    assert first["source"] == "boe"
    assert first["classification"]["status"] == "ok"
    assert first["classification"]["calibrated_confidence"] is None
    review = client.get("/api/v1/bulletins", params={"needs_review": True}).json()
    assert review["total"] == 1
    assert review["items"][0]["classification"]["model_confidence"] == 0.55


@pytest.mark.usefixtures("loaded")
def test_bulletins_pagination_and_validation(client: TestClient) -> None:
    page = client.get("/api/v1/bulletins", params={"limit": 2, "offset": 2}).json()

    assert len(page["items"]) == 2
    assert page["offset"] == 2
    assert client.get("/api/v1/bulletins", params={"limit": 500}).status_code == 422
    assert client.get("/api/v1/bulletins", params={"category": "inventada"}).status_code == 422


@pytest.mark.usefixtures("loaded")
def test_stats(client: TestClient) -> None:
    stats = client.get("/api/v1/stats").json()

    assert stats["substations"] == 8
    assert stats["substations_with_capacity"] == 5  # Lada, Ali, Benidorm, Olite y Getafe
    assert stats["nodes"] == 12
    assert stats["nodes_exhausted"] == 3  # Elgea, Puentelarra y Llodio
    assert stats["capacity_published_on"] == "2026-12-03"
    assert stats["bulletins"] == len(ENERGY_IDS)
    assert stats["classified"] == len(ENERGY_IDS)
    assert stats["pending_review"] == 1
    assert stats["unclassified"] == 0


@pytest.mark.usefixtures("loaded")
def test_scrapers_status(client: TestClient) -> None:
    statuses = {s["code"]: s for s in client.get("/api/v1/scrapers").json()}

    assert set(statuses) == {"boe", "ide-capacidad-generacion"}
    assert statuses["boe"]["last_run"]["status"] == "success"
    assert statuses["boe"]["last_success_at"] is not None


def test_empty_database_returns_empty_responses(client: TestClient) -> None:
    assert client.get("/api/v1/substations").json()["features"] == []
    assert client.get("/api/v1/bulletins").json()["total"] == 0
    assert client.get("/api/v1/stats").json()["capacity_published_on"] is None
    assert client.get("/api/v1/scrapers").json() == []


@pytest.mark.usefixtures("loaded")
def test_large_responses_are_gzipped(client: TestClient) -> None:
    response = client.get("/api/v1/substations", headers={"Accept-Encoding": "gzip"})

    assert response.headers["content-encoding"] == "gzip"


@pytest.mark.usefixtures("loaded")
def test_bulletins_include_approximate_location(client: TestClient) -> None:
    location = client.get("/api/v1/bulletins").json()["items"][0]["location"]

    assert location["municipality"] == "Hinojosa del Valle"
    assert location["province"] == "Badajoz"


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/substations/99999999999999",
        "/api/v1/substations/0",
        "/api/v1/bulletins?offset=99999999999999999999999",
        "/api/v1/projects?offset=99999999999999999999999",
        "/api/v1/substations?bbox=nan,1,2,3",
    ],
)
def test_out_of_range_numbers_are_rejected(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 422


def test_scraper_errors_do_not_expose_internal_details(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    errors = {
        "a": ("StructureChangedError: Falta la cabecera", "Falta la cabecera"),
        "b": ("ConnectTimeout: https://interno/x", "La fuente no respondió"),
        "c": ("OperationalError: host=db user=radar", "Error interno: consulta los registros"),
    }
    with session_factory() as session:
        for code, (error, _) in errors.items():
            source = Source(code=code, name=code, base_url="x", scraper_type="api")
            source.runs.append(ScraperRun(status="failed", error=error))
            session.add(source)
        session.commit()

    shown = {s["code"]: s["last_run"]["error"] for s in client.get("/api/v1/scrapers").json()}

    assert shown == {code: public for code, (_, public) in errors.items()}
