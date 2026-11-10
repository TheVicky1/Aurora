"""Portable verified snapshots for one synthetic horizon calculation."""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

from simulator.terrain_adapter.binding import SyntheticRasterBinding

_COPY_CHUNK_BYTES = 1024 * 1024


class SyntheticSnapshotError(RuntimeError):
    """Raised when a request-local synthetic snapshot is unsafe or unverifiable."""


@dataclass(frozen=True)
class ObservableFileIdentity:
    """Portable, observable identity used to detect ordinary source replacement."""

    device: int
    inode: int
    size_bytes: int
    modified_ns: int
    changed_ns: int


def _identity(path: Path) -> ObservableFileIdentity:
    metadata = path.stat()
    if not stat.S_ISREG(metadata.st_mode):
        raise SyntheticSnapshotError("synthetic source must be a regular file")
    return ObservableFileIdentity(
        metadata.st_dev,
        metadata.st_ino,
        metadata.st_size,
        metadata.st_mtime_ns,
        metadata.st_ctime_ns,
    )


def _reject_symlink_components(root: Path, candidate: Path) -> None:
    """Reject every path component, rather than resolving through a link."""
    try:
        relative = candidate.relative_to(root)
    except ValueError:
        raise SyntheticSnapshotError("synthetic source escapes data root") from None
    current = root
    for component in relative.parts:
        current = current / component
        try:
            metadata = current.lstat()
        except OSError:
            raise SyntheticSnapshotError("synthetic source is unavailable") from None
        if stat.S_ISLNK(metadata.st_mode):
            raise SyntheticSnapshotError("synthetic source path must not contain symlinks")


def _safe_source_path(data_root: Path, binding: SyntheticRasterBinding) -> Path:
    try:
        root = data_root.resolve(strict=True)
    except OSError:
        raise SyntheticSnapshotError("configured synthetic data root is unavailable") from None
    candidate = root / binding.storage_reference
    _reject_symlink_components(root, candidate)
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(root)
    except (OSError, ValueError):
        raise SyntheticSnapshotError("synthetic source escapes data root") from None
    _identity(resolved)
    return resolved


def _sha256_and_size(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    try:
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(_COPY_CHUNK_BYTES), b""):
                digest.update(chunk)
                size += len(chunk)
    except OSError:
        raise SyntheticSnapshotError("synthetic snapshot is unavailable") from None
    return digest.hexdigest(), size


class SyntheticRasterSnapshot:
    """One verified temporary copy, explicitly owned by one service call.

    The before/after metadata check detects observable source replacement. It
    intentionally does not claim to detect every mutation restored before the
    final check; the consumed snapshot is independently hash-verified.
    """

    def __init__(
        self,
        binding: SyntheticRasterBinding,
        data_root: Path,
        temporary_parent: Path | None = None,
    ) -> None:
        self._binding = binding
        self._data_root = data_root
        self._temporary_parent = temporary_parent
        self._directory: Path | None = None
        self._path: Path | None = None
        self._verified_sha256: str | None = None
        self._removed = False
        self._cleanup_failed = False

    @property
    def path(self) -> Path:
        if self._path is None or self._removed:
            raise SyntheticSnapshotError("synthetic snapshot is unavailable")
        return self._path

    @property
    def removed(self) -> bool:
        return self._removed

    @property
    def verified_sha256(self) -> str:
        """Return the actual digest last verified for this request-local snapshot."""
        if self._verified_sha256 is None:
            raise SyntheticSnapshotError("synthetic snapshot has not been verified")
        return self._verified_sha256

    def create(self) -> Path:
        if self._directory is not None or self._removed:
            raise SyntheticSnapshotError("synthetic snapshot session is consumed")
        source = _safe_source_path(self._data_root, self._binding)
        before = _identity(source)
        try:
            directory = Path(
                tempfile.mkdtemp(prefix="aurora-synthetic-", dir=self._temporary_parent)
            )
            self._directory = directory
            destination = directory / "fixture.tif"
            digest = hashlib.sha256()
            copied = 0
            with source.open("rb") as input_file, destination.open("xb") as output_file:
                for chunk in iter(lambda: input_file.read(_COPY_CHUNK_BYTES), b""):
                    output_file.write(chunk)
                    digest.update(chunk)
                    copied += len(chunk)
                output_file.flush()
                os.fsync(output_file.fileno())
            try:
                os.chmod(destination, stat.S_IRUSR | stat.S_IWUSR)
            except OSError:
                # Windows ACL semantics differ; byte verification remains authoritative.
                pass
            after = _identity(source)
        except SyntheticSnapshotError:
            raise
        except OSError:
            raise SyntheticSnapshotError("unable to create synthetic snapshot") from None
        if before != after:
            raise SyntheticSnapshotError("synthetic source changed during snapshot creation")
        if copied != self._binding.expected_size_bytes:
            raise SyntheticSnapshotError("synthetic snapshot size does not match binding")
        if digest.hexdigest().lower() != self._binding.expected_sha256:
            raise SyntheticSnapshotError("synthetic snapshot checksum does not match binding")
        self._path = destination
        self.verify()
        return destination

    def verify(self) -> None:
        """Verify the immutable identity consumed by the raster provider."""
        path = self.path
        try:
            metadata = path.lstat()
        except OSError:
            raise SyntheticSnapshotError("synthetic snapshot is unavailable") from None
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
            raise SyntheticSnapshotError("synthetic snapshot must be a regular file")
        digest, size = _sha256_and_size(path)
        if size != self._binding.expected_size_bytes:
            raise SyntheticSnapshotError("synthetic snapshot size does not match binding")
        if digest.lower() != self._binding.expected_sha256:
            raise SyntheticSnapshotError("synthetic snapshot checksum does not match binding")
        self._verified_sha256 = digest.lower()

    def cleanup(self) -> None:
        """Remove only this session's temporary directory; repeated calls are safe."""
        if self._cleanup_failed:
            raise SyntheticSnapshotError("synthetic snapshot cleanup previously failed")
        if self._removed:
            return
        if self._directory is None:
            self._removed = True
            return
        try:
            shutil.rmtree(self._directory)
        except OSError:
            self._cleanup_failed = True
            raise SyntheticSnapshotError("synthetic snapshot cleanup failed") from None
        self._removed = True
