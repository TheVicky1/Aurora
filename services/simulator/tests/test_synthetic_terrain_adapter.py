"""M1 synthetic-only lifecycle, snapshot, mapping, and support regressions."""

from __future__ import annotations

import json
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
    SyntheticHorizonCalculationError,
    SyntheticHorizonCancellationError,
    SyntheticHorizonFailureCategory,
    SyntheticHorizonFailureScope,
    SyntheticHorizonServiceError,
    SyntheticHorizonTransientError,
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


def test_receipt_uses_the_exact_verified_snapshot_without_paths(tmp_path: Path) -> None:
    path, manifest = _fixture(tmp_path)
    service = SyntheticHorizonApplicationService(
        Resolver({manifest.dataset_id: manifest}), tmp_path, temporary_parent=tmp_path
    )
    calculation = service.calculate_with_receipt(
        manifest_id=manifest.dataset_id, request=_request()
    )
    receipt = calculation.provenance
    assert receipt.manifest_id == manifest.dataset_id
    assert receipt.dataset_identity == manifest.dataset_id
    assert (
        receipt.manifest_identity
        == f"{manifest.dataset_id}:{manifest.version}:{manifest.schema_version}"
    )
    assert receipt.dataset_checksum_sha256 == sha256_file(path)
    assert json.dumps(receipt.to_dict(), allow_nan=False)
    with pytest.raises(AttributeError):
        receipt.dataset_identity = "mutated"  # type: ignore[misc]
    assert str(tmp_path) not in json.dumps(receipt.to_dict())


def test_receipts_remain_bound_when_later_resolution_changes(tmp_path: Path) -> None:
    path, manifest = _fixture(tmp_path)
    resolver = Resolver({manifest.dataset_id: manifest})
    service = SyntheticHorizonApplicationService(resolver, tmp_path, temporary_parent=tmp_path)
    first = service.calculate_with_receipt(manifest_id=manifest.dataset_id, request=_request())
    resolver.manifests[manifest.dataset_id] = replace(manifest, version="v2")
    second = service.calculate_with_receipt(manifest_id=manifest.dataset_id, request=_request())
    assert first.provenance.dataset_checksum_sha256 == sha256_file(path)
    assert first.provenance.manifest_identity.endswith(":v1:1")
    assert second.provenance.manifest_identity.endswith(":v2:1")
    assert first.provenance.manifest_identity != second.provenance.manifest_identity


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


@pytest.mark.parametrize("failure_kind", ["checksum", "size", "binding"])
def test_receipt_boundary_classifies_shared_integrity_failures(
    tmp_path: Path, failure_kind: str
) -> None:
    path, manifest = _fixture(tmp_path)
    if failure_kind == "checksum":
        invalid = replace(manifest, file=replace(manifest.file, sha256="0" * 64))
    elif failure_kind == "size":
        invalid = replace(manifest, file=replace(manifest.file, size_bytes=999))
    else:
        invalid = replace(manifest, synthetic=False)
    service = SyntheticHorizonApplicationService(
        Resolver({invalid.dataset_id: invalid}), tmp_path, temporary_parent=tmp_path
    )
    with pytest.raises(SyntheticHorizonCalculationError) as raised:
        service.calculate_with_receipt(manifest_id=invalid.dataset_id, request=_request())
    failure = raised.value.failure
    assert failure.category is SyntheticHorizonFailureCategory.DATASET_INTEGRITY_FAILURE
    assert failure.scope is SyntheticHorizonFailureScope.SHARED_DATASET
    assert not failure.retry_eligible
    assert raised.value.provenance is None
    assert str(tmp_path) not in json.dumps(failure.to_dict())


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


