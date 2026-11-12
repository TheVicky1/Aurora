"""Lunar and celestial reference frame registry."""

from __future__ import annotations

from simulator.geometry.contracts import CoordinateTransformError

# Canonical Reference Body Radius
LUNAR_REFERENCE_RADIUS_M = 1_737_400.0
LUNAR_REFERENCE_RADIUS_KM = 1_737.4

# Canonical Frame Constants
FRAME_J2000 = "J2000"
FRAME_MOON_ME = "MOON_ME"
FRAME_MOON_PA = "MOON_PA"
FRAME_IAU_MOON = "IAU_MOON"

SUPPORTED_FRAMES: tuple[str, ...] = (
    FRAME_J2000,
    FRAME_MOON_ME,
    FRAME_MOON_PA,
    FRAME_IAU_MOON,
)


def validate_supported_frame(frame_name: str) -> str:
    """Validate that `frame_name` is recognized by Aurora G4."""
    norm = frame_name.strip().upper()
    if norm not in SUPPORTED_FRAMES:
        raise CoordinateTransformError(
            f"Unsupported reference frame '{frame_name}'. "
            f"Supported frames are: {', '.join(SUPPORTED_FRAMES)}"
        )
    return norm
