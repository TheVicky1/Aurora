"""Reject prohibited public-repository data without reading scientific payloads."""

from __future__ import annotations

import argparse
import re
import stat
import subprocess
import sys
from pathlib import Path

PROTECTED_DIRECTORIES = (
    "data/raw/",
    "data/snapshots/",
    "data/normalized/",
    "data/derived/",
    "data/verified/",
    "data/runtime/",
    "data/kernels/",
    "data/scratch/",
)
MANIFEST_DIRECTORY = "data/manifests/"
MANIFEST_ALLOWED_SUFFIXES = {".json", ".jsonl"}
WEB_PUBLIC_DIRECTORY = "apps/web/public/"
WEB_PUBLIC_MAX_BYTES = 10_485_760
APPROVED_COMPRESSED_WEB_ASSETS = {
    "apps/web/public/marketing/public/models/nasa_lro_mesh.bin.gz",
}
PROHIBITED_SUFFIXES = {
    ".aux.xml",
    ".bc",
    ".bil",
    ".bip",
    ".bpc",
    ".bsp",
    ".bsq",
    ".cat",
    ".ck",
    ".cub",
    ".dbf",
    ".dem",
    ".dsk",
    ".dt0",
    ".dt1",
    ".fit",
    ".fits",
    ".fmt",
    ".fts",
    ".geojson",
    ".geotiff",
    ".gml",
    ".gpkg",
    ".grd",
    ".grib",
    ".grib2",
    ".h5",
    ".hdf",
    ".hdf5",
    ".hdr",
    ".he5",
    ".img",
    ".j2k",
    ".jp2",
    ".kml",
    ".kmz",
    ".las",
    ".laz",
    ".lbl",
    ".lblx",
    ".nc",
    ".netcdf",
    ".npy",
    ".npz",
    ".pck",
    ".prj",
    ".shp",
    ".shx",
    ".spk",
    ".tab",
    ".tf",
    ".tfw",
    ".ti",
    ".tif",
    ".tiff",
    ".tls",
    ".tm",
    ".topojson",
    ".tpc",
    ".tsc",
    ".vrt",
    ".xyzi",
}
PROHIBITED_ARCHIVE_SUFFIXES = {
    ".7z",
    ".bz2",
    ".gz",
    ".tar",
    ".tgz",
    ".xz",
    ".zip",
    ".zst",
}
LFS_SIGNATURE = b"version https://git-lfs.github.com/spec/v1"
_MAGIC_BYTES_HEADER_READ = 16_384
_TEXT_DERIVED_MAX_SCAN_BYTES = 1_048_576
_GEOJSON_FEATURE_COLLECTION_RE = re.compile(r'"type"\s*:\s*"FeatureCollection"')
_PDS3_VERSION_RE = re.compile(rb"(?im)^\s*PDS_VERSION_ID\s*=")
_PDS3_META_RE = re.compile(rb"(?im)^\s*(?:RECORD_TYPE|\^IMAGE|DATA_SET_ID)\s*=")
_PDS4_ROOT_RE = re.compile(
    rb"(?is)^\s*(?:\xef\xbb\xbf)?(?:<\?xml\b[^>]*\?>\s*)?<Product_Observational\b"
)
_PDS4_NS_RE = re.compile(rb"(?i)https?://pds\.nasa\.gov/pds4|pds\.nasa\.gov/pds4")
_SPICE_BEGINDATA_RE = re.compile(rb"(?im)^\s*\\begindata\s*$")
_SPICE_MARKER_RE = re.compile(rb"(?im)(?:^\s*KPL/|FRAME_|DELTET/|NAIF)")
_DERIVED_PAYLOAD_KEYS = (
    '"elevation_grid"',
    '"elevation_samples"',
    '"horizon_angles_deg"',
    '"horizon_profile"',
    '"illumination_grid"',
    '"psr_mask"',
    '"terrain_patch"',
    '"solar_elevation_series"',
)
_DERIVED_CSV_HEADERS = {
    "elevation_m",
    "horizon_elevation_deg",
    "azimuth_deg",
    "ldec_count",
    "effective_resolution_m",
    "uncertainty_m",
}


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


def is_web_public_asset(path: str) -> bool:
    return path.casefold().startswith(WEB_PUBLIC_DIRECTORY)


def is_lfs_pointer(path: Path) -> bool:
    """Identify the canonical LFS pointer prefix without fetching any payload."""
    with path.open("rb") as handle:
        return handle.read(200).startswith(LFS_SIGNATURE)


def has_prohibited_scientific_suffix(relative: str) -> bool:
    """Detect scientific suffixes including compound forms like .tif.gz or .tif.aux.xml."""
    lower_name = Path(relative).name.casefold()
    if any(lower_name.endswith(suffix) for suffix in PROHIBITED_SUFFIXES):
        return True
    suffixes = [suffix.casefold() for suffix in Path(relative).suffixes]
    return any(suffix in PROHIBITED_SUFFIXES for suffix in suffixes)


