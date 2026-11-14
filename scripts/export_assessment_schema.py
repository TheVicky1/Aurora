"""Export the canonical G6 assessment domain and HTTP contracts."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "simulator" / "src"))


def main() -> None:
    from simulator.assessment.contract_export import build_assessment_schema

    destination = ROOT / "packages/shared-contracts/assessment-v1.schema.json"
    destination.write_text(
        json.dumps(build_assessment_schema(), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
