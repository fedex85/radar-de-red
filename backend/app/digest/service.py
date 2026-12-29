"""Construye el resumen, lo envía y anota hasta dónde llegó."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.digest.build import DigestContent, build_digest, period_start
from app.digest.mailer import check_config, send_digest
from app.digest.render import RenderedDigest, render_digest
from app.models import Digest

logger = logging.getLogger(__name__)


def prepare(
    session: Session, settings: Settings, *, days: int | None = None, now: datetime | None = None
) -> tuple[DigestContent, RenderedDigest]:
    until = now or datetime.now(UTC)
    since = until - timedelta(days=days) if days else period_start(session, until)
    content = build_digest(session, settings, since=since, until=until)
    return content, render_digest(content, panel_url=settings.panel_url)


def send(
    session_factory: sessionmaker[Session],
    settings: Settings,
    *,
    days: int | None = None,
    now: datetime | None = None,
    deliver: Callable[[Settings, RenderedDigest], int] = send_digest,
) -> int:
    """Envía las novedades. Sin novedades no se manda nada. Devuelve los correos enviados."""
    check_config(settings)
    with session_factory() as session:
        content, rendered = prepare(session, settings, days=days, now=now)
        if content.is_empty:
            logger.info("digest.nothing_new")
            return 0
        sent = deliver(settings, rendered)
        # Si el envío falla no se anota, y la próxima vez se incluye lo mismo.
        session.add(Digest(covers_since=content.since, covers_until=content.until, sent=sent))
        session.commit()
    logger.info(
        "digest.sent",
        extra={
            "sent": sent,
            "new_projects": len(content.new_projects),
            "progress": len(content.progress),
            "capacity_changes": len(content.released) + len(content.exhausted),
        },
    )
    return sent