def has_prohibited_archive_suffix(relative: str) -> bool:
    suffixes = [suffix.casefold() for suffix in Path(relative).suffixes]
    return any(suffix in PROHIBITED_ARCHIVE_SUFFIXES for suffix in suffixes)


def _inspect_content_violation(
    path: Path, relative: str, *, scan_limit_bytes: int | None = None
) -> str | None:
    """Detect disguised NASA/scientific binaries, SPICE kernels, archives, and derived tables."""
    with path.open("rb") as handle:
        head = handle.read(_MAGIC_BYTES_HEADER_READ)

    if (
        head.startswith((b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"))
        or head.startswith(b"\x89HDF\r\n\x1a\n")
        or head.startswith((b"CDF\x01", b"CDF\x02"))
        or head.startswith(b"SIMPLE  =")
        or head.startswith(b"\x00\x00\x00\x0cjP  \r\n\x87\n")
        or head.startswith(b"\x93NUMPY")
        or head.startswith((b"DAF/SPK ", b"DAF/CK  ", b"DAF/PCK ", b"DAS/DSK "))
    ):
        return f"prohibited scientific binary magic header: {relative}"

    if (
        head.startswith(
            (
                b"PK\x03\x04",
                b"PK\x05\x06",
                b"\x1f\x8b\x08",
                b"BZh",
                b"\xfd7zXZ\x00",
                b"7z\xbc\xaf'\x1c",
            )
        )
        and relative not in APPROVED_COMPRESSED_WEB_ASSETS
    ):
        return f"prohibited compressed archive magic header: {relative}"

    if head.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")) and not (
        relative.startswith("docs/assets/") or is_web_public_asset(relative)
    ):
        return f"prohibited binary image raster outside docs/assets: {relative}"

    if (
        (_PDS3_VERSION_RE.search(head) and _PDS3_META_RE.search(head))
        or (_PDS4_ROOT_RE.search(head) and _PDS4_NS_RE.search(head))
        or (_SPICE_BEGINDATA_RE.search(head) and _SPICE_MARKER_RE.search(head))
    ):
        return f"prohibited PDS label or SPICE kernel payload: {relative}"

    # Detect small restricted derived terrain/horizon/illumination payloads stored in data/ or CSVs.
    suffix = Path(relative).suffix.casefold()
    effective_scan_cap = (
        max(_TEXT_DERIVED_MAX_SCAN_BYTES, scan_limit_bytes)
        if scan_limit_bytes is not None
        else _TEXT_DERIVED_MAX_SCAN_BYTES
    )
    if suffix in {".json", ".jsonl", ".csv"} and path.stat().st_size <= effective_scan_cap:
        text = path.read_text(encoding="utf-8", errors="ignore")
        if any(key in text for key in _DERIVED_PAYLOAD_KEYS):
            if is_manifest_directory(relative):
                return f"prohibited derived scientific array inside data/manifests/: {relative}"
            if relative.casefold().startswith("data/"):
                return f"prohibited derived scientific array inside data/: {relative}"
        if (
            relative.startswith("data/")
            or not relative.startswith(("docs/", "packages/", "services/simulator/tests/"))
        ) and _GEOJSON_FEATURE_COLLECTION_RE.search(text):
            return f"prohibited GeoJSON derived payload: {relative}"
        if suffix == ".csv" and not relative.startswith("docs/"):
            first_line = text.splitlines()[0] if text.splitlines() else ""
            cols = {col.strip().casefold() for col in first_line.split(",")}
            if cols & _DERIVED_CSV_HEADERS:
                return f"prohibited derived CSV grid/horizon output: {relative}"

    return None


def violations(root: Path, paths: list[str], maximum_bytes: int) -> list[str]:
    """Return policy violations for a complete list of Git-tracked paths.

    Denies protected locations, scientific extensions (including compound suffixes),
    PDS labels, compressed archives, scientific/archive magic headers, small derived
    scientific dumps, LFS pointers, symlinks, non-regular files, and files above
    the size limit.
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
        if has_prohibited_scientific_suffix(relative):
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
        if (
            has_prohibited_archive_suffix(relative)
            and relative not in APPROVED_COMPRESSED_WEB_ASSETS
        ):
            found.append(f"prohibited compressed archive artifact: {relative}")
            continue
        effective_max = WEB_PUBLIC_MAX_BYTES if is_web_public_asset(relative) else maximum_bytes
        content_issue = _inspect_content_violation(
            candidate, relative, scan_limit_bytes=effective_max
        )
        if content_issue is not None:
            found.append(content_issue)
            continue
        if metadata.st_size > effective_max:
            found.append(f"file exceeds {effective_max} bytes: {relative}")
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
