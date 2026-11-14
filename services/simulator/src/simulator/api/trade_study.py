"""Project Aurora Gate M7: Multi-Candidate Trade Study API Router.

Provides endpoints for Pareto frontier multi-objective optimization,
decision matrices, sensitivity analysis, and trade study dossier exports.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field

from simulator.mission_simulation.trade_study import (
    POSTURE_WEIGHTS,
    CandidateTradeInput,
    StakeholderPosture,
    TradeStudyExporter,
    TradeStudyResult,
    TradeStudyService,
)

trade_study_router = APIRouter(
    prefix="/api/v1/simulation/trade-study",
    tags=["trade-study", "gate-m7"],
)


class TradeStudyEvaluationRequest(BaseModel):
    """Request payload for multi-candidate Pareto trade study evaluation."""

    candidates: list[CandidateTradeInput] = Field(
        min_length=1, description="List of candidate landing sites to evaluate."
    )
    baseline_candidate_id: str | None = Field(
        default=None, description="Optional baseline reference candidate site ID."
    )
    posture: StakeholderPosture = Field(
        default=StakeholderPosture.BALANCED_BASELINE,
        description="Active stakeholder prioritization posture.",
    )
    custom_weights: dict[str, float] | None = Field(
        default=None, description="Optional custom criterion weights for CUSTOM posture."
    )
    trade_study_id: str = Field(
        default="TS-AURORA-M7-001", description="Identifier for this trade study."
    )


@trade_study_router.get("/postures")
def list_stakeholder_postures() -> dict[str, Any]:
    """List available stakeholder prioritization postures and criterion weightings."""
    return {
        "status": "active",
        "postures": [
            {
                "id": p.value,
                "name": p.value.replace("_", " ").title(),
                "weights": {k.value: v for k, v in weights.items()},
            }
            for p, weights in POSTURE_WEIGHTS.items()
        ],
    }


@trade_study_router.post(
    "/evaluate",
    response_model=TradeStudyResult,
    status_code=status.HTTP_200_OK,
)
def evaluate_trade_study(request: TradeStudyEvaluationRequest) -> TradeStudyResult:
    """Evaluate multi-candidate Pareto dominance, trade matrix, and utility scoring."""
    try:
        return TradeStudyService.evaluate_trade_study(
            candidates=request.candidates,
            baseline_candidate_id=request.baseline_candidate_id,
            posture=request.posture,
            custom_weights=request.custom_weights,
            trade_study_id=request.trade_study_id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@trade_study_router.post(
    "/export/json",
    status_code=status.HTTP_200_OK,
)
def export_trade_study_json(request: TradeStudyEvaluationRequest) -> dict[str, Any]:
    """Export complete trade study decision package as structured JSON."""
    result = evaluate_trade_study(request)
    return TradeStudyExporter.export_trade_study_json(result)


@trade_study_router.post(
    "/export/markdown",
    response_class=Response,
    status_code=status.HTTP_200_OK,
)
def export_trade_study_markdown(request: TradeStudyEvaluationRequest) -> Response:
    """Export complete trade study decision package as publication-grade Markdown."""
    result = evaluate_trade_study(request)
    md_text = TradeStudyExporter.export_trade_study_markdown(result)
    return Response(
        content=md_text,
        media_type="text/markdown",
        headers={
            "Content-Disposition": f'attachment; filename="{result.trade_study_id}_trade_study.md"',
            "X-Aurora-Provenance-Verified": "true",
            "X-Aurora-Egress-Policy": "M6-FAIL-CLOSED",
        },
    )
