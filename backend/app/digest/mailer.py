"""Envío por SMTP con la biblioteca estándar."""

import logging
import smtplib
import ssl
from collections.abc import Callable
from email.message import EmailMessage

from app.config import Settings
from app.digest.render import RenderedDigest

logger = logging.getLogger(__name__)
TIMEOUT_S = 30


class DigestConfigError(Exception):
    """Falta configuración para enviar el resumen."""


def check_config(settings: Settings) -> None:
    missing = [
        name.upper()
        for name in ("smtp_host", "digest_from", "digest_recipients")
        if not getattr(settings, name)
    ]
    if missing:
        raise DigestConfigError(f"Falta {', '.join(missing)} en .env")


def _connect(settings: Settings) -> smtplib.SMTP:
    host, port = settings.smtp_host or "", settings.smtp_port
    context = ssl.create_default_context()
    if settings.smtp_security == "ssl":
        return smtplib.SMTP_SSL(host, port, timeout=TIMEOUT_S, context=context)
    server = smtplib.SMTP(host, port, timeout=TIMEOUT_S)
    if settings.smtp_security == "starttls":
        server.starttls(context=context)
    return server


def send_digest(
    settings: Settings,
    digest: RenderedDigest,
    *,
    connect: Callable[[Settings], smtplib.SMTP] = _connect,
) -> int:
    """Un correo por destinatario, para no enseñar las direcciones de los demás.

    Devuelve cuántos se enviaron. Solo lanza una excepción si no se pudo enviar ninguno.
    """
    check_config(settings)
    sent = 0
    error: Exception | None = None
    with connect(settings) as server:
        if settings.smtp_user:
            password = settings.smtp_password.get_secret_value() if settings.smtp_password else ""
            server.login(settings.smtp_user, password)
        for number, recipient in enumerate(settings.digest_recipient_list, start=1):
            message = EmailMessage()
            message["Subject"] = digest.subject
            message["From"] = settings.digest_from
            message["To"] = recipient
            message.set_content(digest.text)
            message.add_alternative(digest.html, subtype="html")
            try:
                server.send_message(message)
                sent += 1
            except smtplib.SMTPException as exc:
                error = exc
                # Sin la dirección: los registros no deben guardar datos personales.
                logger.warning(
                    "digest.recipient_failed",
                    extra={"recipient_number": number, "error": type(exc).__name__},
                )
    if sent == 0 and error:
        raise error
    return sent
