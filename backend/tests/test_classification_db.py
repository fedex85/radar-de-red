"""Clasificación + base de datos real. Se ejecuta con RUN_INTEGRATION=1."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.classification.classifier import classify
from app.classification.llm import LLMUnavailableError
from app.classification.prompt import PROMPT_VERSION
from app.classification.repository import MAX_FAILURES, pending_bulletins, save_result
from app.classification.service import classify_pending as run_service
from app.config import Settings
from app.models import Bulletin, Classification
from app.scrapers.runner import run_scraper
from app.worker import missing_days
from tests.boe_fakes import ENERGY_IDS, FakeBoe
from tests.conftest import requires_db
from tests.llm_fakes import FakeLLM, valid_json

pytestmark = requires_db


def classify_pending(session_factory: sessionmaker[Session], llm: FakeLLM) -> int:
    with session_factory() as session:
        bulletins = pending_bulletins(
            session, prompt_version=PROMPT_VERSION, model=llm.model, limit=50
        )
        for bulletin in bulletins:
            result = classify(bulletin, llm, max_input_chars=6000, review_threshold=0.9)
            save_result(session, result)
        session.commit()
    return len(bulletins)


def test_classifies_pending_and_skips_them_next_time(
    session_factory: sessionmaker[Session],
) -> None:
    run_scraper(FakeBoe().scraper(), session_factory, date(2026, 12, 22))

    assert classify_pending(session_factory, FakeLLM()) == len(ENERGY_IDS)
    assert classify_pending(session_factory, FakeLLM()) == 0

    with session_factory() as session:
        rows = list(session.scalars(select(Classification)))
    assert {row.status for row in rows} == {"ok"}
    first = rows[0]
    assert first.prompt_version == PROMPT_VERSION
    assert first.model == "fake-model-1"
    assert first.entities and first.entities["provincia"] == "Badajoz"
    assert first.calibrated_confidence is None
    assert len(first.input_hash) == 64


def test_failed_classifications_are_retried_on_the_next_run(
    session_factory: sessionmaker[Session],
) -> None:
    run_scraper(FakeBoe().scraper(), session_factory, date(2026, 12, 22))
    always_bad = FakeLLM(*["no json"] * 3 * len(ENERGY_IDS))

    classify_pending(session_factory, always_bad)
    retried = classify_pending(session_factory, FakeLLM())

    assert retried == len(ENERGY_IDS)
    with session_factory() as session:
        statuses = [row.status for row in session.scalars(select(Classification))]
    assert statuses.count("failed") == len(ENERGY_IDS)
    assert statuses.count("ok") == len(ENERGY_IDS)


def test_new_model_or_prompt_reclassifies(session_factory: sessionmaker[Session]) -> None:
    run_scraper(FakeBoe().scraper(), session_factory, date(2026, 12, 22))
    classify_pending(session_factory, FakeLLM())

    assert classify_pending(session_factory, FakeLLM(model="otro-modelo")) == len(ENERGY_IDS)


def test_low_confidence_is_stored_for_review(session_factory: sessionmaker[Session]) -> None:
    run_scraper(FakeBoe().scraper(), session_factory, date(2026, 12, 22))
    classify_pending(session_factory, FakeLLM(*[valid_json(confianza=0.5)] * len(ENERGY_IDS)))

    with session_factory() as session:
        flags = set(session.scalars(select(Classification.needs_review)))
    assert flags == {True}


def test_exhausted_quota_stops_and_leaves_the_rest_pending(
    session_factory: sessionmaker[Session],
) -> None:
    run_scraper(FakeBoe().scraper(), session_factory, date(2026, 12, 22))
    settings = Settings(_env_file=None)
    llm = FakeLLM(valid_json(), LLMUnavailableError("tokens per day", retryable=False))

    summary = run_service(session_factory, llm, settings, limit=50, sleep=lambda _: None)

    assert (summary.ok, summary.failed, summary.stopped_by) == (1, 0, "tokens per day")
    assert summary.remaining == len(ENERGY_IDS) - 1
    assert len(llm.calls) == 2  # no insiste con las demás
    with session_factory() as session:
        assert len(list(session.scalars(select(Classification)))) == 1  # ni guarda fallos
    # La siguiente pasada retoma justo lo que faltaba.
    later = run_service(session_factory, FakeLLM(), settings, limit=50, sleep=lambda _: None)
    assert later.ok == len(ENERGY_IDS) - 1


def test_gives_up_on_a_publication_until_its_text_changes(
    session_factory: sessionmaker[Session],
) -> None:
    run_scraper(FakeBoe().scraper(), session_factory, date(2026, 12, 22))
    for _ in range(MAX_FAILURES):
        always_bad = FakeLLM(*["no json"] * 3 * len(ENERGY_IDS))
        assert classify_pending(session_factory, always_bad) == len(ENERGY_IDS)
    assert classify_pending(session_factory, FakeLLM()) == 0

    with session_factory() as session:
        bulletin = session.scalars(select(Bulletin).limit(1)).one()
        bulletin.text = "Texto corregido"
        session.commit()

    assert classify_pending(session_factory, FakeLLM()) == 1


def test_text_that_arrives_late_is_classified_again(
    session_factory: sessionmaker[Session],
) -> None:
    day = date(2026, 12, 22)
    broken = FakeBoe(failing_docs=frozenset({"BOE-B-2026-42035"}))
    run_scraper(broken.scraper(), session_factory, day)
    classify_pending(session_factory, FakeLLM())
    with session_factory() as session:
        assert missing_days(session, "boe", day, 0) == [day]  # le falta un texto

    run_scraper(FakeBoe().scraper(), session_factory, day)

    with session_factory() as session:
        assert missing_days(session, "boe", day, 0) == []
    assert classify_pending(session_factory, FakeLLM()) == 1
