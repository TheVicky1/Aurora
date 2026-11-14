"""Export the canonical M4 boundary without private payloads or kernel access."""

import json
from pathlib import Path

from simulator.mission_design.contracts import MissionConfiguration, MissionDesignAnalysisResult


def contract_catalog():
    request = MissionConfiguration.model_json_schema()
    response = MissionDesignAnalysisResult.model_json_schema()
    definitions = {**request.pop("$defs"), **response.pop("$defs")}
    return {
        "title": "MissionDesignContractCatalog",
        "type": "object",
        "properties": {"request": request, "response": response},
        "required": ["request", "response"],
        "additionalProperties": False,
        "$defs": definitions,
    }


if __name__ == "__main__":
    destination = (
        Path(__file__).resolve().parents[3] / "packages/shared-contracts/mission-design.schema.json"
    )
    destination.write_text(json.dumps(contract_catalog(), indent=2) + "\n")
