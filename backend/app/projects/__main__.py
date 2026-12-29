"""Agrupa por proyecto las publicaciones ya clasificadas (el worker lo hace solo).

python -m app.projects            # añade lo nuevo
python -m app.projects --rebuild  # empieza de cero (cambian los identificadores)
"""

import argparse
import sys

from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.db import get_engine
from app.logging_config import configure_logging
from app.projects.service import run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.projects")
    parser.add_argument("--rebuild", action="store_true", help="borra los proyectos y reagrupa")
    args = parser.parse_args(argv)

    configure_logging(get_settings().log_level)
    summary = run(sessionmaker(bind=get_engine(), expire_on_commit=False), rebuild=args.rebuild)
    print(
        f"Proyectos nuevos: {summary.created} · publicaciones añadidas a proyectos existentes: "
        f"{summary.linked} · sin identificar: {summary.unidentified}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
