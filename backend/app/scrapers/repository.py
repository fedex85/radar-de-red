"""Acceso a datos de los scrapers: fuentes y publicaciones."""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Bulletin, Source
from app.scrapers.base import BulletinRecord, Scraper


@dataclass(frozen=True)
class SaveStats:
    new: int
    updated: int
    unchanged: int


def ensure_source(session: Session, scraper: Scraper[Any]) -> Source:
    source = session.scalar(select(Source).where(Source.code == scraper.code))
    if source is None:
        source = Source(
            code=scraper.code,
            name=scraper.name,
            base_url=scraper.base_url,
            scraper_type=scraper.scraper_type.value,
        )
        session.add(source)
        session.flush()
    return source


def save_bulletins(
    session: Session, source: Source, records: list[BulletinRecord], run_id: int
) -> SaveStats:
    """Inserta las publicaciones nuevas y actualiza las que han cambiado de contenido.

    Idempotente: volver a guardar lo mismo no crea duplicados (UNIQUE source_id + external_id).
    """
    if not records:
        return SaveStats(new=0, updated=0, unchanged=0)

    rows = session.execute(
        select(Bulletin.external_id, Bulletin.content_hash).where(
            Bulletin.source_id == source.id,
            Bulletin.external_id.in_([record.external_id for record in records]),
        )
    )
    # Ojo: dict(rows) no sirve, porque Result tiene .keys() y dict() lo trata como un mapping.
    existing = {external_id: stored_hash for external_id, stored_hash in rows}

    new = updated = unchanged = 0
    for record in records:
        values = {
            "source_id": source.id,
            "external_id": record.external_id,
            "published_on": record.published_on,
            "section": record.section,
            "department": record.department,
            "epigraph": record.epigraph,
            "title": record.title,
            "url": record.url,
            "url_pdf": record.url_pdf,
            "text": record.text,
            "content_hash": record.content_hash,
        }
        previous_hash = existing.get(record.external_id)
        if previous_hash is None:
            statement = (
                insert(Bulletin)
                .values(**values, first_run_id=run_id)
                .on_conflict_do_nothing(constraint="uq_bulletins_source_external_id")
                .returning(Bulletin.id)
            )
            if session.execute(statement).scalar_one_or_none() is not None:
                new += 1
        elif previous_hash != record.content_hash and record.text is not None:
            # No pisamos un texto ya guardado con uno vacío por un fallo puntual de descarga.
            session.execute(
                update(Bulletin)
                .where(
                    Bulletin.source_id == source.id,
                    Bulletin.external_id == record.external_id,
                )
                .values(**values)
            )
            updated += 1
        else:
            unchanged += 1
    return SaveStats(new=new, updated=updated, unchanged=unchanged)
