"""High-precision time conversions between UTC and SPICE Ephemeris Time (ET)."""

from __future__ import annotations

import re

from simulator.geometry.contracts import GeometryError
from simulator.geometry.spice.client import SpiceClient
from simulator.geometry.spice.manager import KernelManager

# Strict ISO-8601 UTC timestamp regex
UTC_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?$")


class TimeConverter:
    """Manages validated, leap-second-aware UTC <-> ET transformations."""

    def __init__(self, manager: KernelManager | None = None) -> None:
        self._manager = manager or KernelManager()
        self._client = SpiceClient()

    def utc_to_et(self, utc_str: str, *, validate_coverage: bool = True) -> float:
        """Convert a UTC ISO-8601 timestamp string to SPICE Ephemeris Time (ET).

        ET is expressed as TDB seconds past the J2000 epoch (2000-01-01T12:00:00 TDB).
        """
        if not isinstance(utc_str, str) or not UTC_PATTERN.match(utc_str.strip()):
            raise GeometryError(
                f"Invalid UTC timestamp format: '{utc_str}'. "
                "Must be an ISO-8601 format (e.g. '2027-01-01T12:00:00Z').",
                error_code="INVALID_TIME_FORMAT",
            )

        clean_utc = utc_str.strip()
        # Ensure kernels are loaded
        if not self._manager.is_loaded:
            self._manager.load_kernels()

        et = self._client.str2et(clean_utc)

        if validate_coverage:
            self._manager.validate_epoch_coverage(et)

        return et

    def et_to_utc(self, et: float, *, precision: int = 3) -> str:
        """Convert SPICE Ephemeris Time (ET) to an ISO-8601 UTC string."""
        if not self._manager.is_loaded:
            self._manager.load_kernels()

        utc_raw = self._client.et2utc(et, "ISOC", precision)
        # Ensure standard trailing 'Z' if not present
        if not utc_raw.endswith("Z"):
            utc_raw += "Z"
        return utc_raw

    def round_trip_error_seconds(self, utc_str: str) -> float:
        """Measure round-trip time conversion residual (UTC -> ET -> UTC -> ET)."""
        et_initial = self.utc_to_et(utc_str)
        utc_recov = self.et_to_utc(et_initial)
        et_recov = self.utc_to_et(utc_recov)
        return abs(et_initial - et_recov)
