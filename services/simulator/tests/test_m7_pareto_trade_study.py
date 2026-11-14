"""Project Aurora Gate M7: Multi-Candidate Pareto Trade Study & Decision Package Tests.

Verifies:
1. Pareto dominance mathematical logic.
2. Goldberg's fast non-dominated sorting across multi-tier fronts.
3. Multi-criteria utility scoring under diverse stakeholder postures.
4. Pairwise delta trade matrix computation relative to reference baseline.
5. Posture sensitivity analysis and ranking stability.
6. Publication-grade JSON and Markdown trade study dossier exports.
7. FastAPI endpoints and Gate M6 fail-closed egress governance headers.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from simulator.api.main import app
from simulator.mission_simulation.contracts import LunarSurfaceCoordinate
from simulator.mission_simulation.trade_study import (
    CandidateTradeInput,
    StakeholderPosture,
    TradeCriterion,
    TradeStudyExporter,
    TradeStudyService,
)


@pytest.fixture
def candidate_set() -> list[CandidateTradeInput]:
    """Realistic lunar south pole landing candidate test set."""
    return [
        CandidateTradeInput(
            candidate_id="CANDIDATE_SHACKLETON_PEAK_A",
            candidate_name="Shackleton Rim Peak A",
            coordinates=LunarSurfaceCoordinate(
                latitude_deg=-89.54, longitude_deg=129.78, elevation_m=1180.0
            ),
            landing_safety_score=78.5,
            mobility_efficiency_score=82.0,
            energy_survival_score=88.0,
            science_return_score=94.0,
            key_advantages=("High peak sunlight (>88%)", "Direct proximity to 4.2 km deep PSR"),
            key_risks=("Steep inner crater rim slope (14°)",),
        ),
        CandidateTradeInput(
            candidate_id="CANDIDATE_MALAPERT_PLATEAU_C",
            candidate_name="Malapert Mountain Plateau C",
            coordinates=LunarSurfaceCoordinate(
                latitude_deg=-85.99, longitude_deg=2.93, elevation_m=5040.0
            ),
            landing_safety_score=95.0,
            mobility_efficiency_score=85.0,
            energy_survival_score=92.0,
            science_return_score=62.0,
            key_advantages=(
                "Ultra-flat terrain (3.2° slope)",
                "Continuous Direct-to-Earth line of sight",
            ),
            key_risks=("Distant from deep PSR volatile traps (>15 km)",),
        ),
        CandidateTradeInput(
            candidate_id="CANDIDATE_HAWORTH_DEEP_PSR_D",
            candidate_name="Haworth Crater Cold-Trap D",
            coordinates=LunarSurfaceCoordinate(
                latitude_deg=-87.40, longitude_deg=-5.10, elevation_m=-3820.0
            ),
            landing_safety_score=60.0,
            mobility_efficiency_score=50.0,
            energy_survival_score=40.0,
            science_return_score=98.0,
            key_advantages=("Direct volatile ice core sampling in permanent shadow",),
            key_risks=("Zero direct sunlight", "Extreme battery depletion risk"),
        ),
        CandidateTradeInput(
            candidate_id="CANDIDATE_AMUNDSEN_TERRACE_E",
            candidate_name="Amundsen Crater Terrace E",
            coordinates=LunarSurfaceCoordinate(
                latitude_deg=-84.50, longitude_deg=85.60, elevation_m=-1200.0
            ),
            landing_safety_score=84.0,
            mobility_efficiency_score=76.0,
            energy_survival_score=75.0,
            science_return_score=79.0,
            key_advantages=("Moderate slopes", "Geologically diverse stratigraphy"),
            key_risks=("Periodic Earth line-of-sight occultation",),
        ),
    ]


def test_pareto_dominance_logic():
    """Verify Pareto dominance logic."""
    cand_superior = CandidateTradeInput(
        candidate_id="A",
        candidate_name="Site A",
        coordinates=LunarSurfaceCoordinate(latitude_deg=-89.0, longitude_deg=0.0),
        landing_safety_score=90.0,
        mobility_efficiency_score=90.0,
        energy_survival_score=90.0,
        science_return_score=90.0,
    )
    cand_inferior = CandidateTradeInput(
        candidate_id="B",
        candidate_name="Site B",
        coordinates=LunarSurfaceCoordinate(latitude_deg=-89.0, longitude_deg=0.0),
        landing_safety_score=80.0,
        mobility_efficiency_score=80.0,
        energy_survival_score=80.0,
        science_return_score=80.0,
    )
    cand_tradeoff = CandidateTradeInput(
        candidate_id="C",
        candidate_name="Site C",
        coordinates=LunarSurfaceCoordinate(latitude_deg=-89.0, longitude_deg=0.0),
        landing_safety_score=95.0,
        mobility_efficiency_score=70.0,
        energy_survival_score=90.0,
        science_return_score=85.0,
    )

    # A strictly dominates B
    assert TradeStudyService._dominates(cand_superior, cand_inferior) is True
    # B does not dominate A
    assert TradeStudyService._dominates(cand_inferior, cand_superior) is False
    # A and C trade off: A is better in mobility (90 vs 70) and science (90 vs 85),
    # but C is better in safety (95 vs 90) -> Neither dominates!
    assert TradeStudyService._dominates(cand_superior, cand_tradeoff) is False
    assert TradeStudyService._dominates(cand_tradeoff, cand_superior) is False


def test_goldberg_non_dominated_sorting(candidate_set: list[CandidateTradeInput]):
    """Verify non-dominated sorting produces distinct fronts."""
    ranks, dominated_by, dominates = TradeStudyService.compute_pareto_fronts(candidate_set)

    # All candidates must have a rank >= 1
    for c in candidate_set:
        assert ranks[c.candidate_id] >= 1

    # Haworth has very high science (98) so it cannot be dominated by Malapert (science 62)
    # Malapert has very high safety (95) so it cannot be dominated by Haworth or Shackleton
    # Shackleton has balanced high metrics
    # Front 1 should contain the non-dominated Pareto frontier
    front_1 = [cid for cid, r in ranks.items() if r == 1]
    assert "CANDIDATE_MALAPERT_PLATEAU_C" in front_1
    assert "CANDIDATE_SHACKLETON_PEAK_A" in front_1
    assert len(front_1) >= 2


def test_evaluate_trade_study_balanced(candidate_set: list[CandidateTradeInput]):
    """Verify trade study evaluation under BALANCED_BASELINE posture."""
    result = TradeStudyService.evaluate_trade_study(
        candidates=candidate_set,
        baseline_candidate_id="CANDIDATE_SHACKLETON_PEAK_A",
        posture=StakeholderPosture.BALANCED_BASELINE,
    )

    assert result.baseline_candidate_id == "CANDIDATE_SHACKLETON_PEAK_A"
    assert result.active_posture == StakeholderPosture.BALANCED_BASELINE
    assert len(result.candidates) == len(candidate_set)
    assert len(result.pareto_frontier_candidate_ids) >= 2
    assert result.provenance_digest != ""
    assert result.redistribution_tier == "PUBLIC_ALLOWED"
    assert result.public_export_allowed is True

    # Candidates sorted by composite utility score
    scores = [c.composite_utility_score for c in result.candidates]
    assert scores == sorted(scores, reverse=True)


def test_stakeholder_posture_sensitivity(candidate_set: list[CandidateTradeInput]):
    """Verify that different stakeholder postures promote appropriate candidates."""
    # Safety conservative posture: Malapert (safety 95.0, survival 92.0) should win
    safety_result = TradeStudyService.evaluate_trade_study(
        candidates=candidate_set,
        posture=StakeholderPosture.SAFETY_CONSERVATIVE,
    )
    assert safety_result.recommended_candidate_id == "CANDIDATE_MALAPERT_PLATEAU_C"

    # Science maximized posture: Shackleton or Haworth should win
    science_result = TradeStudyService.evaluate_trade_study(
        candidates=candidate_set,
        posture=StakeholderPosture.SCIENCE_MAXIMIZED,
    )
    assert science_result.recommended_candidate_id in {
        "CANDIDATE_SHACKLETON_PEAK_A",
        "CANDIDATE_HAWORTH_DEEP_PSR_D",
    }

    # Verify sensitivity mapping dict
    assert (
        safety_result.posture_sensitivity[StakeholderPosture.SAFETY_CONSERVATIVE.value]
        == "CANDIDATE_MALAPERT_PLATEAU_C"
    )


def test_pairwise_delta_trade_matrix(candidate_set: list[CandidateTradeInput]):
    """Verify delta calculations relative to baseline."""
    result = TradeStudyService.evaluate_trade_study(
        candidates=candidate_set,
        baseline_candidate_id="CANDIDATE_SHACKLETON_PEAK_A",
        posture=StakeholderPosture.BALANCED_BASELINE,
    )

    baseline_row = next(
        r for r in result.trade_matrix if r.candidate_id == "CANDIDATE_SHACKLETON_PEAK_A"
    )
    assert baseline_row.delta_safety_vs_baseline == 0.0
    assert baseline_row.delta_mobility_vs_baseline == 0.0
    assert baseline_row.delta_survival_vs_baseline == 0.0
    assert baseline_row.delta_science_vs_baseline == 0.0
    assert baseline_row.composite_utility_delta == 0.0

    # Malapert has higher safety than Shackleton (+16.5) and lower science (-32.0)
    malapert_row = next(
        r for r in result.trade_matrix if r.candidate_id == "CANDIDATE_MALAPERT_PLATEAU_C"
    )
    assert malapert_row.delta_safety_vs_baseline > 0.0
    assert malapert_row.delta_science_vs_baseline < 0.0


def test_custom_weights(candidate_set: list[CandidateTradeInput]):
    """Verify custom weighting normalization."""
    custom = {
        TradeCriterion.LANDING_SAFETY.value: 10.0,
        TradeCriterion.MOBILITY_EFFICIENCY.value: 0.0,
        TradeCriterion.ENERGY_SURVIVAL.value: 0.0,
        TradeCriterion.SCIENCE_RETURN.value: 0.0,
    }
    result = TradeStudyService.evaluate_trade_study(
        candidates=candidate_set,
        posture=StakeholderPosture.CUSTOM,
        custom_weights=custom,
    )
    # Under 100% safety weight, Malapert (95.0) must win
    assert result.recommended_candidate_id == "CANDIDATE_MALAPERT_PLATEAU_C"
    assert result.criterion_weights[TradeCriterion.LANDING_SAFETY.value] == 1.0


def test_custom_weights_zero_rejection(candidate_set: list[CandidateTradeInput]):
    """Verify custom weights summing to 0 are rejected with ValueError."""
    with pytest.raises(ValueError, match="Custom weights must sum to a positive value"):
        TradeStudyService.evaluate_trade_study(
            candidates=candidate_set,
            posture=StakeholderPosture.CUSTOM,
            custom_weights={k.value: 0.0 for k in TradeCriterion},
        )


def test_export_json_and_markdown(candidate_set: list[CandidateTradeInput]):
    """Verify export pipelines produce complete, structured outputs."""
    result = TradeStudyService.evaluate_trade_study(
        candidates=candidate_set,
        posture=StakeholderPosture.BALANCED_BASELINE,
    )

    # JSON export
    exported_json = TradeStudyExporter.export_trade_study_json(result)
    assert isinstance(exported_json, dict)
    assert exported_json["trade_study_id"] == result.trade_study_id
    assert exported_json["provenance_digest"] == result.provenance_digest
    assert len(exported_json["candidates"]) == 4

    # Markdown export
    md = TradeStudyExporter.export_trade_study_markdown(result)
    assert isinstance(md, str)
    assert "# Project Aurora: Lunar Landing Site Trade Study Report" in md
    assert "★ FRONT 1" in md
    assert "Pairwise Trade Matrix" in md
    assert result.provenance_digest in md


def test_trade_study_api_endpoints(candidate_set: list[CandidateTradeInput]):
    """Verify FastAPI trade study routes via TestClient."""
    client = TestClient(app)

    # 1. Postures discovery
    res = client.get("/api/v1/simulation/trade-study/postures")
    assert res.status_code == 200
    data = res.json()
    assert len(data["postures"]) >= 4

    # 2. Evaluate
    req_body = {
        "candidates": [c.model_dump(mode="json") for c in candidate_set],
        "baseline_candidate_id": "CANDIDATE_SHACKLETON_PEAK_A",
        "posture": "BALANCED_BASELINE",
    }
    eval_res = client.post("/api/v1/simulation/trade-study/evaluate", json=req_body)
    assert eval_res.status_code == 200
    eval_data = eval_res.json()
    assert eval_data["trade_study_id"] == "TS-AURORA-M7-001"
    assert len(eval_data["candidates"]) == 4
    # Egress headers check
    assert eval_res.headers["Cache-Control"] == "no-store, private"
    assert eval_res.headers["X-Content-Type-Options"] == "nosniff"
    assert eval_res.headers["X-Aurora-Provenance-Verified"] == "true"
    assert eval_res.headers["X-Aurora-Egress-Policy"] == "M6-FAIL-CLOSED"

    # 3. Export JSON
    json_res = client.post("/api/v1/simulation/trade-study/export/json", json=req_body)
    assert json_res.status_code == 200
    assert "provenance_digest" in json_res.json()

    # 4. Export Markdown
    md_res = client.post("/api/v1/simulation/trade-study/export/markdown", json=req_body)
    assert md_res.status_code == 200
    assert "text/markdown" in md_res.headers["Content-Type"]
    assert "Lunar Landing Site Trade Study Report" in md_res.text


def test_trade_study_api_validation_error():
    """Verify 422 Unprocessable Entity when empty candidate list is sent."""
    client = TestClient(app)
    res = client.post("/api/v1/simulation/trade-study/evaluate", json={"candidates": []})
    assert res.status_code == 422
