"""Exporta el esquema OpenAPI (para generar los tipos TypeScript del frontend).

python -m app.openapi > ../frontend/openapi.json
"""

import json
import sys

from app.main import app

if __name__ == "__main__":
    json.dump(app.openapi(), sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
