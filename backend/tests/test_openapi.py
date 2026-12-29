import json

from app.config import PROJECT_DIR
from app.main import app


def test_frontend_contract_is_up_to_date() -> None:
    """Los tipos del panel salen de este archivo. Si falla, sigue "Tipos de la API" en su README."""
    contract = json.loads((PROJECT_DIR / "frontend/openapi.json").read_text(encoding="utf-8"))

    assert contract == json.loads(json.dumps(app.openapi()))
