"""Resumen por correo. Los que tocan la base de datos se ejecutan con RUN_INTEGRATION=1."""

import smtplib
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from email.message import EmailMessage
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.digest.build import CapacityChange, DigestContent, ProjectNews
from app.digest.mailer import DigestConfigError, send_digest
from app.digest.render import MAX_ROWS, RenderedDigest, render_digest
from app.digest.service import prepare, send
from app.models import CapacitySnapshot, Digest
from app.projects.service import run as link_projects
from app.scrapers.runner import run_scraper
from app.worker import Worker, build_scheduler
from tests.conftest import requires_db
from tests.ide_fakes import FakeIde
from tests.test_projects_db import Boletin

NOW = datetime(2026, 12, 29, 8, 30, tzinfo=UTC)
HEZE = ProjectNews(
    name="Heze",
    promoter="Promotora Ejemplo, S.L.",
    technology="fotovoltaica",
    megawatts=42.48,
    place="Fraga, Huesca",
    stage="informacion_publica",
    published_on=date(2026, 12, 28),
    source="boe",
    url="https://www.boe.es/x",
    needs_review=False,
)


def settings(**overrides: Any) -> Settings:
    values = {
        "smtp_host": "smtp.test",
        "digest_from": "Radar de Red <radar@example.test>",
        "digest_recipients": "ana@example.test, luis@example.test",
        **overrides,
    }
    return Settings(_env_file=None, **values)


def content(**overrides: Any) -> DigestContent:
    return DigestContent(NOW - timedelta(days=1), NOW, **overrides)


class FakeSmtp:
    def __init__(self, failing: frozenset[str] = frozenset()) -> None:
        self.failing = failing
        self.messages: list[EmailMessage] = []
        self.credentials: tuple[str, str] | None = None

    def __enter__(self) -> "FakeSmtp":
        return self

    def __exit__(self, *_: object) -> None: ...

    def login(self, user: str, password: str) -> None:
        self.credentials = (user, password)

    def send_message(self, message: EmailMessage) -> None:
        if message["To"] in self.failing:
            raise smtplib.SMTPRecipientsRefused({})
        self.messages.append(message)


def test_subject_and_sections() -> None:
    change = CapacityChange("Langreo, Asturias", "3844", 0, 12.5, date(2026, 12, 3))
    full = replace(change, before_mw=1240, after_mw=0)
    result = render_digest(
        content(new_projects=[HEZE], released=[change], exhausted=[full]),
        panel_url="https://radar.test",
    )

    assert result.subject == "Radar de Red: 1 proyecto nuevo, 2 cambios de capacidad"
    assert "Del 28 dic 2026 al 29 dic 2026" in result.text
    assert "- Heze, 42,5 MW" in result.text
    assert "Información pública, BOE del 28 dic 2026" in result.text
    assert "Langreo, Asturias: 12,5 MW disponibles (antes, ninguno)" in result.text
    assert "sin capacidad (antes, 1.240 MW)" in result.text
    assert "Trámites que avanzan" not in result.html  # sección vacía
    assert 'href="https://radar.test"' in result.html


def test_external_text_is_escaped_and_only_https_is_linked() -> None:
    hostile = replace(HEZE, name="<script>alert(1)</script>", url="javascript:alert(1)")

    html = render_digest(content(new_projects=[hostile])).html

    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "javascript:" not in html


def test_long_sections_are_cut() -> None:
    result = render_digest(content(new_projects=[HEZE] * (MAX_ROWS + 3)))

    assert result.text.count("- Heze") == MAX_ROWS
    assert "Y 3 más en el panel." in result.text
    assert "Y 3 más en el panel." in result.html


def test_each_recipient_gets_a_separate_message() -> None:
    server = FakeSmtp()
    config = settings(smtp_user="radar", smtp_password="secreta")  # noqa: S106

    sent = send_digest(
        config,
        RenderedDigest("Asunto", "texto", "<p>html</p>"),
        connect=lambda _: server,  # type: ignore[arg-type,return-value]
    )

    assert sent == 2
    assert [m["To"] for m in server.messages] == ["ana@example.test", "luis@example.test"]
    assert server.messages[0].get_content_type() == "multipart/alternative"
    assert server.credentials == ("radar", "secreta")


