"""LLM simulado: devuelve respuestas guionizadas y guarda lo que se le pidió."""

import json
from datetime import date
from typing import Any

from app.classification.llm import LLMError, LLMResponse, Message
from app.models import Bulletin

VALID_OUTPUT = {
    "categoria": "informacion_publica",
    "tecnologia": "almacenamiento",
    "confianza": 0.93,
    "resumen": "Información pública de la AAP y AAC del módulo de baterías "
    '"BAT Núñez de Balboa" en Badajoz.',
    "entidades": {
        "proyecto": "BAT Núñez de Balboa",
        "promotor": "Proyecto Núñez de Balboa, S.L.",
        "potencia_mw": None,
        "provincia": "Badajoz",
        "municipios": ["Hinojosa del Valle", "Usagre"],
    },
}


def valid_json(**overrides: Any) -> str:
    return json.dumps({**VALID_OUTPUT, **overrides}, ensure_ascii=False)


class FakeLLM:
    provider = "fake"

    def __init__(self, *responses: str | LLMError, model: str = "fake-model-1") -> None:
        self.model = model
        self._responses = list(responses)
        self.calls: list[list[Message]] = []

    def complete_json(
        self, system: str, messages: list[Message], schema: dict[str, Any]
    ) -> LLMResponse:
        self.calls.append(list(messages))
        response = self._responses.pop(0) if self._responses else valid_json()
        if isinstance(response, LLMError):
            raise response
        return LLMResponse(text=response, model=self.model, latency_ms=10)


def make_bulletin(text: str | None = "Texto del anuncio.", **overrides: Any) -> Bulletin:
    values: dict[str, Any] = {
        "id": 1,
        "source_id": 1,
        "external_id": "BOE-B-2026-42004",
        "published_on": date(2026, 12, 22),
        "section": "5B",
        "department": "MINISTERIO DE POLÍTICA TERRITORIAL Y MEMORIA DEMOCRÁTICA",
        "title": "Anuncio del Área de Industria y Energía ... baterías ...",
        "url": "https://www.boe.es/diario_boe/txt.php?id=BOE-B-2026-42004",
        "text": text,
        "content_hash": "x" * 64,
    }
    values.update(overrides)
    return Bulletin(**values)
