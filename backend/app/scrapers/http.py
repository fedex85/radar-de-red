"""Cliente HTTP "educado": reintentos con backoff, pausa entre peticiones y robots.txt."""

import logging
import time
from collections.abc import Callable
from urllib.parse import urlsplit

import httpx

from app.scrapers.robots import RobotsRules

logger = logging.getLogger(__name__)

RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


MAX_REDIRECTS = 5


class BlockedUrlError(Exception):
    """La URL no se descarga por una regla propia o del sitio."""


class RobotsDisallowedError(BlockedUrlError):
    """La URL está prohibida por el robots.txt del sitio."""


class UnsafeRedirectError(BlockedUrlError):
    """El sitio redirige fuera de su dominio o a una dirección sin https."""


def _site(host: str) -> str:
    """Dominio registrable aproximado: "www.boe.es" y "boe.es" son el mismo sitio."""
    return ".".join(host.lower().split(".")[-2:])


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
            follow_redirects=False,  # se siguen a mano, comprobando cada salto
            transport=transport,
        )
        self._user_agent = user_agent
        self._max_retries = max_retries
        self._min_interval_s = min_interval_s
        self._backoff_base_s = backoff_base_s
        self._sleep = sleep
        self._clock = clock
        self._last_request_at: dict[str, float] = {}
        self._robots: dict[str, RobotsRules] = {}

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
        for _ in range(MAX_REDIRECTS + 1):
            if not self.is_allowed(url):
                raise RobotsDisallowedError(url)
            response = self._get_with_retries(url, headers)
            if response.next_request is None:
                return response
            url = self._checked_redirect(url, str(response.next_request.url))
        raise UnsafeRedirectError(f"Demasiadas redirecciones: {url}")

    @staticmethod
    def _checked_redirect(origin: str, target: str) -> str:
        """Una web comprometida no debe poder llevarnos a un servicio interno."""
        start, end = urlsplit(origin), urlsplit(target)
        if end.scheme != "https" or _site(end.hostname or "") != _site(start.hostname or ""):
            raise UnsafeRedirectError(f"{origin} redirige a {target}")
        return target

    def _get_with_retries(self, url: str, headers: dict[str, str] | None) -> httpx.Response:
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
        rules = self._robots.get(origin)
        if rules is None:
            rules = self._load_robots(origin)
            self._robots[origin] = rules
        return rules.is_allowed(url)

    def _load_robots(self, origin: str) -> RobotsRules:
        robots_url = f"{origin}/robots.txt"
        self._wait_for_slot(robots_url)
        # Un fallo de red se propaga (y no se cachea): es un error de conexión, no un "prohibido".
        response = self._client.get(robots_url)
        if response.next_request is not None:
            target = self._checked_redirect(robots_url, str(response.next_request.url))
            response = self._client.get(target)
        if response.status_code == 200:
            text = response.text
        elif 400 <= response.status_code < 500:
            text = ""  # sin robots.txt: todo permitido (convención estándar)
        else:
            # 5xx: el sitio no puede decirnos qué está permitido, así que no rastreamos (RFC 9309).
            text = "User-agent: *\nDisallow: /"
        return RobotsRules(text, self._user_agent)

    def _wait_for_slot(self, url: str) -> None:
        host = urlsplit(url).netloc
        last = self._last_request_at.get(host)
        if last is not None:
            elapsed = self._clock() - last
            if elapsed < self._min_interval_s:
                self._sleep(self._min_interval_s - elapsed)
        self._last_request_at[host] = self._clock()