def test_one_bad_address_does_not_stop_the_rest() -> None:
    digest = RenderedDigest("Asunto", "texto", "<p>html</p>")
    one = FakeSmtp(frozenset({"ana@example.test"}))
    everyone = FakeSmtp(frozenset({"ana@example.test", "luis@example.test"}))

    assert send_digest(settings(), digest, connect=lambda _: one) == 1  # type: ignore[arg-type,return-value]
    with pytest.raises(smtplib.SMTPException):
        send_digest(settings(), digest, connect=lambda _: everyone)  # type: ignore[arg-type,return-value]


def test_disabled_without_configuration() -> None:
    off = settings(digest_recipients="")

    assert not off.digest_enabled
    with pytest.raises(DigestConfigError, match="DIGEST_RECIPIENTS"):
        send_digest(off, RenderedDigest("a", "b", "c"))
    with pytest.raises(ValidationError, match="nuclear"):
        settings(digest_technologies="eolica,nuclear")


def test_worker_only_schedules_it_when_configured() -> None:
    def jobs(config: Settings) -> dict[str, Any]:
        scheduler = build_scheduler(Worker(config, sessionmaker()))
        return {job.id: job for job in scheduler.get_jobs()}

    assert "digest" not in jobs(settings(smtp_host=None))
    assert "digest" in jobs(settings())


@requires_db
def test_sends_news_once_and_then_only_what_is_new(
    session_factory: sessionmaker[Session],
) -> None:
    boletin = Boletin(session_factory)
    delivered: list[RenderedDigest] = []

    def deliver(_: Settings, digest: RenderedDigest) -> int:
        delivered.append(digest)
        return 2

    def send_now() -> int:
        return send(session_factory, settings(), now=datetime.now(UTC), deliver=deliver)

    assert send_now() == 0  # sin novedades no se manda nada
    boletin.publish('Parque "Heze". Expte. PFot-588.', date(2026, 12, 28))
    link_projects(session_factory)
    assert send_now() == 2
    assert send_now() == 0
    # El mismo proyecto avanza: ya no es nuevo.
    boletin.publish("Expte. PFot-588", date(2026, 12, 29), category="autorizacion_construccion")
    link_projects(session_factory)
    assert send_now() == 2
    # Reagrupar desde cero no convierte lo antiguo en novedad.
    link_projects(session_factory, rebuild=True)
    assert send_now() == 0

    assert [d.subject for d in delivered] == [
        "Radar de Red: 1 proyecto nuevo",
        "Radar de Red: 1 trámite",
    ]
    assert "Autorización de construcción" in delivered[1].text


@requires_db
def test_failed_delivery_is_not_recorded(session_factory: sessionmaker[Session]) -> None:
    Boletin(session_factory).publish('Parque "Heze"', date(2026, 12, 28))
    link_projects(session_factory)

    def fail(*_: object) -> int:
        raise smtplib.SMTPServerDisconnected

    with pytest.raises(smtplib.SMTPException):
        send(session_factory, settings(), deliver=fail)

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Digest)) == 0
        found, _ = prepare(session, settings())
    assert len(found.new_projects) == 1


@requires_db
@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({"digest_provinces": "huesca, León"}, 1),
        ({"digest_provinces": "Asturias"}, 0),
        ({"digest_technologies": "eolica"}, 0),
    ],
)
def test_filters(
    session_factory: sessionmaker[Session], filters: dict[str, str], expected: int
) -> None:
    Boletin(session_factory).publish('Parque "Heze"', date(2026, 12, 28))
    link_projects(session_factory)

    with session_factory() as session:
        found, _ = prepare(session, settings(**filters))

    assert len(found.new_projects) == expected


@requires_db
def test_capacity_changes_between_publications(session_factory: sessionmaker[Session]) -> None:
    run_scraper(FakeIde().scraper(), session_factory, date(2026, 10, 1))
    with session_factory() as session:
        first, _ = prepare(session, settings())
    assert first.is_empty  # sin una publicación anterior no hay nada que comparar

    # La subestación de Ali tiene capacidad en diciembre: se simula que antes no la tenía.
    with session_factory() as session:
        session.execute(update(CapacitySnapshot).values(available_mw=0))
        session.commit()
    run_scraper(FakeIde().scraper(), session_factory, date(2026, 12, 28))
    with session_factory() as session:
        found, rendered = prepare(session, settings())

    released = {change.code: change for change in found.released}
    assert released["3017"].before_mw == 0 < released["3017"].after_mw
    assert not found.exhausted
    assert "recuperan capacidad" in rendered.html
