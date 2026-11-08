"""Validate blocked reference bookkeeping, never run or skip-as-pass scientific cases."""

import json
import os
from pathlib import Path

import pytest

from simulator.ephemeris.reference_evidence import assess_reference_case, parse_reference_catalog
from simulator.ephemeris.runtime import KernelTimeError, _UnavailableBackend

CASES = json.loads((Path(__file__).parent / "fixtures/time_reference_cases.json").read_text())


def test_reference_gate_is_explicitly_closed_and_no_tolerance_is_frozen():
    """Keep reference execution, checksums and tolerances explicitly blocked."""
    assert CASES["scientific_execution_authorized"] is False
    assert CASES["scope"] == "pending_reference_metadata_only"
    assert [c["case_id"] for c in CASES["cases"]] == ["R1", "R2", "R3", "R4", "R5", "R6", "R7"]
    for case in CASES["cases"]:
        assert case["status"] == "blocked"
        assert case["approved_absolute_tolerance_seconds"] is None
        assert case["approved_kernel_sha256"] is None
        assert case["observed_et_seconds"] is None
        assert case["reason"]
    catalog = parse_reference_catalog(json.dumps(CASES).encode())
    for case in catalog.cases:
        assessment = assess_reference_case(case)
        assert assessment.assessment_status == "blocked"
        assert assessment.scientific_execution_status == "not_executed"
        assert assessment.actual_repetitions == 0


def test_published_example_is_reference_metadata_not_an_execution_result():
    """Separate the published reference from unexecuted observed results."""
    case = CASES["cases"][0]
    assert case["published_expected_et_seconds"] == 553333629.183727
    assert case["published_decimal_places"] == 6
    assert case["candidate_lsk_version"] == "naif0012.tls"
    assert case["source_url"].startswith("https://naif.jpl.nasa.gov/")
    assert case["observed_et_seconds"] is None
    for unresolved in CASES["cases"][1:]:
        assert unresolved["published_expected_et_seconds"] is None


@pytest.mark.parametrize("case", CASES["cases"], ids=lambda c: c["case_id"])
def test_scientific_execution_is_controlled_unavailable_for_every_pending_case(case):
    """Reject scientific execution for every pending reference case."""
    with pytest.raises(KernelTimeError) as caught:
        _UnavailableBackend().convert(case["input_utc"][0])
    assert caught.value.code == (
        "scientific_evidence_unavailable" if os.name == "posix" else "runtime_unavailable"
    )
