"""Write the backend OpenAPI schema to a file, without starting a server or touching the DB.

Run inside the backend image (see README, "API types"):
    docker compose run --rm --no-deps -T -e PYTHONPATH=/app \
      -v ./scripts:/scripts:ro -v ./frontend:/out migrate \
      python /scripts/export_openapi.py /out/openapi.json
"""

import json
import sys
from pathlib import Path

from app.main import create_app


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: export_openapi.py <output.json>")
    schema = create_app().openapi()
    Path(sys.argv[1]).write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
