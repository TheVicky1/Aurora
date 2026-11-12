"""Deterministic kernel loading, lifecycle management, and coverage inspection."""

from __future__ import annotations

from pathlib import Path
from threading import RLock
from typing import Self

from simulator.geometry.contracts import (
    EphemerisCoverage,
    EphemerisCoverageError,
    KernelConfigurationError,
    KernelManifest,
)
from simulator.geometry.spice.client import SpiceClient
from simulator.geometry.spice.registry import build_canonical_g4_manifest
from simulator.geometry.spice.validator import validate_kernel_dependencies, validate_kernel_file

_MANAGER_LOCK = RLock()


def default_kernel_base_dir() -> Path:
    """Resolve the canonical base directory for SPICE kernels in the Aurora workspace."""
    # Start from current working directory or traverse upward to find data/kernels
    cwd = Path.cwd().resolve()
    for candidate in [cwd, cwd.parent, cwd.parent.parent]:
        if (candidate / "data" / "kernels").exists():
            return candidate
    return cwd


def are_canonical_kernels_staged(base_dir: Path | None = None) -> bool:
    """Check whether all canonical G4 SPICE kernels are staged on disk."""
    resolved_base = (base_dir or default_kernel_base_dir()).resolve()
    manifest = build_canonical_g4_manifest()
    return all((resolved_base / k.relative_path).is_file() for k in manifest.kernels)


class KernelManager:
    """Manages deterministic kernel loading, validation, and coverage inspection."""

    def __init__(
        self,
        manifest: KernelManifest | None = None,
        base_dir: Path | None = None,
        client: SpiceClient | None = None,
    ) -> None:
        self._manifest = manifest or build_canonical_g4_manifest()
        self._base_dir = (base_dir or default_kernel_base_dir()).resolve()
        self._client = client or SpiceClient()
        self._loaded_kernels: list[str] = []
        self._is_loaded = False
        self._coverage_cache: EphemerisCoverage | None = None

    @property
    def are_kernels_staged(self) -> bool:
        """Check whether all canonical kernels defined in the manifest are present on disk."""
        return all((self._base_dir / k.relative_path).is_file() for k in self._manifest.kernels)

    @property
    def manifest(self) -> KernelManifest:
        """The active, cryptographically pinned KernelManifest."""
        return self._manifest

    @property
    def is_loaded(self) -> bool:
        """Whether the kernel manager currently has kernels loaded in the SPICE pool."""
        return self._is_loaded

    @property
    def loaded_kernel_names(self) -> tuple[str, ...]:
        """Tuple of kernel names currently loaded in deterministic order."""
        return tuple(self._loaded_kernels)

    def load_kernels(self) -> None:
        """Validate and load all manifest kernels in strictly monotonic stage order.

        Loading sequence:
        Stage 0: LSK (leapseconds)
        Stage 1: Text PCK (planetary constants)
        Stage 2: FK (frame kernel)
        Stage 3: Binary PCK (lunar physical librations)
        Stage 4: SPK (planetary ephemeris)

        Rolls back partially loaded kernels if any failure occurs during loading.
        """
        with _MANAGER_LOCK:
            if self._is_loaded:
                return

            # Sort strictly by monotonic load_stage, then name
            sorted_kernels = sorted(self._manifest.kernels, key=lambda k: (k.load_stage, k.name))
            loaded_set: set[str] = set()

            try:
                for k in sorted_kernels:
                    # 1. Verify dependencies before loading
                    validate_kernel_dependencies(k, loaded_set)

                    # 2. Cryptographic and magic header validation
                    file_path = validate_kernel_file(k, self._base_dir)

                    # 3. Load into SPICE pool
                    self._client.furnsh(str(file_path))
                    self._loaded_kernels.append(k.name)
                    loaded_set.add(k.name)

                self._is_loaded = True
            except Exception:
                # Rollback all loaded state to guarantee uncorrupted SPICE pool
                self.unload_kernels()
                raise

    def unload_kernels(self) -> None:
        """Unload all kernels and reset the SPICE pool."""
        with _MANAGER_LOCK:
            self._client.kclear()
            self._loaded_kernels.clear()
            self._is_loaded = False
            self._coverage_cache = None

    def __enter__(self) -> Self:
        self.load_kernels()
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.unload_kernels()

    def get_coverage(self) -> EphemerisCoverage:
        """Inspect and return the intersection of continuous coverage across ephemeris kernels."""
        with _MANAGER_LOCK:
            if self._coverage_cache is not None:
                return self._coverage_cache

            if not self._is_loaded:
                self.load_kernels()

            # Look up SPK and Binary PCK coverage
            spk_meta = next((k for k in self._manifest.kernels if k.role == "SPK"), None)
            bpck_meta = next(
                (k for k in self._manifest.kernels if k.role == "PCK" and k.name.endswith(".bpc")),
                None,
            )

            if not spk_meta or not bpck_meta:
                raise KernelConfigurationError(
                    "Manifest lacks required SPK or binary PCK for coverage."
                )

            spk_path = str(self._base_dir / spk_meta.relative_path)
            bpck_path = str(self._base_dir / bpck_meta.relative_path)

            # Body 301 = Moon, Body 10 = Sun, Frame 31006 = MOON_PA_DE421 in binary PCK
            spk_moon_intervals = self._client.spk_coverage(spk_path, 301)
            spk_sun_intervals = self._client.spk_coverage(spk_path, 10)
            bpck_intervals = self._client.pck_coverage(bpck_path, 31006)

            if not spk_moon_intervals or not spk_sun_intervals or not bpck_intervals:
                raise EphemerisCoverageError(
                    "Missing coverage intervals for Moon (301), Sun (10), or PCK (31006)."
                )

            # Continuous coverage verification: reject configurations with internal gaps
            coverage_checks = [
                ("Moon ephemeris (SPK 301)", spk_moon_intervals),
                ("Sun ephemeris (SPK 10)", spk_sun_intervals),
                ("Lunar libration (PCK 31006)", bpck_intervals),
            ]
            for label, ivals in coverage_checks:
                for idx in range(len(ivals) - 1):
                    if ivals[idx][1] < ivals[idx + 1][0] - 1e-3:
                        raise EphemerisCoverageError(
                            f"Disjoint coverage gap detected in {label} between "
                            f"{ivals[idx][1]} and {ivals[idx + 1][0]} ET."
                        )

            # Intersection of continuous SPK Moon, SPK Sun, and binary PCK coverage windows
            start_et = max(spk_moon_intervals[0][0], spk_sun_intervals[0][0], bpck_intervals[0][0])
            end_et = min(spk_moon_intervals[-1][1], spk_sun_intervals[-1][1], bpck_intervals[-1][1])

            start_utc = self._client.et2utc(start_et, "ISOC", 3)
            end_utc = self._client.et2utc(end_et, "ISOC", 3)

            self._coverage_cache = EphemerisCoverage(
                covered=True,
                start_utc=start_utc,
                end_utc=end_utc,
                start_et=start_et,
                end_et=end_et,
                active_kernel_count=len(self._loaded_kernels),
            )
            return self._coverage_cache

    def validate_epoch_coverage(self, et: float) -> None:
        """Verify that an ephemeris epoch falls strictly within active kernel coverage."""
        with _MANAGER_LOCK:
            cov = self.get_coverage()
            if et < cov.start_et or et > cov.end_et:
                req_utc = self._client.et2utc(et, "ISOC", 3)
                raise EphemerisCoverageError(
                    f"Requested epoch {req_utc} (ET={et:.3f}) falls outside supported "
                    f"ephemeris coverage [{cov.start_utc} to {cov.end_utc}]."
                )
