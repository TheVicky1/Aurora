"""Dormant POSIX loader/backend for separately approved future local kernel use.

Nothing in this module is registered with the production worker. Construction
does not import SPICE, open files or authorize custody. Tests inject a native
double and temporary non-kernel bytes; actual use remains gated by #19/#20.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
import stat
import uuid
from datetime import UTC, datetime
from pathlib import Path

from simulator.ephemeris.manifests import (
    MAX_KERNEL_BYTES,
    BoundaryFailure,
    RuntimeRequirement,
    VerifiedDeclarations,
    absolute_components,
    read_local,
    require_secure_platform,
    verify_declarations,
)
from simulator.ephemeris.runtime import Convert, KernelTimeError

_TRANSITIVE = re.compile(rb"\b(?:KERNELS_TO_LOAD|PATH_SYMBOLS|PATH_VALUES)\b", re.IGNORECASE)


def _directory(path: str) -> int:
    """Anchor directory traversal without following links or entering a Git tree."""
    require_secure_platform()
    fd = None
    try:
        fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        for component in absolute_components(path):
            child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            previous = fd
            fd = child
            os.close(previous)
            metadata = os.fstat(fd)
            if metadata.st_uid not in (0, os.getuid()) or (
                stat.S_IMODE(metadata.st_mode) & 0o022
                and not (metadata.st_mode & stat.S_ISVTX and metadata.st_uid == 0)
            ):
                raise KernelTimeError("path_invalid")
            try:
                os.stat(".git", dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            raise KernelTimeError("path_invalid")
        return fd
    except Exception as exc:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                raise KernelTimeError("path_invalid") from None
        if isinstance(exc, KernelTimeError):
            raise
        raise KernelTimeError("path_invalid") from None


def _lsk_bytes(data: bytes, expected: str) -> None:
    """Check exact byte identity and conservative LSK-only structural restrictions."""
    if hashlib.sha256(data).hexdigest() != expected:
        raise KernelTimeError("integrity_mismatch")
    if (
        not 0 < len(data) <= MAX_KERNEL_BYTES
        or data.splitlines()[0] != b"KPL/LSK"
        or any(byte not in (9, 10, 13) and not 32 <= byte <= 126 for byte in data)
        or _TRANSITIVE.search(data)
    ):
        raise KernelTimeError("manifest_invalid")


class _PrivateSnapshot:
    """Descriptor-owned private copy; never infer approval from matching bytes."""

    def __init__(self, parent: Path) -> None:
        """Retain configuration only; creation must follow declaration verification."""
        try:
            self._parent = os.fspath(parent)
            if type(self._parent) is not str:
                raise ValueError("text path required")
        except Exception:
            raise KernelTimeError("invalid_input") from None
        self._parent_fd = None
        self._directory_fd = None
        self._name = None
        self._identity = None
        self._expected = None
        self._created = False
        self._removed = False
        self._cleanup_failed = False
        self._attempted = False

    @property
    def path(self) -> str:
        """Expose a private path only to the owned backend, never to caller reports."""
        if self._name is None:
            raise KernelTimeError("kernel_load_failed")
        return f"{self._parent}/{self._name}/kernel.tls"

    def create(self, data: bytes, expected: str) -> str:
        """Write bounded checked bytes into a new user-only directory and file."""
        require_secure_platform()
        if self._attempted or self._removed:
            raise KernelTimeError("session_consumed")
        self._attempted = True
        try:
            _lsk_bytes(data, expected)
            self._parent_fd = _directory(self._parent)
            parent = os.fstat(self._parent_fd)
            if parent.st_uid != os.getuid() or stat.S_IMODE(parent.st_mode) & 0o077:
                raise KernelTimeError("path_invalid")
            self._name = "aurora-time-" + uuid.uuid4().hex
            os.mkdir(self._name, mode=0o700, dir_fd=self._parent_fd)
            self._created = True
            self._directory_fd = os.open(
                self._name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=self._parent_fd
            )
            directory = os.fstat(self._directory_fd)
            self._identity = (directory.st_dev, directory.st_ino)
            os.fchmod(self._directory_fd, 0o700)
            fd = os.open(
                "kernel.tls",
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
                dir_fd=self._directory_fd,
            )
            try:
                os.fchmod(fd, 0o600)
                position = 0
                while position < len(data):
                    written = os.write(fd, data[position:])
                    if written <= 0:
                        raise OSError("incomplete snapshot write")
                    position += written
                os.fsync(fd)
            finally:
                os.close(fd)
            self._expected = expected
            self.verify()
            return self.path
        except KernelTimeError:
            raise
        except Exception:
            raise KernelTimeError("path_invalid") from None

    def _verify_location(self) -> None:
        """Bind the native pathname to both held directories; never follow replacements."""
        if self._directory_fd is None or self._expected is None or self._removed:
            raise KernelTimeError("integrity_mismatch")
        parent_fd = _directory(self._parent)
        try:
            current_parent = os.fstat(parent_fd)
            owned_parent = os.fstat(self._parent_fd)
            if (current_parent.st_dev, current_parent.st_ino) != (
                owned_parent.st_dev,
                owned_parent.st_ino,
            ):
                raise KernelTimeError("integrity_mismatch")
            if current_parent.st_uid != os.getuid() or stat.S_IMODE(current_parent.st_mode) & 0o077:
                raise KernelTimeError("path_invalid")
            current = os.stat(self._name, dir_fd=self._parent_fd, follow_symlinks=False)
            owned = os.fstat(self._directory_fd)
            if (
                not stat.S_ISDIR(current.st_mode)
                or (current.st_dev, current.st_ino) != self._identity
                or (owned.st_dev, owned.st_ino) != self._identity
                or current.st_uid != os.getuid()
                or stat.S_IMODE(current.st_mode) != 0o700
            ):
                raise KernelTimeError("integrity_mismatch")
        finally:
            os.close(parent_fd)

    def verify(self) -> None:
        """Check reachable location on both sides of descriptor-owned byte verification."""
        require_secure_platform()
        fd = None
        try:
            self._verify_location()
            fd = os.open(
                "kernel.tls",
                os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                dir_fd=self._directory_fd,
            )
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_nlink != 1
                or info.st_size > MAX_KERNEL_BYTES
            ):
                raise KernelTimeError("path_invalid")
            with os.fdopen(fd, "rb") as handle:
                fd = None
                _lsk_bytes(handle.read(MAX_KERNEL_BYTES + 1), self._expected)
            self._verify_location()
        except KernelTimeError:
            raise
        except Exception:
            raise KernelTimeError("integrity_mismatch") from None
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    raise KernelTimeError("integrity_mismatch") from None

    def cleanup(self) -> None:
        """Remove only owned entries; refuse replacement directories and extra files."""
        require_secure_platform()
        if self._cleanup_failed:
            raise KernelTimeError("cleanup_failed")
        if self._removed:
            return
        failed = False
        try:
            if self._created:
                current = os.stat(self._name, dir_fd=self._parent_fd, follow_symlinks=False)
                if (
                    self._identity is not None
                    and (current.st_dev, current.st_ino) != self._identity
                ):
                    raise KernelTimeError("cleanup_failed")
                if self._directory_fd is not None:
                    try:
                        os.unlink("kernel.tls", dir_fd=self._directory_fd)
                    except FileNotFoundError:
                        pass
                os.rmdir(self._name, dir_fd=self._parent_fd)
        except Exception:
            failed = True
        finally:
            for name in ("_directory_fd", "_parent_fd"):
                fd = getattr(self, name)
                if fd is not None:
                    try:
                        os.close(fd)
                    except OSError:
                        failed = True
                    setattr(self, name, None)
        if failed:
            self._cleanup_failed = True
            raise KernelTimeError("cleanup_failed") from None
        self._removed = True

    def removed(self) -> bool:
        """True only after successful removal or when no snapshot was attempted."""
        return self._removed or self._name is None


class _SpiceBackend:
    """Single-worker native adapter; private seam, deliberately not activated.

    The supplied native object belongs exclusively to an isolated worker, never
    an application process with foreign SPICE users. No import or environment
    switch selects this backend in the production worker.
    """

    def __init__(self, native: object, *, manifest_path: Path, snapshot_parent: Path) -> None:
        """Store explicit runtime/configuration without touching native state or files."""
        self._native = native
        try:
            self._manifest_path = os.fspath(manifest_path)
            if type(self._manifest_path) is not str:
                raise ValueError("text path required")
        except Exception:
            raise KernelTimeError("invalid_input") from None
        self._snapshot = _PrivateSnapshot(snapshot_parent)
        self._attempted = False
        self._owned = False
        self._failed = False
        self._converted = False
        self._expected_inventory = None
        self._evidence = None
        self._cleanup_attempted = False
        self._cleanup_failed = False

    def identity(self) -> RuntimeRequirement:
        """Query actual binding/toolkit identity without assuming CSPICE from the pin."""
        require_secure_platform()
        try:
            return RuntimeRequirement(
                binding="spiceypy",
                binding_version=self._native.__version__,
                toolkit_version=self._native.tkvrsn("TOOLKIT"),
            )
        except AttributeError:
            raise KernelTimeError("runtime_unavailable") from None
        except Exception:
            raise KernelTimeError("runtime_identity_mismatch") from None

    def inventory(self) -> tuple[tuple[str, str, str], ...]:
        """Require bounded consistent KEEPER inventory; reject unexpected shapes."""
        require_secure_platform()
        try:
            count = self._native.ktotal("ALL")
            if type(count) is not int or count not in (0, 1):
                raise ValueError("unsupported inventory")
            entries = []
            for index in range(count):
                record = self._native.kdata(index, "ALL", 4096, 32, 4096)
                if (
                    type(record) is not tuple
                    or len(record) != 4
                    or not all(type(item) is str for item in record[:3])
                    or type(record[3]) is not int
                ):
                    raise ValueError("invalid inventory")
                entries.append(record[:3])
            final_count = self._native.ktotal("ALL")
            if type(final_count) is not int or final_count != count:
                raise ValueError("inventory changed")
            return tuple(entries)
        except Exception:
            raise KernelTimeError("kernel_pool_contaminated") from None

    def _refresh(self, evidence: VerifiedDeclarations) -> VerifiedDeclarations:
        """Recheck current records/trust; copied models cannot bypass verification."""
        try:
            checked = VerifiedDeclarations.model_validate(evidence.model_dump(warnings="error"))
            fresh = verify_declarations(self._manifest_path, checked.trusted, now=datetime.now(UTC))
            if fresh != checked:
                raise KernelTimeError("approval_invalid")
            return fresh
        except BoundaryFailure as exc:
            raise KernelTimeError(exc.code) from None
        except KernelTimeError:
            raise
        except Exception:
            raise KernelTimeError("approval_invalid") from None

    def load(self, evidence: VerifiedDeclarations, root: str) -> str:
        """Require worker-bound manifest path, fresh trust and exact private snapshot."""
        require_secure_platform()
        if self._attempted or self._failed:
            raise KernelTimeError("session_consumed")
        self._attempted = True
        try:
            fresh = self._refresh(evidence)
            if self.identity() != fresh.manifest.runtime:
                raise KernelTimeError("runtime_identity_mismatch")
            if self.inventory():
                raise KernelTimeError("kernel_pool_contaminated")
            # Only now may cleanup clear this exclusively owned, initially empty pool.
            self._owned = True
            root_fd = _directory(root)
            try:
                metadata = os.fstat(root_fd)
                if metadata.st_uid != os.getuid() or stat.S_IMODE(metadata.st_mode) & 0o077:
                    raise KernelTimeError("path_invalid")
            finally:
                os.close(root_fd)
            kernel = fresh.manifest.kernels[0]
            data = read_local(
                f"{root}/{kernel.relative_path}", limit=MAX_KERNEL_BYTES, missing="kernel_missing"
            )
            path = self._snapshot.create(data, kernel.sha256)
            self._refresh(fresh)
            self._snapshot.verify()
            self._native.furnsh(path)
            self._expected_inventory = ((path, "TEXT", ""),)
            self._refresh(fresh)
            if self.identity() != fresh.manifest.runtime:
                raise KernelTimeError("runtime_identity_mismatch")
            self._snapshot.verify()
            if self.inventory() != self._expected_inventory:
                raise KernelTimeError("kernel_pool_contaminated")
            self._evidence = fresh
            return path
        except BoundaryFailure as exc:
            self._failed = True
            raise KernelTimeError(exc.code) from None
        except KernelTimeError:
            self._failed = True
            raise
        except Exception:
            self._failed = True
            raise KernelTimeError("kernel_load_failed") from None

    def convert(self, value: str) -> float:
        """Delegate once only after fresh approval, snapshot and inventory checks."""
        require_secure_platform()
        if self._failed or self._converted or self._evidence is None:
            raise KernelTimeError("session_consumed")
        self._converted = True
        try:
            Convert.exact_utc(value)
            self._refresh(self._evidence)
            if self.identity() != self._evidence.manifest.runtime:
                raise KernelTimeError("runtime_identity_mismatch")
            self._snapshot.verify()
            if self.inventory() != self._expected_inventory:
                raise KernelTimeError("kernel_pool_contaminated")
            result = self._native.str2et(value)
            if type(result) is not float or not math.isfinite(result):
                raise KernelTimeError("nonfinite_result")
            self._refresh(self._evidence)
            if self.identity() != self._evidence.manifest.runtime:
                raise KernelTimeError("runtime_identity_mismatch")
            self._snapshot.verify()
            if self.inventory() != self._expected_inventory:
                raise KernelTimeError("kernel_pool_contaminated")
            return result
        except KernelTimeError:
            self._failed = True
            raise
        except Exception:
            self._failed = True
            raise KernelTimeError("conversion_failed") from None

    def cleanup(self) -> None:
        """Clear only the owned worker state and remove snapshots even if clear fails."""
        require_secure_platform()
        self._failed = True
        if self._cleanup_attempted:
            if self._cleanup_failed:
                raise KernelTimeError("cleanup_failed")
            try:
                if self.inventory() or not self._snapshot.removed():
                    raise KernelTimeError("cleanup_failed")
            except Exception:
                self._cleanup_failed = True
                raise KernelTimeError("cleanup_failed") from None
            return
        self._cleanup_attempted = True
        failed = False
        if self._owned:
            try:
                self._native.kclear()
                if self.inventory():
                    raise KernelTimeError("cleanup_failed")
            except Exception:
                failed = True
        try:
            self._snapshot.cleanup()
        except Exception:
            failed = True
        if failed:
            self._cleanup_failed = True
            raise KernelTimeError("cleanup_failed") from None

    def snapshot_removed(self) -> bool:
        """Expose only removal acknowledgement, never the private snapshot path."""
        return self._snapshot.removed()
