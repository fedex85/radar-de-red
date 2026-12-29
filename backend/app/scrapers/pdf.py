"""Texto de los PDF de boletines oficiales."""

import io
import re
from collections.abc import Iterable

import pdfplumber

from app.scrapers.base import StructureChangedError

_HYPHENATED = re.compile(r"(\w)-\n(?=[a-záéíóúüñ])")


def extract_pdf_text(content: bytes, *, skip_lines: Iterable[re.Pattern[str]] = ()) -> str:
    """Texto horizontal del PDF, sin cabeceras ni pies y con las palabras partidas unidas."""
    skip = list(skip_lines)
    try:
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            # El código del margen está girado: mezclado con el texto lo ensucia.
            pages = [
                page.filter(lambda item: item.get("upright", True)).extract_text() or ""
                for page in pdf.pages
            ]
    except Exception as exc:  # pdfminer lanza excepciones muy variadas con archivos dañados
        raise StructureChangedError(f"PDF ilegible: {exc!r}") from exc
    lines = (line.strip() for page in pages for line in page.splitlines())
    text = "\n".join(line for line in lines if line and not any(p.search(line) for p in skip))
    if not text:
        raise StructureChangedError("El PDF no contiene texto")
    return _HYPHENATED.sub(r"\1", text)
