"""Cross-language schema/fixture parity; not independent scientific validation."""

import json
from pathlib import Path

from simulator.assessment.contract_export import build_assessment_schema
from simulator.assessment.contracts import CandidateAssessmentResult

from .g6_domain_fixtures import assessment_domain_fixtures
from .g6_http_fixtures import assessment_http_fixtures

ROOT = Path(__file__).resolve().parents[3]


def test_assessment_schema_matches_canonical_models():
    schema = ROOT / "packages/shared-contracts/assessment-v1.schema.json"
    assert json.loads(schema.read_text()) == build_assessment_schema()


def test_typescript_fixture_matches_existing_python_engines():
    fixture = ROOT / "apps/web/src/lib/explorer/fixtures/synthetic-g6-domain.json"
    data = json.loads(fixture.read_text())
    assert data == assessment_domain_fixtures()
    for payload in data["results"].values():
        result = CandidateAssessmentResult.model_validate_json(json.dumps(payload))
        assert result.provenance.candidate_id == data["candidate"]["candidate_id"]
    assert data["results"]["suitable"]["suitability_score"] is not None
    assert data["results"]["warning"]["suitability_score"] is not None
    assert data["results"]["warning"]["outcome"] == "CONDITIONALLY_SUITABLE"
    assert data["results"]["failed"]["suitability_score"] is None
    assert data["results"]["unknown"]["suitability_score"] is None


def test_typescript_http_fixture_matches_fastapi():
    fixture = ROOT / "apps/web/src/lib/explorer/fixtures/synthetic-g6-http.json"
    assert json.loads(fixture.read_text()) == assessment_http_fixtures()
