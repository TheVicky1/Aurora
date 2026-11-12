"""Lunar physical libration and body orientation services."""

from __future__ import annotations

from simulator.geometry.contracts import (
    ScientificProvenance,
    StrictGeometryModel,
)
from simulator.geometry.frames.registry import FRAME_J2000, FRAME_MOON_ME, LUNAR_REFERENCE_RADIUS_M
from simulator.geometry.spice.client import SpiceClient
from simulator.geometry.spice.manager import KernelManager


class LunarOrientationResult(StrictGeometryModel):
    """Orientation of the Moon's body-fixed frame relative to inertial space."""

    epoch_utc: str
    ephemeris_time_et: float
    base_frame: str
    target_frame: str
    rotation_matrix: tuple[
        tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]
    ]
    pole_vector_inertial: tuple[float, float, float]
    provenance: ScientificProvenance


class LunarOrientationService:
    """Calculates high-precision lunar physical libration and body orientation."""

    def __init__(self, manager: KernelManager | None = None) -> None:
        self._manager = manager or KernelManager()
        self._client = SpiceClient()

    def get_orientation(
        self,
        et: float,
        *,
        target_frame: str = FRAME_MOON_ME,
        base_frame: str = FRAME_J2000,
    ) -> LunarOrientationResult:
        """Calculate the 3x3 rotation matrix from base_frame to target_frame at epoch ET."""
        if not self._manager.is_loaded:
            self._manager.load_kernels()

        self._manager.validate_epoch_coverage(et)

        # 3x3 transformation matrix from J2000 to MOON_ME
        rot = self._client.pxform(base_frame, target_frame, et)
        matrix = (
            (rot[0][0], rot[0][1], rot[0][2]),
            (rot[1][0], rot[1][1], rot[1][2]),
            (rot[2][0], rot[2][1], rot[2][2]),
        )

        # The Z-axis of MOON_ME expressed in base_frame (inertial pole vector)
        # Z_inertial = R^T * [0, 0, 1]^T = (R[0][2], R[1][2], R[2][2])
        # Or directly pxform(target_frame, base_frame, et) applied to [0, 0, 1]
        inv_rot = self._client.pxform(target_frame, base_frame, et)
        pole_vec = (inv_rot[0][2], inv_rot[1][2], inv_rot[2][2])

        epoch_utc = self._client.et2utc(et, "ISOC", 3)
        if not epoch_utc.endswith("Z"):
            epoch_utc += "Z"

        prov = ScientificProvenance(
            manifest_id=self._manager.manifest.manifest_id,
            manifest_sha256=self._manager.manifest.manifest_sha256,
            calculation_epoch_utc=epoch_utc,
            ephemeris_time_et=et,
            reference_frame=target_frame,
            aberration_correction="NONE",
            reference_body="MOON",
            reference_radius_m=LUNAR_REFERENCE_RADIUS_M,
            calculation_method="SPICE pxform / Euler angles via DE421 physical librations",
            kernels_used=self._manager.loaded_kernel_names,
        )

        return LunarOrientationResult(
            epoch_utc=epoch_utc,
            ephemeris_time_et=et,
            base_frame=base_frame,
            target_frame=target_frame,
            rotation_matrix=matrix,
            pole_vector_inertial=pole_vec,
            provenance=prov,
        )
