import httpx
import pytest

from app.scrapers.http import PoliteClient, RobotsDisallowedError, UnsafeRedirectError

ROBOTS = "User-agent: *\nDisallow: /diario_boe/xml.php?\n"


class FakeTime:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def make_client(handler: httpx.MockTransport, fake: FakeTime, **kwargs: float) -> PoliteClient:
    return PoliteClient(
        user_agent="test",
        transport=handler,
        sleep=fake.sleep,
        clock=fake.clock,
        **kwargs,  # type: ignore[arg-type]
    )


def routes(responses: dict[str, list[httpx.Response]]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        return responses[request.url.path].pop(0)

    return httpx.MockTransport(handler)


def test_retries_with_backoff_on_503() -> None:
    fake = FakeTime()
    transport = routes({"/a": [httpx.Response(503), httpx.Response(503), httpx.Response(200)]})
    client = make_client(transport, fake, min_interval_s=0, backoff_base_s=1)

    response = client.get("https://boe.test/a")

    assert response.status_code == 200
    assert fake.sleeps == [1, 2]


def test_gives_up_after_max_retries() -> None:
    fake = FakeTime()
    transport = routes({"/a": [httpx.Response(500)] * 3})
    client = make_client(transport, fake, min_interval_s=0, max_retries=2)

    assert client.get("https://boe.test/a").status_code == 500


def test_404_is_returned_without_retrying() -> None:
    fake = FakeTime()
    client = make_client(routes({"/a": [httpx.Response(404)]}), fake, min_interval_s=0)

    assert client.get("https://boe.test/a").status_code == 404
    assert fake.sleeps == []


def test_respects_robots_txt() -> None:
    client = make_client(routes({}), FakeTime(), min_interval_s=0)

    with pytest.raises(RobotsDisallowedError):
        client.get("https://boe.test/diario_boe/xml.php?id=BOE-B-2026-1")
    assert client.is_allowed("https://boe.test/diario_boe/txt.php?id=BOE-B-2026-1")


def test_waits_between_requests_to_the_same_host() -> None:
    fake = FakeTime()
    transport = routes({"/a": [httpx.Response(200)], "/b": [httpx.Response(200)]})
    client = make_client(transport, fake, min_interval_s=1.5)

    client.get("https://boe.test/a")
    client.get("https://boe.test/b")

    # robots.txt → /a → /b, con 1,5 s entre cada petición.
    assert fake.sleeps == [1.5, 1.5]


def test_network_error_on_robots_is_not_reported_as_disallowed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sin red", request=request)

    client = make_client(httpx.MockTransport(handler), FakeTime(), min_interval_s=0)

    with pytest.raises(httpx.ConnectError):
        client.get("https://boe.test/a")


def test_robots_server_error_disallows_everything() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    client = make_client(httpx.MockTransport(handler), FakeTime(), min_interval_s=0)

    assert not client.is_allowed("https://boe.test/a")


def redirecting_to(target: str) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        if request.url.path == "/a":
            return httpx.Response(302, headers={"location": target})
        return httpx.Response(200, text="destino")

    return httpx.MockTransport(handler)


def test_follows_redirects_inside_the_same_site() -> None:
    client = make_client(redirecting_to("https://www.boe.test/b"), FakeTime(), min_interval_s=0)

    assert client.get("https://boe.test/a").text == "destino"


@pytest.mark.parametrize(
    "target",
    [
        "https://otro.example/b",
        "http://boe.test/b",  # sin cifrar
        "http://169.254.169.254/latest/meta-data",  # servicio interno de un proveedor de nube
        "http://localhost:5432/",
        "https://boe.test/a",  # en bucle
    ],
)
def test_blocks_unsafe_redirects(target: str) -> None:
    client = make_client(redirecting_to(target), FakeTime(), min_interval_s=0)

    with pytest.raises(UnsafeRedirectError):
        client.get("https://boe.test/a")


def test_robots_txt_also_applies_to_the_redirect_target() -> None:
    target = "https://boe.test/diario_boe/xml.php?id=1"
    client = make_client(redirecting_to(target), FakeTime(), min_interval_s=0)

    with pytest.raises(RobotsDisallowedError):
        client.get("https://boe.test/a")
