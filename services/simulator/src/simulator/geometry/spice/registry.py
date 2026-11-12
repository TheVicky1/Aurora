"""Authoritative SPICE kernel registry and canonical G4 baseline constellation."""

from __future__ import annotations

from simulator.geometry.contracts import KernelManifest, KernelMetadata
from simulator.geometry.spice.manifest import compute_manifest_sha256

# Authoritative G4 Baseline SPICE Kernels
CANONICAL_G4_KERNELS: tuple[KernelMetadata, ...] = (
    KernelMetadata(
        name="naif0012.tls",
        role="LSK",
        relative_path="data/kernels/lsk/naif0012.tls",
        sha256="678e32bdb5a744117a467cd9601cd6b373f0e9bc9bbde1371d5eee39600a039b",
        file_bytes=5257,
        source_url="https://naif.jpl.nasa.gov/pub/naif/generic_kernels/lsk/naif0012.tls",
        description="Official NAIF leapseconds kernel through 2026+ epochs",
        load_stage=0,
        dependencies=(),
        coverage_start_utc="1970-01-01T00:00:00Z",
        coverage_end_utc="2050-12-31T23:59:59Z",
    ),
    KernelMetadata(
        name="pck00010.tpc",
        role="PCK",
        relative_path="data/kernels/pck/pck00010.tpc",
        sha256="59468328349aa730d18bf1f8d7e86efe6e40b75dfb921908f99321b3a7a701d2",
        file_bytes=126143,
        source_url="https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/pck00010.tpc",
        description="Standard IAU planetary constants and body orientation models",
        load_stage=1,
        dependencies=("naif0012.tls",),
        coverage_start_utc="1900-01-01T00:00:00Z",
        coverage_end_utc="2050-12-31T23:59:59Z",
    ),
    KernelMetadata(
        name="moon_080317.tf",
        role="FK",
        relative_path="data/kernels/fk/moon_080317.tf",
        sha256="78732477b96f9863e7b0d65bcee3c22b8707ca5ed0db56d1173319cb2e8c7993",
        file_bytes=21437,
        source_url="https://naif.jpl.nasa.gov/pub/naif/generic_kernels/fk/satellites/moon_080317.tf",
        description="Lunar body-fixed frames defining MOON_ME, MOON_PA, and IAU_MOON",
        load_stage=2,
        dependencies=("naif0012.tls", "pck00010.tpc"),
        coverage_start_utc="1900-01-01T00:00:00Z",
        coverage_end_utc="2050-12-31T23:59:59Z",
    ),
    KernelMetadata(
        name="moon_pa_de421_1900-2050.bpc",
        role="PCK",
        relative_path="data/kernels/pck/moon_pa_de421_1900-2050.bpc",
        sha256="656f90616403d75a75f0cd6c8830fc5b44f8cb4facb5ccb8915e752b397520cf",
        file_bytes=1770496,
        source_url="https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/moon_pa_de421_1900-2050.bpc",
        description="High-precision JPL DE421 lunar physical librations (1900-2050)",
        load_stage=3,
        dependencies=("naif0012.tls", "moon_080317.tf"),
        coverage_start_utc="1900-01-01T00:00:00Z",
        coverage_end_utc="2050-12-31T00:00:00Z",
    ),
    KernelMetadata(
        name="de421.bsp",
        role="SPK",
        relative_path="data/kernels/spk/de421.bsp",
        sha256="08b20db2ae22488650641c5a9033e5bfda4b1c4b440cfeaf20f621cfa18ecdb3",
        file_bytes=16790528,
        source_url="https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/a_old_versions/de421.bsp",
        description="JPL DE421 planetary ephemeris for Earth, Moon, and Sun",
        load_stage=4,
        dependencies=("naif0012.tls", "moon_pa_de421_1900-2050.bpc"),
        coverage_start_utc="1900-01-01T00:00:00Z",
        coverage_end_utc="2050-12-31T00:00:00Z",
    ),
)


def build_canonical_g4_manifest() -> KernelManifest:
    """Build the official, cryptographically pinned G4 baseline KernelManifest."""
    manifest_sha256 = compute_manifest_sha256(CANONICAL_G4_KERNELS)
    return KernelManifest(
        manifest_id="AURORA-G4-SPICE-BASELINE-DE421",
        manifest_version="1.0.0",
        manifest_sha256=manifest_sha256,
        description="Authoritative G4 lunar solar geometry ephemeris baseline (1900-2050)",
        kernels=CANONICAL_G4_KERNELS,
        supported_start_utc="1900-01-01T00:00:00Z",
        supported_end_utc="2050-12-31T00:00:00Z",
        created_at_utc="2026-11-12T00:00:00Z",
    )
