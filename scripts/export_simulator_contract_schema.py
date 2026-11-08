"""Write the canonical simulator JSON Schema artifact deterministically."""

import json
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SIMULATOR_SOURCE = REPOSITORY_ROOT / "services" / "simulator" / "src"
OUTPUT_PATH = REPOSITORY_ROOT / "packages" / "shared-contracts" / "simulator-api-v1.schema.json"

sys.path.insert(0, str(SIMULATOR_SOURCE))

from simulator.contract_export import build_public_api_contract_schema  # noqa: E402


def main() -> None:
    """Write sorted, newline-terminated JSON so CI can detect schema drift."""
    rendered = (
        json.dumps(build_public_api_contract_schema(), indent=2, sort_keys=True, ensure_ascii=False)
        + "\n"
    )
    temporary_path = OUTPUT_PATH.with_suffix(".schema.tmp")
    try:
        temporary_path.write_text(rendered, encoding="utf-8", newline="\n")
        temporary_path.replace(OUTPUT_PATH)
    finally:
        temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