def test_negative_elevation_is_accepted_and_subzero_radius_is_rejected(tmp_path: Path) -> None:
    path, manifest = _fixture(tmp_path, np.full((4, 10), -4200.0, dtype="float32"))
    service = SyntheticHorizonApplicationService(
        Resolver({manifest.dataset_id: manifest}), tmp_path, temporary_parent=tmp_path
    )
    profile = service.calculate(manifest_id="synthetic-grid", request=_request())
    assert profile.directions[0].controlling_elevation_m == pytest.approx(-4200.0)

    impossible_dir = tmp_path / "impossible"
    impossible_dir.mkdir(parents=True, exist_ok=True)
    impossible_path, impossible_manifest = _fixture(
        impossible_dir, np.full((4, 10), -1_737_400.0, dtype="float32")
    )
    assert impossible_path.exists()
    impossible_service = SyntheticHorizonApplicationService(
        Resolver({impossible_manifest.dataset_id: impossible_manifest}),
        impossible_dir,
        temporary_parent=tmp_path,
    )
    with pytest.raises(HorizonRequestError, match="physical radius"):
        impossible_service.calculate(manifest_id="synthetic-grid", request=_request())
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


@pytest.mark.parametrize(
    ("error", "category", "scope", "retry"),
    [
        (
            HorizonRequestError("candidate request invalid"),
            SyntheticHorizonFailureCategory.CANDIDATE_EXECUTION_FAILURE,
            SyntheticHorizonFailureScope.CANDIDATE_LOCAL,
            False,
        ),
        (
            SyntheticHorizonTransientError("temporary transport"),
            SyntheticHorizonFailureCategory.TRANSIENT_EXECUTION_FAILURE,
            SyntheticHorizonFailureScope.CANDIDATE_LOCAL,
            True,
        ),
        (
            SyntheticHorizonCancellationError("cancelled"),
            SyntheticHorizonFailureCategory.CANCELLATION,
            SyntheticHorizonFailureScope.CANCELLATION,
            False,
        ),
    ],
)
def test_receipt_boundary_classifies_safe_non_integrity_failures(
    tmp_path: Path,
    error: Exception,
    category: SyntheticHorizonFailureCategory,
    scope: SyntheticHorizonFailureScope,
    retry: bool,
) -> None:
    class ExplodingEngine:
        def calculate(self, request: HorizonRequest) -> HorizonProfileResult:
            raise error

    path, manifest = _fixture(tmp_path)
    service = SyntheticHorizonApplicationService(
        Resolver({manifest.dataset_id: manifest}),
        tmp_path,
        temporary_parent=tmp_path,
        engine_factory=lambda provider: ExplodingEngine(),
    )
    with pytest.raises(SyntheticHorizonCalculationError) as raised:
        service.calculate_with_receipt(manifest_id=manifest.dataset_id, request=_request())
    assert raised.value.failure.category is category
    assert raised.value.failure.scope is scope
    assert raised.value.failure.retry_eligible is retry
    assert raised.value.provenance is not None
    assert raised.value.provenance.dataset_checksum_sha256 == sha256_file(path)


def test_receipt_boundary_preserves_cleanup_context_without_hiding_integrity(
    tmp_path: Path,
) -> None:
    class FailingCleanupSnapshot(SyntheticRasterSnapshot):
        def cleanup(self) -> None:
            raise RuntimeError("cleanup failure")

    class IntegrityFailingEngine:
        def calculate(self, request: HorizonRequest) -> HorizonProfileResult:
            raise SyntheticSnapshotError("checksum mismatch")

    def snapshots(binding, root, parent):
        return FailingCleanupSnapshot(binding, root, parent)

    _, manifest = _fixture(tmp_path)
    service = SyntheticHorizonApplicationService(
        Resolver({manifest.dataset_id: manifest}),
        tmp_path,
        temporary_parent=tmp_path,
        engine_factory=lambda provider: IntegrityFailingEngine(),
        snapshot_factory=snapshots,
    )
    with pytest.raises(SyntheticHorizonCalculationError) as raised:
        service.calculate_with_receipt(manifest_id=manifest.dataset_id, request=_request())
    failure = raised.value.failure
    assert failure.category is SyntheticHorizonFailureCategory.DATASET_INTEGRITY_FAILURE
    assert failure.cleanup_failure
    assert raised.value.provenance is not None


