"""M1 synthetic-only lifecycle, snapshot, mapping, and support regressions."""

from __future__ import annotations

import threading
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from rasterio.transform import Affine, from_origin

import simulator.terrain_adapter.snapshot as snapshot_module
from simulator.contracts import LunarCoordinate
from simulator.data_validation.integrity import sha256_file
from simulator.data_validation.manifests import (
    AcquisitionStatus,
    DatasetCategory,
    FileInformation,
    Governance,
    Provenance,
    RedistributionStatus,
    ScientificMetadata,
    SpatialMetadata,
    TerrainDatasetManifest,
    UsageStatus,
    VerificationStatus,
)
from simulator.data_validation.models import CoverageState, PixelRegistration
from simulator.horizon.engine import HorizonRequestError
from simulator.horizon.models import HorizonProfileResult, HorizonRequest
from simulator.terrain_adapter.binding import (
    SYNTHETIC_COORDINATE_MODEL,
    BindingState,
    SyntheticBindingError,
    SyntheticRasterBinding,
    SyntheticRasterLease,
)
from simulator.terrain_adapter.provider import (
    RegisteredRasterTerrainProvider,
    SyntheticAdapterError,
)
from simulator.terrain_adapter.service import (
    SyntheticHorizonApplicationService,
    SyntheticHorizonServiceError,
)
from simulator.terrain_adapter.snapshot import SyntheticRasterSnapshot, SyntheticSnapshotError
from tests.terrain_factory import write_raster


class Resolver:
    """Mutable test seam representing injected application-owned authority."""

    def __init__(self, manifests: dict[str, TerrainDatasetManifest]) -> None:
        self.manifests = manifests

    def resolve(self, manifest_id: str) -> TerrainDatasetManifest | None:
        return self.manifests.get(manifest_id)


def _manifest(path: Path, root: Path, **changes: object) -> TerrainDatasetManifest:
    values: dict[str, object] = {
        "schema_version": 1,
        "dataset_id": "synthetic-grid",
        "name": "Synthetic grid",
        "version": "v1",
        "provider": "Aurora",
        "product_identifier": "fixture",
        "description": "M1 fixture",
        "category": DatasetCategory.ELEVATION,
        "spatial": SpatialMetadata(
            "synthetic",
            SYNTHETIC_COORDINATE_MODEL,
            None,
            "synthetic",
            "degrees",
            None,
            PixelRegistration.AREA,
            (0.01, 0.01),
            10,
            4,
        ),
        "file": FileInformation(
            str(path.relative_to(root)),
            "GTiff",
            path.stat().st_size,
            sha256_file(path),
            "nan",
            "float32",
        ),
        "scientific": ScientificMetadata("m"),
        "provenance": Provenance("synthetic://fixture", None, None, (), {}, None, None),
        "governance": Governance(
            UsageStatus.APPROVED,
            RedistributionStatus.PRIVATE_ONLY,
            AcquisitionStatus.AVAILABLE_LOCALLY,
            VerificationStatus.STRUCTURALLY_VALIDATED,
        ),
        "synthetic": True,
    }
    values.update(changes)
    return TerrainDatasetManifest(**values)


def _fixture(
    tmp_path: Path, values: np.ndarray | None = None
) -> tuple[Path, TerrainDatasetManifest]:
    path = write_raster(
        tmp_path / "grid.tif",
        values if values is not None else np.full((4, 10), 100.0),
        transform=from_origin(-0.01, 0.01, 0.01, 0.01),
        crs="EPSG:4326",
    )
    return path, _manifest(path, tmp_path)


def _request(azimuths: tuple[float, ...] = (90.0,)) -> HorizonRequest:
    return HorizonRequest(
        LunarCoordinate(latitude_deg=0.0, longitude_deg=0.0), 0.0, azimuths, 1_000.0, 500.0
    )


def _provider(
    path: Path, root: Path
) -> tuple[RegisteredRasterTerrainProvider, SyntheticRasterSnapshot]:
    binding = SyntheticRasterBinding.from_manifest(_manifest(path, root))
    snapshot = SyntheticRasterSnapshot(binding, root, root)
    snapshot.create()
    return RegisteredRasterTerrainProvider(
        binding, SyntheticRasterLease(binding), snapshot
    ), snapshot


