"""Pruebas contra una base de datos PostGIS real (en CI o con `docker compose up db`)."""

import os

import pytest
from fastapi.testclient import TestClient

from app.main import app

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_INTEGRATION") != "1", reason="RUN_INTEGRATION != 1"),
]


def test_health_against_real_postgis() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["database"]["postgis_version"]
