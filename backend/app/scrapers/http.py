"""Cliente HTTP "educado": reintentos con backoff, pausa entre peticiones y robots.txt."""

import logging
import time
from collections.abc import Callable
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

logger = logging.getLogger(__name__)

RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


class RobotsDisallowedError(Exception):
    """La URL está prohibida por el robots.txt del sitio."""


class PoliteClient:
    def __init__(
        self,
        *,
        user_agent: str,
        timeout_s: float = 20.0,
        max_retries: int = 3,
        min_interval_s: float = 1.0,
        backoff_base_s: float = 1.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = httpx.Client(
            headers={"User-Agent": user_agent},
            timeout=timeout_s,
            follow_redirects=True,
            transport=transport,
        )
        self._user_agent = user_agent
        self._max_retries = max_retries
        self._min_interval_s = min_interval_s
        self._backoff_base_s = backoff_base_s
        self._sleep = sleep
        self._clock = clock
        self._last_request_at: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser] = {}

    def __enter__(self) -> "PoliteClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def get(self, url: str, *, headers: dict[str, str] | None = None) -> httpx.Response:
        """GET con robots.txt, rate limiting por host y reintentos.

        Devuelve la respuesta tal cual para cualquier código no reintentable (incluido 404):
        decidir qué significa es cosa del scraper.
        """
        if not self.is_allowed(url):
            raise RobotsDisallowedError(url)

        attempt = 0
        while True:
            self._wait_for_slot(url)
            try:
                response = self._client.get(url, headers=headers)
            except httpx.TransportError as exc:
                if attempt >= self._max_retries:
                    raise
                logger.warning("http.transport_error", extra={"url": url, "error": repr(exc)})
            else:
                if response.status_code not in RETRYABLE_STATUS or attempt >= self._max_retries:
                    return response
                logger.warning(
                    "http.retryable_status", extra={"url": url, "status": response.status_code}
                )
            attempt += 1
            self._sleep(self._backoff_base_s * 2 ** (attempt - 1))

    def is_allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        parser = self._robots.get(origin)
        if parser is None:
            parser = self._load_robots(origin)
            self._robots[origin] = parser
        return parser.can_fetch(self._user_agent, url)

    def _load_robots(self, origin: str) -> RobotFileParser:
        parser = RobotFileParser()
        robots_url = f"{origin}/robots.txt"
        self._wait_for_slot(robots_url)
        # Un fallo de red se propaga (y no se cachea): es un error de conexión, no un "prohibido".
        response = self._client.get(robots_url)
        if response.status_code == 200:
            parser.parse(response.text.splitlines())
        elif 400 <= response.status_code < 500:
            parser.parse([])  # sin robots.txt: todo permitido (convención estándar)
        else:
            # 5xx: el sitio no puede decirnos qué está permitido, así que no rastreamos (RFC 9309).
            parser.parse(["User-agent: *", "Disallow: /"])
        return parser

    def _wait_for_slot(self, url: str) -> None:
        host = urlsplit(url).netloc
        last = self._last_request_at.get(host)
        if last is not None:
            elapsed = self._clock() - last
            if elapsed < self._min_interval_s:
                self._sleep(self._min_interval_s - elapsed)
        self._last_request_at[host] = self._clock()