def test_service_produces_complete_d1_result_and_invalidates_provider(tmp_path: Path) -> None:
    providers: list[RegisteredRasterTerrainProvider] = []

    def factory(binding, lease, snapshot):
        provider = RegisteredRasterTerrainProvider(binding, lease, snapshot)
        providers.append(provider)
        return provider

    path, manifest = _fixture(tmp_path)
    service = SyntheticHorizonApplicationService(
        Resolver({manifest.dataset_id: manifest}),
        tmp_path,
        temporary_parent=tmp_path,
        provider_factory=factory,
    )
    result = service.calculate(manifest_id=manifest.dataset_id, request=_request((89.0, 90.0)))
    assert all(direction.coverage == CoverageState.COMPLETE for direction in result.directions)
    assert len(providers) == 1
    with pytest.raises(SyntheticBindingError, match="invalidated"):
        providers[0].samples_for_ray(_request().observer, 90.0, 1_000.0, 500.0)
    assert path.exists()


def test_each_service_call_has_distinct_provider_binding_and_snapshot(tmp_path: Path) -> None:
    observed: list[tuple[RegisteredRasterTerrainProvider, SyntheticRasterLease, Path]] = []

    def factory(binding, lease, snapshot):
        provider = RegisteredRasterTerrainProvider(binding, lease, snapshot)
        observed.append((provider, lease, snapshot.path.parent))
        return provider

    path, manifest = _fixture(tmp_path)
    service = SyntheticHorizonApplicationService(
        Resolver({manifest.dataset_id: manifest}),
        tmp_path,
        temporary_parent=tmp_path,
        provider_factory=factory,
    )
    service.calculate(manifest_id=manifest.dataset_id, request=_request())
    service.calculate(manifest_id=manifest.dataset_id, request=_request())
    assert observed[0][0] is not observed[1][0]
    assert observed[0][1] is not observed[1][1]
    assert len({item[2] for item in observed}) == 2
    assert all(not location.exists() for _, _, location in observed)
    assert path.exists()


@pytest.mark.parametrize(
    "change",
    [
        {"synthetic": False},
        {"category": DatasetCategory.UNCERTAINTY},
        {
            "governance": Governance(
                UsageStatus.CANDIDATE,
                RedistributionStatus.PRIVATE_ONLY,
                AcquisitionStatus.AVAILABLE_LOCALLY,
                VerificationStatus.STRUCTURALLY_VALIDATED,
            )
        },
        {
            "governance": Governance(
                UsageStatus.APPROVED,
                RedistributionStatus.PRIVATE_ONLY,
                AcquisitionStatus.AVAILABLE_LOCALLY,
                VerificationStatus.UNVERIFIED,
            )
        },
        {"file": FileInformation("../grid.tif", "GTiff", 1, "0" * 64, "nan", "float32")},
        {"file": FileInformation(".", "GTiff", 1, "0" * 64, "nan", "float32")},
        {
            "spatial": replace(
                SpatialMetadata(
                    "synthetic",
                    SYNTHETIC_COORDINATE_MODEL,
                    None,
                    "synthetic",
                    "degrees",
                    None,
                    PixelRegistration.AREA,
                    (0.01, 0.01),
                    10,
                    4,
                ),
                width=None,
            )
        },
    ],
)
def test_ineligible_manifest_is_rejected_before_snapshot_creation(
    tmp_path: Path, change: dict[str, object]
) -> None:
    _, manifest = _fixture(tmp_path)
    invalid = replace(manifest, **change)
    service = SyntheticHorizonApplicationService(
        Resolver({invalid.dataset_id: invalid}), tmp_path, temporary_parent=tmp_path
    )
    with pytest.raises(SyntheticBindingError):
        service.calculate(manifest_id=invalid.dataset_id, request=_request())
    assert not list(tmp_path.glob("aurora-synthetic-*"))


def test_unknown_manifest_and_invalid_request_do_not_create_snapshot(tmp_path: Path) -> None:
    service = SyntheticHorizonApplicationService(Resolver({}), tmp_path, temporary_parent=tmp_path)
    with pytest.raises(SyntheticHorizonServiceError, match="unknown"):
        service.calculate(manifest_id="missing", request=_request())
    invalid = HorizonRequest(_request().observer, 0.0, (), 1_000.0, 500.0)
    with pytest.raises(HorizonRequestError):
        service.calculate(manifest_id="missing", request=invalid)
    assert not list(tmp_path.glob("aurora-synthetic-*"))


def test_snapshot_detects_hash_mismatch_and_is_removed(tmp_path: Path) -> None:
    path, manifest = _fixture(tmp_path)
    bad = replace(manifest, file=replace(manifest.file, sha256="0" * 64))
    service = SyntheticHorizonApplicationService(
        Resolver({bad.dataset_id: bad}), tmp_path, temporary_parent=tmp_path
    )
    with pytest.raises(SyntheticSnapshotError, match="checksum"):
        service.calculate(manifest_id=bad.dataset_id, request=_request())
    assert path.exists() and not list(tmp_path.glob("aurora-synthetic-*"))


