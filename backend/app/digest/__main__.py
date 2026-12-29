"""Resumen de novedades por correo.

python -m app.digest                       # vista previa en la terminal, sin enviar nada
python -m app.digest --days 7              # vista previa de los últimos 7 días
python -m app.digest --html resumen.html   # guarda el correo para abrirlo en el navegador
python -m app.digest --send                # lo envía a DIGEST_RECIPIENTS
"""

import argparse
import smtplib
import sys
from pathlib import Path

from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.db import get_engine
from app.digest.mailer import DigestConfigError
from app.digest.service import prepare, send
from app.logging_config import configure_logging


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.digest")
    parser.add_argument("--days", type=int, choices=range(1, 32), metavar="1-31")
    parser.add_argument("--html", type=Path, help="guarda el correo en este archivo")
    parser.add_argument("--send", action="store_true", help="envía el correo")
    args = parser.parse_args(argv)

    settings = get_settings()
    configure_logging("WARNING")
    session_factory = sessionmaker(bind=get_engine(), expire_on_commit=False)

    if not args.send:
        with session_factory() as session:
            _, rendered = prepare(session, settings, days=args.days)
        if args.html:
            args.html.write_text(rendered.html, encoding="utf-8")
            print(f"Guardado en {args.html}")
        else:
            print(rendered.text)
        print("Vista previa: no se ha enviado nada. Usa --send para enviarlo.")
        return 0

    try:
        sent = send(session_factory, settings, days=args.days)
    except DigestConfigError as exc:
        print(exc, file=sys.stderr)
        return 2
    except (smtplib.SMTPException, OSError) as exc:
        print(f"No se pudo enviar: {exc}", file=sys.stderr)
        return 1
    print(f"Correos enviados: {sent}" if sent else "Sin novedades: no se ha enviado nada.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
