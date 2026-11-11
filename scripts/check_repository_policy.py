"""Reject prohibited public-repository data without reading scientific payloads."""

from __future__ import annotations

import argparse
import stat
import subprocess
import sys
from pathlib import Path

PROTECTED_DIRECTORIES = (
    "data/raw/",
    "data/snapshots/",
    "data/normalized/",
    "data/derived/",
    "data/runtime/",
    "data/kernels/",
    "data/scratch/",
)
MANIFEST_DIRECTORY = "data/manifests/"
MANIFEST_ALLOWED_SUFFIXES = {".json", ".jsonl"}
PROHIBITED_SUFFIXES = {
    ".bc",
    ".bil",
    ".bip",
    ".bpc",
    ".bsp",
    ".bsq",
    ".ck",
    ".cub",
    ".dbf",
    ".dem",
    ".dsk",
    ".dt0",
    ".dt1",
    ".fit",
    ".fits",
    ".fts",
    ".geotiff",
    ".gpkg",
    ".grd",
    ".grib",
    ".grib2",
    ".h5",
    ".hdf",
    ".hdf5",
    ".he5",
    ".img",
    ".j2k",
    ".jp2",
    ".las",
    ".laz",
    ".nc",
    ".netcdf",
    ".npy",
    ".npz",
    ".pck",
    ".shp",
    ".shx",
    ".spk",
    ".tf",
    ".ti",
    ".tif",
    ".tiff",
    ".tls",
    ".tm",
    ".tpc",
    ".tsc",
    ".vrt",
    ".xyzi",
}
LFS_SIGNATURE = b"version https://git-lfs.github.com/spec/v1"


def normalize(path: str) -> str:
    """Return a safe, POSIX-style relative Git path."""
    normalized = path.replace("\\", "/")
    parts = normalized.split("/")
    if (
        normalized.startswith("/")
        or (len(parts[0]) == 2 and parts[0][1] == ":")
        or any(part in {"", ".", ".."} for part in parts)
    ):
        raise ValueError("unsafe Git path")
    return normalized


def is_protected(path: str) -> bool:
    return any(path.casefold().startswith(directory) for directory in PROTECTED_DIRECTORIES)


def is_manifest_directory(path: str) -> bool:
    return path.casefold().startswith(MANIFEST_DIRECTORY)


def is_lfs_pointer(path: Path) -> bool:
    """Identify the canonical LFS pointer prefix without fetching any payload."""
    with path.open("rb") as handle:
        return handle.read(200).startswith(LFS_SIGNATURE)


def violations(root: Path, paths: list[str], maximum_bytes: int) -> list[str]:
    """Return policy violations for a complete list of Git-tracked paths.

    The guard deliberately does not classify arbitrary binary content. It denies
    protected locations, known scientific extensions, LFS pointers, symlinks,
    non-regular files, and files above the size limit.
    """
    found: list[str] = []
    for raw_path in paths:
        try:
            relative = normalize(raw_path)
        except ValueError:
            found.append(f"unsafe Git path: {raw_path!r}")
            continue

        candidate = root / relative
        try:
            metadata = candidate.lstat()
        except FileNotFoundError:
            found.append(f"tracked path is missing from checkout: {relative}")
            continue

        if stat.S_ISLNK(metadata.st_mode):
            found.append(f"tracked symlink is prohibited: {relative}")
            continue
        if not stat.S_ISREG(metadata.st_mode):
            found.append(f"tracked path is not a regular file: {relative}")
            continue
        if is_lfs_pointer(candidate):
            found.append(f"Git LFS pointer is prohibited: {relative}")
            continue

        # A sentinel is accepted only after all filesystem and signature checks.
        if Path(relative).name == ".gitkeep":
            if metadata.st_size == 0:
                continue
            found.append(f".gitkeep sentinel must be a zero-byte regular file: {relative}")
            continue
        if is_protected(relative):
            found.append(f"protected data path: {relative}")
            continue
        if Path(relative).suffix.casefold() in PROHIBITED_SUFFIXES:
            found.append(f"prohibited scientific binary format: {relative}")
            continue
        if is_manifest_directory(relative) and (
            Path(relative).suffix.casefold() not in MANIFEST_ALLOWED_SUFFIXES
        ):
            found.append(
                "prohibited non-manifest file in data/manifests/ "
                f"(only .json/.jsonl metadata allowed): {relative}"
            )
            continue
        if metadata.st_size > maximum_bytes:
            found.append(f"file exceeds {maximum_bytes} bytes: {relative}")
    return found


def tracked_paths(root: Path) -> list[str]:
    """Return every tracked path using Git's NUL-delimited path interface."""
    result = subprocess.run(["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True)
    return [item.decode("utf-8", "surrogateescape") for item in result.stdout.split(b"\0") if item]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-bytes", type=int, default=1_048_576)
    arguments = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    failures = violations(root, tracked_paths(root), arguments.max_bytes)
    if not failures:
        print("Repository data policy passed.")
        return 0
    print("Repository data policy failed:", *failures, sep="\n- ", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
