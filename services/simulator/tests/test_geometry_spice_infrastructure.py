"""Unit and regression tests for G4.1 SPICE Infrastructure."""

from __future__ import annotations

from pathlib import Path

import pytest

from simulator.geometry.contracts import (
    EphemerisCoverageError,
    KernelConfigurationError,
    KernelDependencyError,
    KernelIntegrityError,
    KernelMetadata,
)
from simulator.geometry.spice import (
    KernelManager,
    SpiceClient,
    build_canonical_g4_manifest,
    compute_manifest_sha256,
    validate_kernel_dependencies,
    validate_kernel_file,
)


def test_canonical_manifest_integrity() -> None:
    """Verify that canonical G4 manifest has correct metadata, stages, and self-hash."""
    manifest = build_canonical_g4_manifest()
    assert manifest.manifest_id == "AURORA-G4-SPICE-BASELINE-DE421"
    assert len(manifest.kernels) == 5

    # Verify strictly monotonic stages
    stages = [k.load_stage for k in manifest.kernels]
    assert stages == [0, 1, 2, 3, 4]

    # Verify manifest SHA-256 matches computed hash
    computed_hash = compute_manifest_sha256(manifest.kernels)
    assert manifest.manifest_sha256 == computed_hash


def test_kernel_manager_lifecycle_and_coverage() -> None:
    """Verify deterministic loading, SPICE pool state, coverage window, and unloading."""
    client = SpiceClient()
    manager = KernelManager(client=client)

    assert not manager.is_loaded
    assert manager.loaded_kernel_names == ()

    with manager:
        assert manager.is_loaded
        assert len(manager.loaded_kernel_names) == 5
        assert manager.loaded_kernel_names[0] == "naif0012.tls"
        assert manager.loaded_kernel_names[-1] == "de421.bsp"

        # Check SPICE pool count
        assert client.ktotal("ALL") >= 5

        # Inspect coverage
        cov = manager.get_coverage()
        assert cov.covered is True
        assert cov.active_kernel_count == 5
        assert "1899" in cov.start_utc or "1900" in cov.start_utc
        assert "2050" in cov.end_utc

        # Valid epoch should pass
        et_2027 = client.str2et("2027-01-01T12:00:00Z")
        manager.validate_epoch_coverage(et_2027)

        # Epoch far outside coverage must raise EphemerisCoverageError
        et_out_future = client.str2et("2150-01-01T00:00:00Z")
        with pytest.raises(EphemerisCoverageError) as exc_future:
            manager.validate_epoch_coverage(et_out_future)
        assert "outside supported ephemeris coverage" in str(exc_future.value)

        et_out_past = client.str2et("1850-01-01T00:00:00Z")
        with pytest.raises(EphemerisCoverageError) as exc_past:
            manager.validate_epoch_coverage(et_out_past)
        assert "outside supported ephemeris coverage" in str(exc_past.value)

    # After exit, pool must be cleared
    assert not manager.is_loaded
    assert manager.loaded_kernel_names == ()
    assert client.ktotal("ALL") == 0


def test_validator_fails_closed_on_missing_file(tmp_path: Path) -> None:
    """Validator must raise KernelConfigurationError if kernel file is missing."""
    dummy_meta = KernelMetadata(
        name="missing.tls",
        role="LSK",
        relative_path="data/kernels/lsk/missing.tls",
        sha256="0" * 64,
        file_bytes=100,
        source_url="https://example.com/missing.tls",
        description="Missing kernel",
        load_stage=0,
    )
    with pytest.raises(KernelConfigurationError) as exc:
        validate_kernel_file(dummy_meta, tmp_path)
    assert "Missing required SPICE kernel" in str(exc.value)


def test_validator_fails_closed_on_size_mismatch(tmp_path: Path) -> None:
    """Validator must raise KernelIntegrityError if file size differs."""
    k_dir = tmp_path / "data/kernels/lsk"
    k_dir.mkdir(parents=True)
    k_file = k_dir / "bad_size.tls"
    k_file.write_bytes(b"short content")

    meta = KernelMetadata(
        name="bad_size.tls",
        role="LSK",
        relative_path="data/kernels/lsk/bad_size.tls",
        sha256="0" * 64,
        file_bytes=1000,
        source_url="https://example.com",
        description="Size test",
        load_stage=0,
    )
    with pytest.raises(KernelIntegrityError) as exc:
        validate_kernel_file(meta, tmp_path)
    assert "Kernel size mismatch" in str(exc.value)


def test_validator_fails_closed_on_corrupt_header(tmp_path: Path) -> None:
    """Validator must raise KernelIntegrityError if magic header is wrong."""
    k_dir = tmp_path / "data/kernels/lsk"
    k_dir.mkdir(parents=True)
    k_file = k_dir / "bad_magic.tls"
    # Write 10 bytes that do not start with KPL/LSK
    k_file.write_bytes(b"CORRUPT_MAGIC_TEXT")

    meta = KernelMetadata(
        name="bad_magic.tls",
        role="LSK",
        relative_path="data/kernels/lsk/bad_magic.tls",
        sha256="0" * 64,
        file_bytes=len(b"CORRUPT_MAGIC_TEXT"),
        source_url="https://example.com",
        description="Magic header test",
        load_stage=0,
    )
    with pytest.raises(KernelIntegrityError) as exc:
        validate_kernel_file(meta, tmp_path)
    assert "Corrupted or invalid SPICE header" in str(exc.value)


def test_validator_fails_closed_on_sha256_mismatch(tmp_path: Path) -> None:
    """Validator must raise KernelIntegrityError if hash does not match."""
    k_dir = tmp_path / "data/kernels/lsk"
    k_dir.mkdir(parents=True)
    k_file = k_dir / "bad_hash.tls"
    content = b"KPL/LSK\n\nLEAPSECOND DATA HERE"
    k_file.write_bytes(content)

    meta = KernelMetadata(
        name="bad_hash.tls",
        role="LSK",
        relative_path="data/kernels/lsk/bad_hash.tls",
        sha256="f" * 64,  # incorrect hash
        file_bytes=len(content),
        source_url="https://example.com",
        description="Hash mismatch test",
        load_stage=0,
    )
    with pytest.raises(KernelIntegrityError) as exc:
        validate_kernel_file(meta, tmp_path)
    assert "SHA-256 checksum failure" in str(exc.value)


def test_validate_kernel_dependencies() -> None:
    """Verify that dependencies are checked before loading."""
    meta = KernelMetadata(
        name="dependent.tf",
        role="FK",
        relative_path="data/kernels/fk/dependent.tf",
        sha256="0" * 64,
        file_bytes=100,
        source_url="https://example.com",
        description="Dep test",
        load_stage=2,
        dependencies=("naif0012.tls", "pck00010.tpc"),
    )

    # Missing dependencies
    with pytest.raises(KernelDependencyError) as exc:
        validate_kernel_dependencies(meta, {"naif0012.tls"})
    assert "requires dependency 'pck00010.tpc'" in str(exc.value)

    # All dependencies satisfied
    validate_kernel_dependencies(meta, {"naif0012.tls", "pck00010.tpc"})
