import pytest

from app.scrapers.bopa import PDF_URL, summary_url
from app.scrapers.robots import RobotsRules
from tests.bopa_fakes import ROBOTS_SEDE, ROBOTS_WWW
from tests.test_bopa_scraper import DAY

SEDE = "https://miprincipado.asturias.es"


@pytest.mark.parametrize(
    ("url", "allowed"),
    [
        (summary_url(DAY), True),
        (f"{SEDE}/bopa/2026/12/17/2026-10086.pdf", False),  # comodín y fin de línea
        (f"{SEDE}/bopa/2026/12/17/2026-10086.pdf?x=1", True),
        (
            f"{SEDE}/bopa/disposiciones?p_p_id=pa_sede_bopa_web_portlet_SedeBopaDispositionWeb&a=1",
            False,
        ),
        (f"{SEDE}/buscador", True),
        (f"{SEDE}/buscador?q=x", False),
    ],
)
def test_wildcards_and_blank_lines(url: str, allowed: bool) -> None:
    assert RobotsRules(ROBOTS_SEDE, "RadarDeRed/0.1").is_allowed(url) is allowed


def test_only_specific_files_are_blocked_in_www() -> None:
    rules = RobotsRules(ROBOTS_WWW, "RadarDeRed/0.1")

    assert rules.is_allowed(PDF_URL.format(day=DAY, code="2026-10086"))
    assert not rules.is_allowed("https://www.asturias.es/bopa/2011/05/23/2011-10276.pdf")


def test_own_group_replaces_the_general_one_and_longest_rule_wins() -> None:
    text = (
        "User-agent: otro\nUser-agent: RadarDeRed\nDisallow: /a\nAllow: /a/publico\n"
        "\nUser-agent: *\nDisallow: /\n"
    )
    rules = RobotsRules(text, "RadarDeRed/0.1 (contacto)")

    assert rules.is_allowed("https://x.test/b")
    assert not rules.is_allowed("https://x.test/a/privado")
    assert rules.is_allowed("https://x.test/a/publico/1")
    assert not RobotsRules(text, "Desconocido").is_allowed("https://x.test/b")
