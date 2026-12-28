from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api.health import DatabaseStatus, database_status
from app.main import app


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_health_ok_when_postgis_responds(client: TestClient) -> None:
    app.dependency_overrides[database_status] = lambda: DatabaseStatus(
        ok=True, postgis_version="3.4 USE_GEOS=1"
    )

    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == {"ok": True, "postgis_version": "3.4 USE_GEOS=1"}


def test_health_returns_503_when_database_is_down(client: TestClient) -> None:
    app.dependency_overrides[database_status] = lambda: DatabaseStatus(ok=False)

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["database"]["ok"] is False


def test_unreachable_database_is_reported_not_raised(client: TestClient) -> None:
    """Sin override: la URL apunta a un puerto cerrado y el endpoint no debe romperse."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.db import get_session

    engine = create_engine(
        "postgresql+psycopg://x:x@127.0.0.1:1/x", connect_args={"connect_timeout": 1}
    )

    def broken_session() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = broken_session

    response = client.get("/health")

    assert response.status_code == 503
