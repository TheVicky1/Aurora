"""Deterministic in-memory registry for validated terrain manifests."""

from __future__ import annotations

from simulator.data_validation.manifests import TerrainDatasetManifest, validate_manifest
from simulator.data_validation.models import ValidationReport


class RegistryError(ValueError):
    """Raised when a manifest cannot be registered safely."""


class TerrainDatasetRegistry:
    def __init__(self) -> None:
        self._manifests: dict[str, TerrainDatasetManifest] = {}

    def register(self, manifest: TerrainDatasetManifest, report: ValidationReport) -> None:
        manifest_report = validate_manifest(manifest)
        if manifest.dataset_id in self._manifests:
            existing = self._manifests[manifest.dataset_id]
            if existing.version != manifest.version:
                raise RegistryError("Dataset identifier conflicts with an existing version.")
            raise RegistryError("Dataset identifier is already registered.")
        if manifest_report.has_errors or report.has_errors:
            raise RegistryError("Only structurally validated datasets may be registered.")
        self._manifests[manifest.dataset_id] = manifest

    def get(self, dataset_id: str) -> TerrainDatasetManifest | None:
        return self._manifests.get(dataset_id)

    def list(self) -> tuple[TerrainDatasetManifest, ...]:
        return tuple(self._manifests[key] for key in sorted(self._manifests))