def test_snapshot_detects_observable_source_identity_change(tmp_path: Path, monkeypatch) -> None:
    path, manifest = _fixture(tmp_path)
    binding = SyntheticRasterBinding.from_manifest(manifest)
    original_identity = snapshot_module._identity
    calls = 0

    def changed_identity(value):
        nonlocal calls
        calls += 1
        identity = original_identity(value)
        return replace(identity, modified_ns=identity.modified_ns + 1) if calls == 3 else identity

    monkeypatch.setattr(snapshot_module, "_identity", changed_identity)
    snapshot = SyntheticRasterSnapshot(binding, tmp_path, tmp_path)
    with pytest.raises(SyntheticSnapshotError, match="changed"):
        snapshot.create()
    snapshot.cleanup()
    assert path.exists() and not list(tmp_path.glob("aurora-synthetic-*"))


def test_provider_reads_verified_snapshot_and_rechecks_it_per_ray(tmp_path: Path) -> None:
    path, _ = _fixture(tmp_path)
    provider, snapshot = _provider(path, tmp_path)
    try:
        snapshot.path.write_bytes(b"tampered")
        with pytest.raises(SyntheticAdapterError, match="snapshot"):
            provider.samples_for_ray(_request().observer, 90.0, 1_000.0, 500.0)
    finally:
        provider.invalidate()
        snapshot.cleanup()


def test_nodata_becomes_partial_partition_and_not_clear_terrain(tmp_path: Path) -> None:
    values = np.full((4, 10), 100.0, dtype="float32")
    values[:2, 4] = np.nan
    path, _ = _fixture(tmp_path, values)
    provider, snapshot = _provider(path, tmp_path)
    try:
        support = provider.samples_for_ray(_request().observer, 90.0, 1_000.0, 500.0)
        assert support.coverage == CoverageState.PARTIAL
        assert [(item.start_m, item.end_m) for item in support.missing_intervals] == [
            (750.0, 1_000.0)
        ]
        assert [(item.start_m, item.end_m) for item in support.support_intervals] == [(0.0, 750.0)]
    finally:
        provider.invalidate()
        snapshot.cleanup()


def test_non_integral_endpoint_grid_partitions_exact_requested_range(tmp_path: Path) -> None:
    path, _ = _fixture(tmp_path)
    provider, snapshot = _provider(path, tmp_path)
    try:
        support = provider.samples_for_ray(_request().observer, 90.0, 900.0, 500.0)
        assert [sample.distance_m for sample in support.samples] == [500.0, 900.0]
        assert [(item.start_m, item.end_m) for item in support.support_intervals] == [(0.0, 900.0)]
        assert support.coverage == CoverageState.COMPLETE
    finally:
        provider.invalidate()
        snapshot.cleanup()


def test_out_of_bounds_is_missing_evidence_not_coordinate_transform_failure(tmp_path: Path) -> None:
    path, _ = _fixture(tmp_path)
    provider, snapshot = _provider(path, tmp_path)
    try:
        support = provider.samples_for_ray(_request().observer, 0.0, 1_000.0, 500.0)
        assert support.coverage == CoverageState.UNKNOWN
        assert support.missing_intervals
    finally:
        provider.invalidate()
        snapshot.cleanup()


def test_rotated_transform_is_rejected(tmp_path: Path) -> None:
    path = write_raster(
        tmp_path / "grid.tif",
        np.full((4, 10), 100.0),
        transform=Affine(0.01, 0.001, -0.01, 0.0, -0.01, 0.01),
        crs="EPSG:4326",
    )
    provider, snapshot = _provider(path, tmp_path)
    try:
        with pytest.raises(SyntheticAdapterError, match="metadata"):
            provider.samples_for_ray(_request().observer, 90.0, 1_000.0, 500.0)
    finally:
        provider.invalidate()
        snapshot.cleanup()


def test_negative_elevation_follows_existing_d1_05_validation(tmp_path: Path) -> None:
    path, manifest = _fixture(tmp_path, np.full((4, 10), -1.0, dtype="float32"))
    service = SyntheticHorizonApplicationService(
        Resolver({manifest.dataset_id: manifest}), tmp_path, temporary_parent=tmp_path
    )
    with pytest.raises(HorizonRequestError, match="terrain elevation"):
        service.calculate(manifest_id="synthetic-grid", request=_request())
    assert path.exists()


