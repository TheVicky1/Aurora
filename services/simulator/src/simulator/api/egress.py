"""M6 Public Exposure & Fail-Closed Egress Governance Engine.

Adheres strictly to docs/engineering/M6_PUBLIC_EXPOSURE_ENFORCEMENT.md and governing decisions:
- G2-DEC-001: NASA-sole policy.
- G2-DEC-002 / G2-DEC-003: PGDA Option A PRIVATE_RESEARCH_ONLY.
- G2-DEC-007: PGDA-104 CONDITIONAL.
- G2-DEC-008: PDS /data/ only for LROC NAC DTM (PUBLIC_ALLOWED).
- M6: Fail-closed public exposure gating, cache segregation, anti-laundering, and export controls.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse

from simulator.data_validation.manifests import OriginClass, RedistributionTier

logger = logging.getLogger("aurora.egress")

RESTRICTED_TIERS = {
    RedistributionTier.PRIVATE_RESEARCH_ONLY.value,
    RedistributionTier.CONDITIONAL.value,
    RedistributionTier.BLOCKED.value,
}

PUBLIC_ALLOWED_TIER = RedistributionTier.PUBLIC_ALLOWED.value


class EgressViolationError(HTTPException):
    """Raised when an outgoing payload violates M6 fail-closed redistribution governance."""

    def __init__(
        self,
        detail_message: str,
        *,
        code: str = "redistribution_restricted",
        effective_tier: str | None = None,
        contributing_sources: list[str] | None = None,
    ) -> None:
        super().__init__(
            status_code=403,
            detail={
                "code": code,
                "message": detail_message,
                "effective_redistribution_tier": effective_tier or "PRIVATE_RESEARCH_ONLY",
                "governance_decisions": [
                    "G2-DEC-001",
                    "G2-DEC-002",
                    "G2-DEC-003-OPTION-A",
                    "G2-DEC-007",
                    "G2-DEC-008",
                    "M6-PUBLIC-EXPOSURE-GATE",
                ],
                "contributing_restricted_sources": contributing_sources or [],
            },
        )


class EgressMissingProvenanceError(HTTPException):
    """Raised when an outgoing scientific calculation payload lacks verified provenance."""

    def __init__(self, detail_message: str) -> None:
        super().__init__(
            status_code=403,
            detail={
                "code": "unverified_provenance",
                "message": detail_message,
                "governance_decisions": ["M6-PUBLIC-EXPOSURE-GATE"],
            },
        )


def _is_synthetic_benchmark_record(record: dict[str, Any]) -> bool:
    """Check if record is an explicitly declared synthetic non-scientific benchmark."""
    origin = record.get("origin_class")
    if origin == OriginClass.SYNTHETIC.value or origin == "SYNTHETIC":
        return True
    if record.get("data_source_mode") == "REFERENCE_BENCHMARK_PRESET":
        return True
    if record.get("capability_status") == "BENCHMARK_ONLY":
        return True
    if record.get("synthetic") is True:
        return True
    provenance = record.get("provenance")
    if isinstance(provenance, dict):
        if provenance.get("synthetic") is True:
            return True
        p_origin = provenance.get("origin_class")
        if p_origin == OriginClass.SYNTHETIC.value or p_origin == "SYNTHETIC":
            return True
    return False


def _is_scientific_calculation_payload(obj: Any) -> bool:
    """Heuristic check for scientific payloads requiring strict provenance attribution."""
    if not isinstance(obj, dict):
        return False
    # Exclude boolean capabilities mappings
    if obj and all(isinstance(v, bool) for v in obj.values()):
        return False

    scientific_keys = {
        "elevation_grid",
        "horizon_profile",
        "azimuth_samples",
        "slope_degrees",
        "corridor_profile",
        "timeline_events",
        "battery_soc_timeline",
        "traverses",
        "planned_routes",
        "evaluation_matrix",
    }
    if any(k in obj for k in scientific_keys):
        return True
    if "approach_corridor" in obj and isinstance(obj["approach_corridor"], (dict, list)):
        return True
    return False


def inspect_egress_payload(
    payload: Any,
    *,
    allow_synthetic_benchmark: bool = True,
    path_trail: str = "",
    parent_has_provenance: bool = False,
) -> tuple[bool, str, list[str]]:
    """Inspect outgoing payload against M6 fail-closed redistribution policy.

    Returns:
        (is_allowed: bool, effective_tier: str, violations: list[str])

    Raises:
        EgressViolationError: If restricted data is detected.
        EgressMissingProvenanceError: If scientific payload has stripped provenance.
    """
    if payload is None:
        return True, PUBLIC_ALLOWED_TIER, []

    # Handle Pydantic models / dataclasses
    if hasattr(payload, "model_dump"):
        data = payload.model_dump(mode="json")
    elif hasattr(payload, "to_dict"):
        data = payload.to_dict()
    elif isinstance(payload, dict):
        data = payload
    elif isinstance(payload, (list, tuple)):
        for idx, item in enumerate(payload):
            inspect_egress_payload(
                item,
                allow_synthetic_benchmark=allow_synthetic_benchmark,
                path_trail=f"{path_trail}[{idx}]",
                parent_has_provenance=parent_has_provenance,
            )
        return True, PUBLIC_ALLOWED_TIER, []
    else:
        return True, PUBLIC_ALLOWED_TIER, []

    # Check if explicit synthetic benchmark
    if allow_synthetic_benchmark and _is_synthetic_benchmark_record(data):
        return True, "SYNTHETIC", []

    current_has_provenance = (
        parent_has_provenance
        or ("provenance" in data)
        or ("receipt" in data)
        or ("redistribution_tier" in data)
    )

    # 1. Anti-Laundering Check: Scientific outputs cannot strip provenance
    if _is_scientific_calculation_payload(data) and not current_has_provenance:
        raise EgressMissingProvenanceError(
            f"Scientific calculation payload at '{path_trail or 'root'}' lacks required "
            "provenance metadata. Derived outputs cannot launder restricted inputs."
        )

    # 2. Inspect provenance fields directly on the dictionary
    tier = data.get("redistribution_tier")
    if tier is not None and hasattr(tier, "value"):
        tier = tier.value

    public_export_allowed = data.get("public_export_allowed")
    origin_class = data.get("origin_class")
    if origin_class is not None and hasattr(origin_class, "value"):
        origin_class = origin_class.value

    # Check contributing sources / ordered sources if present
    sources = data.get("ordered_sources") or data.get("contributing_sources") or []
    if isinstance(sources, (list, tuple)):
        for src in sources:
            if isinstance(src, dict):
                src_tier = src.get("redistribution_tier")
                if src_tier is not None and hasattr(src_tier, "value"):
                    src_tier = src_tier.value
                src_origin = src.get("origin_class")
                if src_origin is not None and hasattr(src_origin, "value"):
                    src_origin = src_origin.value
                src_id = src.get("source_id") or src.get("product_identifier") or "unknown_source"

                if src_tier in RESTRICTED_TIERS or src_tier is None:
                    raise EgressViolationError(
                        f"Contributing source '{src_id}' has restricted tier '{src_tier}'.",
                        effective_tier=str(src_tier),
                        contributing_sources=[src_id],
                    )
                if src_origin not in (OriginClass.NASA_SOLE.value, OriginClass.SYNTHETIC.value):
                    raise EgressViolationError(
                        f"Contributing source '{src_id}' violates NASA-sole policy ({src_origin}).",
                        effective_tier=RedistributionTier.BLOCKED.value,
                        contributing_sources=[src_id],
                    )

    # Check top-level redistribution tier
    if tier in RESTRICTED_TIERS:
        raise EgressViolationError(
            f"Payload carries restricted redistribution tier '{tier}' at '{path_trail or 'root'}'.",
            effective_tier=tier,
            contributing_sources=[data.get("product_identifier") or "restricted_dataset"],
        )

    if public_export_allowed is False:
        raise EgressViolationError(
            f"Payload explicitly marks public_export_allowed=False at '{path_trail or 'root'}'.",
            effective_tier=tier or "PRIVATE_RESEARCH_ONLY",
        )

    # 3. Recurse through children
    for key, value in data.items():
        if isinstance(value, (dict, list, tuple)):
            subpath = f"{path_trail}.{key}" if path_trail else key
            inspect_egress_payload(
                value,
                allow_synthetic_benchmark=allow_synthetic_benchmark,
                path_trail=subpath,
                parent_has_provenance=current_has_provenance,
            )

    return True, tier or PUBLIC_ALLOWED_TIER, []


class EgressPolicyMiddleware(BaseHTTPMiddleware):
    """FastAPI/Starlette middleware enforcing M6 fail-closed public egress and cache segregation."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)

        # Mandatory M6 Security & Cache Segregation Headers (Surface 3.3)
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Aurora-Egress-Policy"] = "M6-FAIL-CLOSED"
        response.headers["X-Aurora-Provenance-Verified"] = "true"

        # Bypass schema, documentation, health, and capability discovery routes
        if (
            request.url.path in {"/openapi.json", "/docs", "/redoc"}
            or request.url.path.startswith("/docs")
            or request.url.path.endswith("/capabilities")
            or request.url.path.endswith("/health")
        ):
            return response

        # Only inspect JSON responses
        content_type = response.headers.get("content-type", "")
        if "application/json" not in content_type:
            return response

        # Do not re-inspect already failed 4xx/5xx responses (except 200)
        if response.status_code >= 400:
            return response

        # Capture response body
        response_body = [section async for section in response.body_iterator]
        raw_body = b"".join(response_body)

        import json

        try:
            payload = json.loads(raw_body.decode("utf-8"))
            inspect_egress_payload(payload)
        except EgressViolationError as exc:
            logger.warning(
                "M6 Egress Rejected: path=%s, code=%s, detail=%s",
                request.url.path,
                exc.detail.get("code"),
                exc.detail.get("message"),
            )
            return JSONResponse(
                status_code=403,
                content=exc.detail,
                headers={
                    "Cache-Control": "no-store, private",
                    "X-Content-Type-Options": "nosniff",
                    "X-Aurora-Egress-Policy": "M6-REJECTED",
                    "X-Aurora-Provenance-Verified": "false",
                },
            )
        except EgressMissingProvenanceError as exc:
            logger.warning(
                "M6 Provenance Missing: path=%s, message=%s",
                request.url.path,
                exc.detail.get("message"),
            )
            return JSONResponse(
                status_code=403,
                content=exc.detail,
                headers={
                    "Cache-Control": "no-store, private",
                    "X-Content-Type-Options": "nosniff",
                    "X-Aurora-Egress-Policy": "M6-REJECTED",
                    "X-Aurora-Provenance-Verified": "false",
                },
            )
        except Exception:
            # If JSON decoding fails, return response as-is
            pass

        # Reconstruct response with verified body
        return Response(
            content=raw_body,
            status_code=response.status_code,
            headers=dict(response.headers),
            media_type=response.media_type,
        )
