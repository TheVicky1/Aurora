"""Descriptor fault injection using ordinary temporary bytes, never scientific inputs."""

from __future__ import annotations

import os

import pytest

from simulator.ephemeris import manifests
from simulator.ephemeris.manifests import BoundaryFailure, read_local

POSIX = pytest.mark.skipif(os.name != "posix", reason="Requires POSIX descriptor-relative reader")


def rejected(action):
    """Require the stable private boundary error without a raw filesystem cause."""
    with pytest.raises(BoundaryFailure) as caught:
        action()
    assert str(caught.value) == caught.value.code == "path_invalid"
    assert caught.value.__cause__ is None


@POSIX
@pytest.mark.parametrize("point", ["handoff", "final", "fdopen"])
def test_reader_failure_contains_errors_and_releases_owned_descriptors(
    tmp_path, monkeypatch, point
):
    """Close failure cannot leak a child or return data; failed fdopen retains ownership."""
    path = tmp_path.resolve() / "record.json"
    path.write_bytes(b"ordinary software test bytes")
    original_open, original_close, original_fdopen = os.open, os.close, os.fdopen
    opened, closed = [], []
    injected = False

    def open_fd(*args, **kwargs):
        fd = original_open(*args, **kwargs)
        opened.append(fd)
        return fd

    def close_fd(fd):
        nonlocal injected
        original_close(fd)
        closed.append(fd)
        if not injected and point != "fdopen":
            if point == "handoff" or len(opened) == len(path.parts):
                injected = True
                raise OSError("PRIVATE descriptor close diagnostic")

    def fdopen(fd, *args, **kwargs):
        if point == "fdopen":
            raise OSError("PRIVATE stream construction diagnostic")
        return original_fdopen(fd, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(manifests, "require_secure_platform", lambda: None)
        patch.setattr(manifests.os, "open", open_fd)
        patch.setattr(manifests.os, "close", close_fd)
        patch.setattr(manifests.os, "fdopen", fdopen)
        try:
            rejected(lambda: read_local(str(path), limit=1024, missing="manifest_missing"))
        finally:
            # Audit every acquired descriptor; clean any baseline leak in this
            # test process so reproduction does not itself exhaust resources.
            leaked = []
            for fd in set(opened):
                try:
                    os.fstat(fd)
                except OSError:
                    continue
                leaked.append(fd)
                original_close(fd)
            assert not leaked, "reader leaked owned descriptors"
    assert point == "fdopen" or injected


@POSIX
@pytest.mark.parametrize("point", ["stat", "read", "stream-close", "fdopen-and-close"])
def test_reader_failure_paths_close_file_and_directory(tmp_path, monkeypatch, point):
    """Even compound failures must attempt all owned cleanup and withhold bytes."""
    path = tmp_path.resolve() / "record.json"
    path.write_bytes(b"ordinary test bytes")
    original_open, original_close, original_fdopen, original_stat = (
        os.open,
        os.close,
        os.fdopen,
        os.fstat,
    )
    opened, handles, cleanup = [], [], []

    def open_fd(*args, **kwargs):
        fd = original_open(*args, **kwargs)
        opened.append(fd)
        return fd

    def close_fd(fd):
        original_close(fd)
        cleanup.append(fd)
        if point == "fdopen-and-close" and fd == opened[-1]:
            raise OSError("PRIVATE raw file close diagnostic")

    class Stream:
        """Wrap an actual disposable stream without introducing any scientific bytes."""

        def __init__(self, handle):
            self.handle = handle

        def __enter__(self):
            return self

        def fileno(self):
            return self.handle.fileno()

        def read(self, count):
            if point == "read":
                raise OSError("PRIVATE read diagnostic")
            return self.handle.read(count)

        def __exit__(self, *args):
            self.handle.close()
            if point == "stream-close":
                raise OSError("PRIVATE stream close diagnostic")

    def fdopen(fd, *args, **kwargs):
        if point == "fdopen-and-close":
            raise OSError("PRIVATE stream construction diagnostic")
        handle = original_fdopen(fd, *args, **kwargs)
        handles.append(handle)
        return Stream(handle)

    def stat_fd(fd):
        if point == "stat":
            raise OSError("PRIVATE stat diagnostic")
        return original_stat(fd)

    with monkeypatch.context() as patch:
        patch.setattr(manifests, "require_secure_platform", lambda: None)
        patch.setattr(manifests.os, "open", open_fd)
        patch.setattr(manifests.os, "close", close_fd)
        patch.setattr(manifests.os, "fdopen", fdopen)
        patch.setattr(manifests.os, "fstat", stat_fd)
        rejected(lambda: read_local(str(path), limit=1024, missing="manifest_missing"))
    assert all(handle.closed for handle in handles)
    for fd in set(opened):
        with pytest.raises(OSError):
            os.fstat(fd)
    if point == "fdopen-and-close":
        assert cleanup[-2:] == [opened[-1], opened[-2]]


@POSIX
@pytest.mark.parametrize("length", [0, 1, 1024])
def test_reader_returns_exact_bounded_bytes(tmp_path, length):
    """Normal and limit-inclusive reads remain unchanged after ownership hardening."""
    path = tmp_path.resolve() / "record.json"
    data = b"x" * length
    path.write_bytes(data)
    assert read_local(str(path), limit=1024, missing="manifest_missing") == data


@POSIX
@pytest.mark.parametrize("shape", ["missing", "oversized", "symlink", "directory", "fifo"])
def test_reader_keeps_secure_file_and_missing_error_semantics(tmp_path, shape):
    """No-follow, regular-file and byte limits remain fail-closed without blocking."""
    path = tmp_path.resolve() / "record.json"
    if shape == "oversized":
        path.write_bytes(b"x" * 1025)
    elif shape == "symlink":
        path.symlink_to(tmp_path / "absent")
    elif shape == "directory":
        path.mkdir()
    elif shape == "fifo":
        os.mkfifo(path)
    expected = "manifest_missing" if shape == "missing" else "path_invalid"
    with pytest.raises(BoundaryFailure) as caught:
        read_local(str(path), limit=1024, missing="manifest_missing")
    assert caught.value.code == str(caught.value) == expected
    assert caught.value.__cause__ is None


def test_unsupported_reader_fails_before_any_filesystem_call(monkeypatch):
    """Keep the explicit non-POSIX domain boundary test runnable on Windows."""
    from simulator.ephemeris.runtime import KernelTimeError

    def forbidden(*args, **kwargs):
        pytest.fail("filesystem touched on unsupported platform")

    monkeypatch.setattr(manifests, "secure_platform_supported", lambda: False)
    monkeypatch.setattr(manifests.os, "open", forbidden)
    with pytest.raises(KernelTimeError) as caught:
        read_local("/unused/record.json", limit=1024, missing="manifest_missing")
    assert str(caught.value) == caught.value.code == "runtime_unavailable"
