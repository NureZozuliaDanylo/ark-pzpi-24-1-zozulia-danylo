"""Save the OpenAPI specification of the API to a JSON file.

Usage:  python -m scripts.export_openapi docs/openapi.json
"""

import json
import sys
from pathlib import Path

from app.main import create_app


def main() -> None:
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/openapi.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    spec = create_app(init_database=False).openapi()
    target.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OpenAPI specification saved to {target}")


if __name__ == "__main__":
    main()