def test_calculation_error_identity_is_preserved_after_cleanup(tmp_path: Path) -> None:
    original = RuntimeError("calculation failure")

    class ExplodingEngine:
        def calculate(self, request):
            raise original

    path, manifest = _fixture(tmp_path)
    service = SyntheticHorizonApplicationService(
        Resolver({manifest.dataset_id: manifest}),
        tmp_path,
        temporary_parent=tmp_path,
        engine_factory=lambda provider: ExplodingEngine(),
    )
    with pytest.raises(RuntimeError) as raised:
        service.calculate(manifest_id="synthetic-grid", request=_request())
    assert raised.value is original and path.exists()


def test_base_exception_still_invalidates_and_cleans_request_resources(tmp_path: Path) -> None:
    """A non-Exception escape cannot leave a request-local provider usable."""
    original = KeyboardInterrupt("interrupted calculation")
    providers: list[RegisteredRasterTerrainProvider] = []

    class InterruptingEngine:
        """Test engine which simulates an interrupt after provider acquisition."""

        def calculate(self, request: HorizonRequest) -> HorizonProfileResult:
            """Interrupt the service after all request-local resources exist."""
            raise original

    def factory(binding, lease, snapshot):
        provider = RegisteredRasterTerrainProvider(binding, lease, snapshot)
        providers.append(provider)
        return provider

    path, manifest = _fixture(tmp_path)
    service = SyntheticHorizonApplicationService(
        Resolver({manifest.dataset_id: manifest}),
        tmp_path,
        temporary_parent=tmp_path,
        provider_factory=factory,
        engine_factory=lambda provider: InterruptingEngine(),
    )
    with pytest.raises(KeyboardInterrupt) as raised:
        service.calculate(manifest_id="synthetic-grid", request=_request())
    assert raised.value is original
    with pytest.raises(SyntheticBindingError, match="invalidated"):
        providers[0].samples_for_ray(_request().observer, 90.0, 1_000.0, 500.0)
    assert path.exists()


def test_calculation_and_cleanup_failures_are_grouped(tmp_path: Path) -> None:
    original = RuntimeError("calculation failure")

    class FailingCleanupSnapshot(SyntheticRasterSnapshot):
        def cleanup(self) -> None:
            raise RuntimeError("cleanup failure")

    class ExplodingEngine:
        def calculate(self, request):
            raise original

    def snapshots(binding, root, parent):
        return FailingCleanupSnapshot(binding, root, parent)

    _, manifest = _fixture(tmp_path)
    service = SyntheticHorizonApplicationService(
        Resolver({manifest.dataset_id: manifest}),
        tmp_path,
        temporary_parent=tmp_path,
        engine_factory=lambda provider: ExplodingEngine(),
        snapshot_factory=snapshots,
    )
    with pytest.raises(ExceptionGroup) as raised:
        service.calculate(manifest_id="synthetic-grid", request=_request())
    assert original in raised.value.exceptions
    assert any(str(error) == "cleanup failure" for error in raised.value.exceptions)


def test_concurrent_requests_keep_snapshots_and_providers_independent(tmp_path: Path) -> None:
    path, manifest = _fixture(tmp_path)
    barrier = threading.Barrier(2)
    observed: list[tuple[int, Path]] = []
    lock = threading.Lock()

    def factory(binding, lease, snapshot):
        provider = RegisteredRasterTerrainProvider(binding, lease, snapshot)
        with lock:
            observed.append((id(provider), snapshot.path.parent))
        barrier.wait(timeout=5)
        return provider

    service = SyntheticHorizonApplicationService(
        Resolver({manifest.dataset_id: manifest}),
        tmp_path,
        temporary_parent=tmp_path,
        provider_factory=factory,
    )
    failures: list[BaseException] = []

    def run() -> None:
        try:
            service.calculate(manifest_id=manifest.dataset_id, request=_request())
        except BaseException as error:
            failures.append(error)

    threads = [threading.Thread(target=run), threading.Thread(target=run)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert not failures and all(not thread.is_alive() for thread in threads)
    assert len({provider_id for provider_id, _ in observed}) == 2
    assert len({snapshot_path for _, snapshot_path in observed}) == 2
    assert all(not location.exists() for _, location in observed)
    assert path.exists()


def test_lease_invalidation_is_idempotent_and_permanent(tmp_path: Path) -> None:
    path, manifest = _fixture(tmp_path)
    binding = SyntheticRasterBinding.from_manifest(manifest)
    lease = SyntheticRasterLease(binding)
    lease.invalidate()
    lease.invalidate()
    assert lease.state is BindingState.INVALIDATED
    with pytest.raises(SyntheticBindingError):
        lease.require_active()
    assert path.exists()
