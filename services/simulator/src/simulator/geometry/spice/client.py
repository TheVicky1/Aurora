"""Thread-safe, controlled internal client wrapper around CSPICE / SpiceyPy."""

from __future__ import annotations

from threading import RLock

import spiceypy

from simulator.geometry.contracts import SpiceExecutionError

_SPICE_LOCK = RLock()


class SpiceClient:
    """Thread-safe interface for low-level SPICE operations."""

    def __init__(self) -> None:
        self._lock = _SPICE_LOCK

    @property
    def lock(self) -> RLock:
        """Global re-entrant lock protecting CSPICE shared memory state."""
        return self._lock

    def furnsh(self, path: str) -> None:
        """Load a single SPICE kernel into the kernel pool."""
        with self._lock:
            try:
                spiceypy.furnsh(path)
            except Exception as err:
                raise SpiceExecutionError(f"furnsh failed for '{path}': {err}") from err

    def unload(self, path: str) -> None:
        """Unload a single SPICE kernel from the kernel pool."""
        with self._lock:
            try:
                spiceypy.unload(path)
            except Exception as err:
                raise SpiceExecutionError(f"unload failed for '{path}': {err}") from err

    def kclear(self) -> None:
        """Clear the entire SPICE kernel pool and reset all kernel state."""
        with self._lock:
            try:
                spiceypy.kclear()
            except Exception as err:
                raise SpiceExecutionError(f"kclear failed: {err}") from err

    def ktotal(self, kind: str = "ALL") -> int:
        """Return the count of currently loaded kernels matching `kind`."""
        with self._lock:
            try:
                return spiceypy.ktotal(kind)
            except Exception as err:
                raise SpiceExecutionError(f"ktotal failed: {err}") from err

    def str2et(self, utc_str: str) -> float:
        """Convert a UTC ISO string to Ephemeris Time (ET, TDB seconds past J2000)."""
        with self._lock:
            try:
                return float(spiceypy.str2et(utc_str))
            except Exception as err:
                raise SpiceExecutionError(f"str2et failed for '{utc_str}': {err}") from err

    def et2utc(self, et: float, fmt: str = "ISOC", prec: int = 3) -> str:
        """Convert Ephemeris Time (ET) to an ISO-8601 UTC string."""
        with self._lock:
            try:
                return str(spiceypy.et2utc(et, fmt, prec))
            except Exception as err:
                raise SpiceExecutionError(f"et2utc failed for ET={et}: {err}") from err

    def pxform(self, from_frame: str, to_frame: str, et: float) -> list[list[float]]:
        """Return 3x3 coordinate rotation matrix from `from_frame` to `to_frame` at epoch `et`."""
        with self._lock:
            try:
                mat = spiceypy.pxform(from_frame, to_frame, et)
                return [[float(mat[r][c]) for c in range(3)] for r in range(3)]
            except Exception as err:
                raise SpiceExecutionError(
                    f"pxform({from_frame}->{to_frame}, et={et}) failed: {err}"
                ) from err

    def sxform(self, from_frame: str, to_frame: str, et: float) -> list[list[float]]:
        """Return 6x6 state transformation matrix from `from_frame` to `to_frame` at epoch `et`."""
        with self._lock:
            try:
                mat = spiceypy.sxform(from_frame, to_frame, et)
                return [[float(mat[r][c]) for c in range(6)] for r in range(6)]
            except Exception as err:
                raise SpiceExecutionError(
                    f"sxform({from_frame}->{to_frame}, et={et}) failed: {err}"
                ) from err

    def spkpos(
        self,
        targ: str,
        et: float,
        ref: str,
        abcorr: str,
        obs: str,
    ) -> tuple[tuple[float, float, float], float]:
        """Compute position vector of `targ` relative to `obs` in reference frame `ref`."""
        with self._lock:
            try:
                pos, lt = spiceypy.spkpos(targ, et, ref, abcorr, obs)
                return (float(pos[0]), float(pos[1]), float(pos[2])), float(lt)
            except Exception as err:
                raise SpiceExecutionError(
                    f"spkpos(targ={targ}, obs={obs}, ref={ref}, et={et}) failed: {err}"
                ) from err

    def subslr(
        self,
        method: str,
        target: str,
        et: float,
        fixref: str,
        abcorr: str,
        obs: str,
    ) -> tuple[tuple[float, float, float], float, tuple[float, float, float]]:
        """Compute subsolar point coordinates on the target body."""
        with self._lock:
            try:
                sub_pt, trgepc, srfvec = spiceypy.subslr(method, target, et, fixref, abcorr, obs)
                pt = (float(sub_pt[0]), float(sub_pt[1]), float(sub_pt[2]))
                vec = (float(srfvec[0]), float(srfvec[1]), float(srfvec[2]))
                return pt, float(trgepc), vec
            except Exception as err:
                raise SpiceExecutionError(
                    f"subslr(target={target}, fixref={fixref}, et={et}) failed: {err}"
                ) from err

    def subpnt(
        self,
        method: str,
        target: str,
        et: float,
        fixref: str,
        abcorr: str,
        obs: str,
    ) -> tuple[tuple[float, float, float], float, tuple[float, float, float]]:
        """Compute sub-observer point coordinates on the target body."""
        with self._lock:
            try:
                sub_pt, trgepc, srfvec = spiceypy.subpnt(method, target, et, fixref, abcorr, obs)
                pt = (float(sub_pt[0]), float(sub_pt[1]), float(sub_pt[2]))
                vec = (float(srfvec[0]), float(srfvec[1]), float(srfvec[2]))
                return pt, float(trgepc), vec
            except Exception as err:
                raise SpiceExecutionError(
                    f"subpnt(target={target}, obs={obs}, fixref={fixref}, et={et}) failed: {err}"
                ) from err

    def reclat(self, rect: tuple[float, float, float]) -> tuple[float, float, float]:
        """Convert rectangular Cartesian coordinates to latitudinal (radius, lon_rad, lat_rad)."""
        with self._lock:
            try:
                r, lon, lat = spiceypy.reclat(rect)
                return float(r), float(lon), float(lat)
            except Exception as err:
                raise SpiceExecutionError(f"reclat failed for {rect}: {err}") from err

    def latrec(self, radius: float, lon_rad: float, lat_rad: float) -> tuple[float, float, float]:
        """Convert latitudinal coordinates (radius, lon_rad, lat_rad) to Cartesian (x, y, z)."""
        with self._lock:
            try:
                xyz = spiceypy.latrec(radius, lon_rad, lat_rad)
                return float(xyz[0]), float(xyz[1]), float(xyz[2])
            except Exception as err:
                raise SpiceExecutionError(
                    f"latrec(r={radius}, lon={lon_rad}, lat={lat_rad}) failed: {err}"
                ) from err

    def spk_coverage(self, spk_path: str, body_id: int) -> list[tuple[float, float]]:
        """Return list of (start_et, end_et) coverage intervals for `body_id` in an SPK file."""
        with self._lock:
            try:
                cov = spiceypy.spkcov(spk_path, body_id)
                n = spiceypy.wncard(cov)
                intervals: list[tuple[float, float]] = []
                for i in range(n):
                    s, e = spiceypy.wnfetd(cov, i)
                    intervals.append((float(s), float(e)))
                return intervals
            except Exception as err:
                raise SpiceExecutionError(
                    f"spk_coverage failed for {spk_path}, id={body_id}: {err}"
                ) from err

    def pck_coverage(self, pck_path: str, body_id: int) -> list[tuple[float, float]]:
        """Return list of (start_et, end_et) coverage intervals for `body_id` in a binary PCK."""
        with self._lock:
            try:
                cov = spiceypy.pckcov(pck_path, body_id)
                n = spiceypy.wncard(cov)
                intervals: list[tuple[float, float]] = []
                for i in range(n):
                    s, e = spiceypy.wnfetd(cov, i)
                    intervals.append((float(s), float(e)))
                return intervals
            except Exception as err:
                raise SpiceExecutionError(
                    f"pck_coverage failed for {pck_path}, id={body_id}: {err}"
                ) from err
