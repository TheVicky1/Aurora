"""SPICE infrastructure for Aurora G4: manifests, registry, validation, and loading."""

from simulator.geometry.spice.client import SpiceClient
from simulator.geometry.spice.manager import (
    KernelManager,
    are_canonical_kernels_staged,
    default_kernel_base_dir,
)
from simulator.geometry.spice.manifest import compute_manifest_sha256, load_manifest_from_file
from simulator.geometry.spice.registry import CANONICAL_G4_KERNELS, build_canonical_g4_manifest
from simulator.geometry.spice.validator import validate_kernel_dependencies, validate_kernel_file

__all__ = [
    "CANONICAL_G4_KERNELS",
    "KernelManager",
    "SpiceClient",
    "are_canonical_kernels_staged",
    "build_canonical_g4_manifest",
    "compute_manifest_sha256",
    "default_kernel_base_dir",
    "load_manifest_from_file",
    "validate_kernel_dependencies",
    "validate_kernel_file",
]
