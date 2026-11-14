"""Project Aurora Gate M4: Unified Mission Design & Approach Analysis Service.

Coordinates Mission Geometry (M4.1), Approach Corridor (M4.2), Target Visibility (M4.3),
Communication Visibility (M4.4), Operational Windows (M4.5), and Evidence/Provenance (M4.6).
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from simulator.simulation.contracts import TemporalIlluminationResult

from simulator.geodesy.datum import LUNAR_REFERENCE_RADIUS_M
from simulator.mission_design.communication import CommunicationVisibilityEngine
from simulator.mission_design.contracts import (
    ApproachCorridorResult,
    CommunicationEndpointConfig,
    CommunicationEndpointType,
    CommunicationVisibilityResult,
    CoordinateFrame,
    MissionConfiguration,
    MissionDesignAnalysisResult,
    MissionDesignProvenance,
    MissionGeometryResult,
    OperationalWindowsResult,
    TargetVisibilityResult,
)
from simulator.mission_design.corridor import ApproachCorridorEngine
from simulator.mission_design.geometry import MissionGeometryEngine
from simulator.mission_design.operational_windows import OperationalWindowsEngine
from simulator.mission_design.visibility import TargetVisibilityEngine

M4_ALGORITHM_VERSION = "AURORA-M4-ENGINE-V1.1.0"


class MissionDesignService:
    """Authoritative scientific service coordinating all M4 mission design capabilities."""

    def __init__(
        self,
        reference_radius_m: float = LUNAR_REFERENCE_RADIUS_M,
    ) -> None:
        self.reference_radius_m = reference_radius_m
        self.geom_engine = MissionGeometryEngine(reference_radius_m=reference_radius_m)
        self.corridor_engine = ApproachCorridorEngine(reference_radius_m=reference_radius_m)
        self.visibility_engine = TargetVisibilityEngine(reference_radius_m=reference_radius_m)
        self.comm_engine = CommunicationVisibilityEngine(reference_radius_m=reference_radius_m)
        self.windows_engine = OperationalWindowsEngine()

    def validate_configuration(self, config: MissionConfiguration) -> None:
        """Validate mission configuration contracts, frames, and temporal bounds."""
        if not (-90.0 <= config.target_latitude_deg <= 90.0):
            raise ValueError(f"Invalid target latitude: {config.target_latitude_deg}")
        if not (-180.0 <= config.target_longitude_deg <= 360.0):
            raise ValueError(f"Invalid target longitude: {config.target_longitude_deg}")
        if len(config.spacecraft_trajectory.states) < 2:
            raise ValueError("Spacecraft trajectory must contain at least 2 state vectors.")
        if config.corridor_width_m <= 0.0:
            raise ValueError(
                f"corridor_width_m must be strictly positive, got {config.corridor_width_m}"
            )
        if config.corridor_sampling_step_m <= 0.0:
            raise ValueError(
                "corridor_sampling_step_m must be strictly positive, got "
                f"{config.corridor_sampling_step_m}"
            )
        if config.analysis_step_sec <= 0.0:
            raise ValueError(f"analysis_step_sec must be positive, got {config.analysis_step_sec}")

    def analyze_mission(
        self,
        config: MissionConfiguration,
        elevation_grid: np.ndarray | None = None,
        grid_resolution_m: float = 20.0,
        grid_origin_x_m: float = 0.0,
        grid_origin_y_m: float = 0.0,
        terrain_dataset_id: str = "DEM_LOLA_SOUTH_POLE_20M",
        illumination_result: TemporalIlluminationResult | None = None,
        computation_timestamp_utc: str | None = None,
    ) -> MissionDesignAnalysisResult:
        """Execute complete end-to-end M4 Mission Design & Approach Analysis."""
        self.validate_configuration(config)

        # 1. M4.1 Mission Geometry
        geom_result: MissionGeometryResult = self.geom_engine.evaluate_mission_geometry(config)

        # 2. M4.2 Approach Corridor Analysis
        corridor_result: ApproachCorridorResult = self.corridor_engine.analyze_mission_corridor(
            config,
            elevation_grid=elevation_grid,
            grid_resolution_m=grid_resolution_m,
            grid_origin_x_m=grid_origin_x_m,
            grid_origin_y_m=grid_origin_y_m,
        )

        # 3. M4.3 Spacecraft-to-Site Visibility
        target_vis_result: TargetVisibilityResult = (
            self.visibility_engine.evaluate_target_visibility(
                config,
                elevation_grid=elevation_grid,
                grid_resolution_m=grid_resolution_m,
                grid_origin_x_m=grid_origin_x_m,
                grid_origin_y_m=grid_origin_y_m,
            )
        )

        # 4. M4.4 Communication Visibility
        endpoints = config.communication_endpoints
        if not endpoints:
            # Default to Earth communication endpoint
            endpoints = (
                CommunicationEndpointConfig(
                    endpoint_id="COMM_EARTH_DIRECT",
                    endpoint_type=CommunicationEndpointType.EARTH,
                    name="Earth Direct-to-Planet Link",
                ),
            )

        comm_results: list[CommunicationVisibilityResult] = []
        for ep in endpoints:
            comm_res = self.comm_engine.evaluate_endpoint_visibility(config, ep)
            comm_results.append(comm_res)

        # 5. M4.5 Operational Windows
        windows_result: OperationalWindowsResult = self.windows_engine.evaluate_operational_windows(
            config=config,
            corridor_result=corridor_result,
            target_vis_result=target_vis_result,
            comm_results=comm_results,
            illumination_result=illumination_result,
        )

        # 6. M4.6 Provenance, Evidence & Digest
        traj_states = config.spacecraft_trajectory.states
        traj_bytes = json.dumps(
            [
                {
                    "t": s.epoch_et,
                    "pos": [round(c, 3) for c in s.position_m],
                    "vel": [round(c, 3) for c in s.velocity_mps],
                    "frame": str(s.frame),
                }
                for s in traj_states
            ],
            sort_keys=True,
        ).encode("utf-8")
        traj_hash = hashlib.sha256(traj_bytes).hexdigest()

        elev_hash = (
            hashlib.sha256(np.ascontiguousarray(elevation_grid).tobytes()).hexdigest()
            if elevation_grid is not None
            else "MISSING_EMPIRICAL_DEM_FAIL_CLOSED"
        )

        endpoints_data = [
            {
                "id": ep.endpoint_id,
                "type": str(ep.endpoint_type),
                "name": ep.name,
                "fixed_pos": [round(c, 3) for c in ep.fixed_position_m]
                if ep.fixed_position_m
                else None,
                "fixed_frame": str(ep.fixed_position_frame),
                "relay_traj_id": ep.relay_trajectory.trajectory_id if ep.relay_trajectory else None,
                "relay_traj_hash": (
                    hashlib.sha256(
                        json.dumps(
                            [
                                {
                                    "t": s.epoch_et,
                                    "pos": [round(c, 3) for c in s.position_m],
                                    "vel": [round(c, 3) for c in s.velocity_mps],
                                    "frame": str(s.frame),
                                }
                                for s in ep.relay_trajectory.states
                            ],
                            sort_keys=True,
                        ).encode("utf-8")
                    ).hexdigest()
                    if ep.relay_trajectory
                    else None
                ),
            }
            for ep in endpoints
        ]

        constraints_data = [
            {
                "id": c.constraint_id,
                "type": str(c.constraint_type),
                "thresh": round(float(c.threshold_value), 6),
                "unit": c.unit,
                "mandatory": c.is_mandatory,
            }
            for c in config.constraints
        ]

        ephem_model_used = (
            comm_results[0].ephemeris_model_used if comm_results else "APPROXIMATE_ANALYTICAL_MODEL"
        )
        illum_source_used = (
            "G5_TEMPORAL_SIMULATION" if illumination_result is not None else "UNPROVIDED_UNKNOWN"
        )

        config_payload = {
            "mission_id": config.mission_id,
            "mission_name": config.mission_name,
            "target_candidate_id": config.target_candidate_id,
            "target_lat": round(config.target_latitude_deg, 6),
            "target_lon": round(config.target_longitude_deg, 6),
            "target_elevation_m": round(config.target_elevation_m, 2),
            "target_polar_stereo_x_m": round(config.target_polar_stereo_x_m, 2),
            "target_polar_stereo_y_m": round(config.target_polar_stereo_y_m, 2),
            "reference_epoch_utc": config.reference_epoch_utc,
            "analysis_start_utc": config.analysis_start_utc,
            "analysis_end_utc": config.analysis_end_utc,
            "analysis_step_sec": config.analysis_step_sec,
            "corridor_width_m": round(config.corridor_width_m, 2),
            "corridor_sampling_step_m": round(config.corridor_sampling_step_m, 2),
            "trajectory_id": config.spacecraft_trajectory.trajectory_id,
            "trajectory_frame": str(config.spacecraft_trajectory.frame),
            "trajectory_source": config.spacecraft_trajectory.source_description,
            "trajectory_interpolation": config.spacecraft_trajectory.interpolation_method,
            "trajectory_hash": traj_hash,
            "elevation_hash": elev_hash,
            "grid_resolution_m": round(float(grid_resolution_m), 4),
            "grid_origin_x_m": round(float(grid_origin_x_m), 4),
            "grid_origin_y_m": round(float(grid_origin_y_m), 4),
            "elevation_shape": list(elevation_grid.shape) if elevation_grid is not None else None,
            "elevation_crs": "IAU_LUNAR_SOUTH_POLE_POLAR_STEREOGRAPHIC",
            "terrain_dataset_id": terrain_dataset_id,
            "communication_endpoints": endpoints_data,
            "constraints": constraints_data,
            "ephemeris_model_used": ephem_model_used,
            "illumination_source_used": illum_source_used,
            "algorithm_version": M4_ALGORITHM_VERSION,
        }
        config_hash = hashlib.sha256(
            json.dumps(config_payload, sort_keys=True).encode("utf-8")
        ).hexdigest()

        digest_payload = {
            "config_hash": config_hash,
            "min_distance_m": round(geom_result.min_distance_m, 3),
            "closest_approach_epoch": geom_result.closest_approach_epoch_utc,
            "corridor_coverage": round(corridor_result.spatial_coverage_fraction, 4),
            "target_clear_fraction": round(target_vis_result.fraction_clear, 4),
            "operational_windows_count": len(windows_result.candidate_windows),
            "total_compliant_hours": round(windows_result.total_compliant_duration_hours, 2),
        }
        sha256_digest = hashlib.sha256(
            json.dumps(digest_payload, sort_keys=True).encode("utf-8")
        ).hexdigest()

        timestamp_utc = computation_timestamp_utc or datetime.now(UTC).isoformat()

        effective_epochs = (geom_result.samples[0].epoch_utc, geom_result.samples[-1].epoch_utc)
        limitations = (
            f"Effective analysis interval: {effective_epochs[0]} to {effective_epochs[1]} "
            "(inclusive samples; clipped to available trajectory coverage). "
            "No coverage is inferred outside this interval.",
            "Spacecraft trajectory represents supplied reference kinematics; "
            "no real-time guidance, thrust dynamics, or flight control simulated.",
            "Terrain corridor samples use a supplied DEM only when provided; otherwise unknown. "
            "sub-resolution micro-roughness (<20m) unmodelled.",
            "Line-of-sight obstruction evaluated against spherical lunar body "
            "and sampled elevation horizon.",
            "Communication visibility assesses geometric line-of-sight only; "
            "radio frequency link budgets, antenna gains, and ground networks not evaluated.",
            "Operational windows denote geometric satisfaction of configured requirements; "
            "flight readiness certification requires authoritative mission engineering.",
        )

        provenance = MissionDesignProvenance(
            mission_id=config.mission_id,
            target_candidate_id=config.target_candidate_id,
            trajectory_id=config.spacecraft_trajectory.trajectory_id,
            terrain_dataset_id=terrain_dataset_id
            if elevation_grid is not None
            else "NONE_UNPROVIDED",
            coordinate_frame=CoordinateFrame.MOON_ME,
            ephemeris_model_used=ephem_model_used,
            terrain_source_used="EMPIRICAL_LOLA_20M"
            if elevation_grid is not None
            else "NONE_UNPROVIDED",
            illumination_source_used=illum_source_used,
            analysis_start_utc=config.analysis_start_utc,
            analysis_end_utc=config.analysis_end_utc,
            algorithm_version=M4_ALGORITHM_VERSION,
            configuration_hash=config_hash,
            sha256_digest=sha256_digest,
            computation_timestamp_utc=timestamp_utc,
            uncertainties_and_limitations=limitations,
        )

        return MissionDesignAnalysisResult(
            mission_id=config.mission_id,
            mission_name=config.mission_name,
            geometry=geom_result,
            approach_corridor=corridor_result,
            target_visibility=target_vis_result,
            communication=tuple(comm_results),
            operational_windows=windows_result,
            illumination=illumination_result,
            provenance=provenance,
        )
