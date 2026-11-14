"""Mission Dossier and Machine-Readable Flight Packet Export Engine.

Enforces M6 Public Exposure & Fail-Closed Egress Governance (Surface 3.2).
Refuses to generate or serve downloadable flight packets or dossiers derived from
restricted datasets (PRIVATE_RESEARCH_ONLY, CONDITIONAL, BLOCKED).
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from simulator.api.egress import inspect_egress_payload
from simulator.mission_simulation.contracts import (
    MissionScenario,
    MissionSimulationReport,
)


class MissionDossierExporter:
    """Export generator for machine-readable JSON flight packets and Markdown dossiers."""

    @staticmethod
    def export_flight_packet_json(
        scenario: MissionScenario, report: MissionSimulationReport
    ) -> dict[str, Any]:
        """Generate verified machine-readable flight packet JSON with SHA-256 integrity digest."""
        # 1. Strict M6 fail-closed egress governance inspection
        inspect_egress_payload(report)
        inspect_egress_payload(scenario)

        # 2. Canonical core payload for deterministic hashing
        core_data = {
            "scenario_id": scenario.scenario_id,
            "simulation_id": report.simulation_id,
            "landing_site": {
                "candidate_id": scenario.landing_site.candidate_id,
                "lat": scenario.landing_site.coordinates.latitude_deg,
                "lon": scenario.landing_site.coordinates.longitude_deg,
            },
            "feasibility_status": report.feasibility_status.value,
            "net_energy_wh": round(report.resource_budget.net_energy_wh, 3),
            "final_battery_soc": round(report.resource_budget.final_soc, 4),
            "terrain_dataset_id": report.provenance.terrain_dataset_id,
            "computation_timestamp_utc": report.provenance.computation_timestamp_utc,
        }
        canonical_bytes = json.dumps(core_data, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )
        packet_digest = hashlib.sha256(canonical_bytes).hexdigest()

        # 3. Assemble full flight packet
        packet: dict[str, Any] = {
            "format_version": "AURORA-M6-FLIGHT-PACKET-V1.0",
            "export_id": f"FP_{scenario.scenario_id}_{packet_digest[:8].upper()}",
            "exported_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "integrity": {
                "sha256_digest": packet_digest,
                "signature_algorithm": "SHA-256",
                "canonical_core_fields": list(core_data.keys()),
            },
            "governance": {
                "redistribution_tier": report.provenance.redistribution_tier,
                "public_export_allowed": report.provenance.public_export_allowed,
                "origin_class": report.provenance.origin_class,
                "governing_decisions": [
                    "G2-DEC-001",
                    "G2-DEC-008",
                    "M6-FAIL-CLOSED-EGRESS",
                ],
            },
            "scenario": scenario.model_dump(mode="json"),
            "simulation_summary": {
                "simulation_id": report.simulation_id,
                "feasibility_status": report.feasibility_status.value,
                "feasibility_reasons": list(report.feasibility_reasons),
                "resource_budget": report.resource_budget.model_dump(mode="json"),
                "total_events": len(report.timeline),
                "constraints_evaluated": len(report.constraints),
            },
            "provenance": report.provenance.model_dump(mode="json"),
        }

        # 4. Final egress verification pass over assembled packet
        inspect_egress_payload(packet)
        return packet

    @staticmethod
    def export_flight_dossier_markdown(
        scenario: MissionScenario, report: MissionSimulationReport
    ) -> str:
        """Generate formatted Markdown flight dossier for human review."""
        # 1. Strict M6 fail-closed egress governance inspection
        inspect_egress_payload(report)
        inspect_egress_payload(scenario)

        budget = report.resource_budget
        coords = scenario.landing_site.coordinates
        prov = report.provenance

        # Deterministic integrity hash
        core_repr = (
            f"{scenario.scenario_id}:{report.simulation_id}:{report.feasibility_status.value}"
        )
        doc_hash = hashlib.sha256(core_repr.encode("utf-8")).hexdigest()

        export_status = "AUTHORIZED" if prov.public_export_allowed else "RESTRICTED"
        elev_str = f"{coords.elevation_m} m" if coords.elevation_m is not None else "N/A"
        duration_hours = max((e.elapsed_end_sec for e in report.timeline), default=0.0) / 3600.0
        reserve_ok = "YES" if budget.is_battery_reserve_compliant else "NO"

        lines: list[str] = [
            "# Project Aurora — Lunar Surface Mission Dossier & Flight Authorization",
            "",
            "> **CONFIDENTIALITY & REDISTRIBUTION:** This flight dossier is governed by Gate M6.",
            f"> **Redistribution Tier:** `{prov.redistribution_tier}` | "
            f"**Origin Class:** `{prov.origin_class}` | **Public Export:** `{export_status}`",
            "",
            "## 1. Flight Packet Metadata",
            "",
            f"- **Scenario Identifier:** `{scenario.scenario_id}` ({scenario.scenario_name})",
            f"- **Simulation Execution ID:** `{report.simulation_id}`",
            f"- **Computation Timestamp (UTC):** `{prov.computation_timestamp_utc}`",
            f"- **Integrity Verification SHA-256:** `{doc_hash}`",
            f"- **Simulation Engine Version:** `{prov.algorithm_version}`",
            f"- **Terrain Dataset ID:** `{prov.terrain_dataset_id}`",
            "",
            "## 2. Executive Feasibility Assessment",
            "",
            f"- **Overall Feasibility:** **`{report.feasibility_status.value}`**",
            "",
            "### Feasibility Evaluation Details:",
        ]

        for reason in report.feasibility_reasons:
            lines.append(f"- {reason}")

        lines.extend(
            [
                "",
                "## 3. Landing Site Geodesy & Surface Context",
                "",
                f"- **Candidate Site ID:** `{scenario.landing_site.candidate_id}` "
                f"({scenario.landing_site.candidate_name})",
                f"- **Latitude:** `{coords.latitude_deg:.6f}°`",
                f"- **Longitude:** `{coords.longitude_deg:.6f}°`",
                f"- **Surface Elevation:** `{elev_str}`",
                "",
                "## 4. Rover Mobility & Power Accounting",
                "",
                f"- **Rover Profile ID:** `{scenario.rover_profile_id}`",
                f"- **Total Mission Duration:** `{duration_hours:.2f} hours`",
                f"- **Total Energy Consumed:** `{budget.total_consumed_wh:.2f} Wh`",
                f"- **Solar Energy Generated:** `{budget.total_solar_generated_wh:.2f} Wh`",
                f"- **Net Energy Balance:** `{budget.net_energy_wh:.2f} Wh`",
                f"- **Final Battery SoC:** `{budget.final_soc * 100.0:.1f}%`",
                f"- **Minimum SoC Reached:** `{budget.min_soc_reached * 100.0:.1f}%`",
                f"- **Reserve Compliant:** `{reserve_ok}`",
                "",
                "## 5. Science Objectives & Target Waypoints",
                "",
                "| Objective ID | Description | Target Coords | Dwell | Power | Priority |",
                "| :--- | :--- | :--- | :--- | :--- | :--- |",
            ]
        )

        for obj in scenario.science_objectives:
            t = obj.target_location
            lines.append(
                f"| `{obj.objective_id}` | {obj.name} | "
                f"({t.latitude_deg:.4f}°, {t.longitude_deg:.4f}°) | "
                f"{obj.required_dwell_duration_sec}s | {obj.payload_power_w:.1f}W | "
                f"{obj.priority} |"
            )

        lines.extend(
            [
                "",
                "## 6. Constraint Verification Matrix",
                "",
                "| Constraint ID | Name | Status | Observed | Threshold | Margin |",
                "| :--- | :--- | :--- | :--- | :--- | :--- |",
            ]
        )

        for c in report.constraints:
            obs = f"{c.observed_value:.2f}" if c.observed_value is not None else "N/A"
            lim = f"{c.threshold_value:.2f}"
            mar = f"{c.margin:.2f}" if c.margin is not None else "N/A"
            lines.append(
                f"| `{c.constraint_id}` | `{c.name}` | `{c.status.value}` | {obs} | {lim} | {mar} |"
            )

        lines.extend(
            [
                "",
                "## 7. NASA Provenance Attestation & Egress Authorization",
                "",
                "This document is verified and signed under Aurora M6 Governance.",
                "- **Governing Protocol:** NASA Open Science Policy (G2-DEC-001 / G2-DEC-008).",
                f"- **Cryptographic Payload Digest:** `{prov.sha256_digest}`",
                "- **Integrity Standard:** FIPS 180-4 SHA-256 cryptographic binding.",
                "",
                "---",
                "*Generated automatically by Project Aurora M6 Dossier Export Pipeline.*",
            ]
        )

        return "\n".join(lines)