def test_transient_failure_with_cleanup_failure_is_not_retry_eligible(tmp_path: Path) -> None:
    class FailingCleanupSnapshot(SyntheticRasterSnapshot):
        def cleanup(self) -> None:
            raise RuntimeError("cleanup failure")

    class TransientFailingEngine:
        def calculate(self, request: HorizonRequest) -> HorizonProfileResult:
            raise SyntheticHorizonTransientError("temporary failure")

    def snapshots(binding, root, parent):
        return FailingCleanupSnapshot(binding, root, parent)

    path, manifest = _fixture(tmp_path)
    service = SyntheticHorizonApplicationService(
        Resolver({manifest.dataset_id: manifest}),
        tmp_path,
        temporary_parent=tmp_path,
        engine_factory=lambda provider: TransientFailingEngine(),
        snapshot_factory=snapshots,
    )
    with pytest.raises(SyntheticHorizonCalculationError) as raised:
        service.calculate_with_receipt(manifest_id=manifest.dataset_id, request=_request())
    failure = raised.value.failure
    assert failure.category is SyntheticHorizonFailureCategory.TRANSIENT_EXECUTION_FAILURE
    assert failure.cleanup_failure and not failure.retry_eligible
    assert raised.value.provenance is not None
    assert raised.value.provenance.dataset_checksum_sha256 == sha256_file(path)


def test_receipt_boundary_classifies_cleanup_only_failure(tmp_path: Path) -> None:
    class FailingCleanupSnapshot(SyntheticRasterSnapshot):
        def cleanup(self) -> None:
            raise RuntimeError("cleanup failure")

    def snapshots(binding, root, parent):
        return FailingCleanupSnapshot(binding, root, parent)

    _, manifest = _fixture(tmp_path)
    service = SyntheticHorizonApplicationService(
        Resolver({manifest.dataset_id: manifest}),
        tmp_path,
        temporary_parent=tmp_path,
        snapshot_factory=snapshots,
    )
    with pytest.raises(SyntheticHorizonCalculationError) as raised:
        service.calculate_with_receipt(manifest_id=manifest.dataset_id, request=_request())
    failure = raised.value.failure
    assert failure.category is SyntheticHorizonFailureCategory.CLEANUP_FAILURE
    assert failure.scope is SyntheticHorizonFailureScope.EXECUTION_LIFECYCLE
    assert failure.cleanup_failure and not failure.retry_eligible
    assert raised.value.provenance is not None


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


def test_concurrent_calculations_keep_verified_receipts_associated(tmp_path: Path) -> None:
    first_path, first_manifest = _fixture(tmp_path)
    second_path = write_raster(
        tmp_path / "second-grid.tif",
        np.full((4, 10), 200.0),
        transform=from_origin(-0.01, 0.01, 0.01, 0.01),
        crs="EPSG:4326",
    )
    second_manifest = replace(
        _manifest(second_path, tmp_path), dataset_id="synthetic-grid-second", version="v2"
    )
    service = SyntheticHorizonApplicationService(
        Resolver(
            {
                first_manifest.dataset_id: first_manifest,
                second_manifest.dataset_id: second_manifest,
            }
        ),
        tmp_path,
        temporary_parent=tmp_path,
    )
    receipts: dict[str, str] = {}

    def run(manifest: TerrainDatasetManifest) -> None:
        calculation = service.calculate_with_receipt(
            manifest_id=manifest.dataset_id, request=_request()
        )
        receipts[manifest.dataset_id] = calculation.provenance.dataset_checksum_sha256

    threads = [
        threading.Thread(target=run, args=(first_manifest,)),
        threading.Thread(target=run, args=(second_manifest,)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert all(not thread.is_alive() for thread in threads)
    assert receipts == {
        first_manifest.dataset_id: sha256_file(first_path),
        second_manifest.dataset_id: sha256_file(second_path),
    }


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


@pytest.mark.parametrize("signal", [KeyboardInterrupt(), SystemExit(1)])
def test_receipt_boundary_re_raises_interpreter_signals(
    tmp_path: Path, signal: BaseException
) -> None:
    class InterruptingEngine:
        def calculate(self, request: HorizonRequest) -> HorizonProfileResult:
            raise signal

    _, manifest = _fixture(tmp_path)
    service = SyntheticHorizonApplicationService(
        Resolver({manifest.dataset_id: manifest}),
        tmp_path,
        temporary_parent=tmp_path,
        engine_factory=lambda provider: InterruptingEngine(),
    )
    with pytest.raises(type(signal)):
        service.calculate_with_receipt(manifest_id=manifest.dataset_id, request=_request())
