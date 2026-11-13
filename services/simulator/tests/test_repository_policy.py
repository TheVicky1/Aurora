from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest


def load_policy_module():
    source = Path(__file__).parents[3] / "scripts" / "check_repository_policy.py"
    specification = importlib.util.spec_from_file_location("repository_policy", source)
    assert specification and specification.loader
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def write_file(root: Path, relative: str, content: bytes = b"") -> Path:
    candidate = root / relative
    candidate.parent.mkdir(parents=True, exist_ok=True)
    candidate.write_bytes(content)
    return candidate


def make_symlink_or_skip(target: Path, link: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(target, link)
    except (NotImplementedError, OSError) as error:
        pytest.skip(f"symlink creation unavailable: {error}")


def test_repository_policy_allows_legitimate_small_files_and_unusual_names(tmp_path: Path) -> None:
    policy = load_policy_module()
    paths = ["README.md", "src/module.py", "tests/fixture.json", "docs/a file [draft].md"]
    for path in paths:
        write_file(tmp_path, path, b"synthetic")
    assert policy.violations(tmp_path, paths, 100) == []


@pytest.mark.parametrize("path", [".gitkeep", "data/raw/.gitkeep", "data/normalized/.gitkeep"])
def test_repository_policy_allows_only_zero_byte_sentinels(tmp_path: Path, path: str) -> None:
    policy = load_policy_module()
    write_file(tmp_path, path)
    assert policy.violations(tmp_path, [path], 0) == []


@pytest.mark.parametrize("content, limit", [(b"x", 10), (b"x" * 11, 10)])
def test_repository_policy_rejects_nonempty_and_oversized_gitkeep(
    tmp_path: Path, content: bytes, limit: int
) -> None:
    policy = load_policy_module()
    path = "data/raw/.gitkeep"
    write_file(tmp_path, path, content)
    assert policy.violations(tmp_path, [path], limit) == [
        f".gitkeep sentinel must be a zero-byte regular file: {path}"
    ]


@pytest.mark.parametrize(
    "path",
    [
        "terrain.JP2",
        "terrain.nC",
        "terrain.H5",
        "terrain.hDf5",
        "points.LAS",
        "points.lAz",
        "image.TIFF",
        "kernel.BSP",
        "kernel.CK",
        "kernel.spk",
        "kernel.PCK",
        "kernel.TF",
    ],
)
def test_repository_policy_rejects_case_insensitive_scientific_extensions(
    tmp_path: Path, path: str
) -> None:
    policy = load_policy_module()
    write_file(tmp_path, path, b"not a real payload")
    assert policy.violations(tmp_path, [path], 100) == [
        f"prohibited scientific binary format: {path}"
    ]


def test_repository_policy_rejects_extensionless_or_renamed_file_in_nested_protected_path(
    tmp_path: Path,
) -> None:
    policy = load_policy_module()
    path = "data/derived/nested/terrain-renamed"
    write_file(tmp_path, path, b"synthetic")
    assert policy.violations(tmp_path, [path], 100) == [f"protected data path: {path}"]


def test_repository_policy_rejects_lfs_pointer_and_canonical_prefix(tmp_path: Path) -> None:
    policy = load_policy_module()
    paths = ["pointer.dat", "pointer-like.txt"]
    write_file(
        tmp_path,
        paths[0],
        b"version https://git-lfs.github.com/spec/v1\noid sha256:" + b"0" * 64 + b"\nsize 1\n",
    )
    write_file(tmp_path, paths[1], b"version https://git-lfs.github.com/spec/v1-but-not-valid")
    assert policy.violations(tmp_path, paths, 1_000) == [
        "Git LFS pointer is prohibited: pointer.dat",
        "Git LFS pointer is prohibited: pointer-like.txt",
    ]


def test_repository_policy_allows_non_lfs_text_with_similar_words(tmp_path: Path) -> None:
    policy = load_policy_module()
    path = "docs/lfs.md"
    write_file(tmp_path, path, b"The versioned LFS policy is documented here.")
    assert policy.violations(tmp_path, [path], 100) == []


@pytest.mark.parametrize(
    "name", ["inside-link", "external-link", "dangling-link", "data/raw/.gitkeep"]
)
def test_repository_policy_rejects_all_tracked_symlinks(tmp_path: Path, name: str) -> None:
    policy = load_policy_module()
    inside_target = write_file(tmp_path, "source.txt", b"safe")
    if name == "inside-link":
        target = inside_target
    elif name == "external-link":
        target = Path(__file__)
    else:
        target = tmp_path / "does-not-exist"
    make_symlink_or_skip(target, tmp_path / name)
    assert policy.violations(tmp_path, [name], 100) == [f"tracked symlink is prohibited: {name}"]


def test_repository_policy_enforces_exact_size_boundary(tmp_path: Path) -> None:
    policy = load_policy_module()
    write_file(tmp_path, "exact.bin", b"x" * 10)
    write_file(tmp_path, "above.bin", b"x" * 11)
    assert policy.violations(tmp_path, ["exact.bin", "above.bin"], 10) == [
        "file exceeds 10 bytes: above.bin"
    ]


def test_repository_policy_rejects_tracked_path_despite_gitignore_and_missing_checkout(
    tmp_path: Path,
) -> None:
    policy = load_policy_module()
    ignored = "data/raw/previously-tracked.img"
    write_file(tmp_path, ".gitignore", b"data/raw/\n")
    write_file(tmp_path, ignored, b"synthetic")
    assert policy.violations(tmp_path, [ignored], 100) == [f"protected data path: {ignored}"]
    assert policy.violations(tmp_path, ["missing.bin"], 100) == [
        "tracked path is missing from checkout: missing.bin"
    ]


@pytest.mark.parametrize(
    "unsafe",
    ["../escape", "/absolute", "C:/absolute", "data//raw/file", "data/./raw/file"],
)
def test_repository_policy_rejects_unsafe_path_aliases(tmp_path: Path, unsafe: str) -> None:
    policy = load_policy_module()
    assert policy.violations(tmp_path, [unsafe], 100) == [f"unsafe Git path: {unsafe!r}"]


def test_tracked_paths_uses_nul_delimited_output_without_git_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    policy = load_policy_module()

    class Result:
        stdout = b"file with space.txt\0tab\tname.txt\0"

    def fake_run(*_args, **_kwargs):
        return Result()

    monkeypatch.setattr(policy.subprocess, "run", fake_run)
    assert policy.tracked_paths(tmp_path) == ["file with space.txt", "tab\tname.txt"]


@pytest.mark.parametrize(
    "path",
    [
        "data/snapshots/job-1/dem.bin",
        "data/runtime/cache.dat",
        "data/scratch/temp-part",
    ],
)
def test_repository_policy_protects_expanded_g1_data_directories(tmp_path: Path, path: str) -> None:
    policy = load_policy_module()
    write_file(tmp_path, path, b"synthetic")
    assert policy.violations(tmp_path, [path], 100) == [f"protected data path: {path}"]


@pytest.mark.parametrize(
    "path",
    [
        "data/snapshots/.gitkeep",
        "data/runtime/.gitkeep",
        "data/scratch/.gitkeep",
        "data/manifests/.gitkeep",
        "data/manifests/dataset_registry_v1.json",
        "data/manifests/kernels/de421_manifest.jsonl",
        "services/simulator/tests/fixtures/time_reference_cases.json",
        "packages/shared-contracts/fixtures/capabilities.current.json",
    ],
)
def test_repository_policy_preserves_synthetic_fixtures_and_metadata_manifests(
    tmp_path: Path, path: str
) -> None:
    policy = load_policy_module()
    content = b"" if path.endswith(".gitkeep") else b'{"synthetic": true}\n'
    write_file(tmp_path, path, content)
    assert policy.violations(tmp_path, [path], 100) == []


@pytest.mark.parametrize(
    "path,expected_prefix",
    [
        ("data/manifests/payload.bin", "prohibited non-manifest file in data/manifests/"),
        ("data/manifests/archive.zip", "prohibited non-manifest file in data/manifests/"),
        ("data/manifests/README.md", "prohibited non-manifest file in data/manifests/"),
        ("data/manifests/raw.tif", "prohibited scientific binary format: data/manifests/raw.tif"),
        ("moon_pa_de421.bpc", "prohibited scientific binary format: moon_pa_de421.bpc"),
        ("site01.xyzi", "prohibited scientific binary format: site01.xyzi"),
        ("psr_shapes.shp", "prohibited scientific binary format: psr_shapes.shp"),
        ("frame.tpc", "prohibited scientific binary format: frame.tpc"),
    ],
)
def test_repository_policy_rejects_non_manifest_files_and_added_scientific_suffixes(
    tmp_path: Path, path: str, expected_prefix: str
) -> None:
    policy = load_policy_module()
    write_file(tmp_path, path, b"synthetic")
    issues = policy.violations(tmp_path, [path], 100)
    assert len(issues) == 1
    assert issues[0].startswith(expected_prefix)
    assert path in issues[0]


@pytest.mark.parametrize(
    "path,expected_prefix",
    [
        ("data/verified/trusted_dem.tif", "protected data path: data/verified/trusted_dem.tif"),
        ("artifacts/dem.tif.gz", "prohibited scientific binary format: artifacts/dem.tif.gz"),
        ("artifacts/nac.img.bz2", "prohibited scientific binary format: artifacts/nac.img.bz2"),
        (
            "artifacts/tile.tif.aux.xml",
            "prohibited scientific binary format: artifacts/tile.tif.aux.xml",
        ),
        ("labels/nac_dtm.lbl", "prohibited scientific binary format: labels/nac_dtm.lbl"),
        ("catalog/person.cat", "prohibited scientific binary format: catalog/person.cat"),
        ("envi/header.hdr", "prohibited scientific binary format: envi/header.hdr"),
        ("crs/polar.prj", "prohibited scientific binary format: crs/polar.prj"),
        ("shapes/psr.geojson", "prohibited scientific binary format: shapes/psr.geojson"),
        ("bundles/archive.zip", "prohibited compressed archive artifact: bundles/archive.zip"),
        ("bundles/pack.tar.gz", "prohibited compressed archive artifact: bundles/pack.tar.gz"),
    ],
)
def test_repository_policy_rejects_verified_dir_compound_suffixes_labels_and_archives(
    tmp_path: Path, path: str, expected_prefix: str
) -> None:
    policy = load_policy_module()
    write_file(tmp_path, path, b"synthetic")
    issues = policy.violations(tmp_path, [path], 1024)
    assert issues == [expected_prefix]


@pytest.mark.parametrize(
    "path,payload,expected_prefix",
    [
        (
            "disguised/geotiff.dat",
            b"II*\x00\x08\x00\x00\x00",
            "prohibited scientific binary magic header:",
        ),
        (
            "disguised/hdf5.bin",
            b"\x89HDF\r\n\x1a\n\x00",
            "prohibited scientific binary magic header:",
        ),
        ("disguised/kernel.dat", b"DAF/SPK \x00\x00", "prohibited scientific binary magic header:"),
        (
            "disguised/pack.dat",
            b"PK\x03\x04\x14\x00",
            "prohibited compressed archive magic header:",
        ),
        (
            "disguised/pds3.txt",
            b"PDS_VERSION_ID = PDS3\nRECORD_TYPE = FIXED_LENGTH\nDATA_SET_ID = LRO-L-LOLA\n",
            "prohibited PDS label or SPICE kernel payload:",
        ),
        (
            "disguised/spice.txt",
            b"KPL/LSK\n\\begindata\nDELTET/DELTA_T_A = 32.184\n",
            "prohibited PDS label or SPICE kernel payload:",
        ),
        (
            "disguised/pds4.xml",
            b'<?xml version="1.0"?><Product_Observational xmlns="http://pds.nasa.gov/pds4/pds/v1"/>',
            "prohibited PDS label or SPICE kernel payload:",
        ),
        (
            "disguised/plot.png",
            b"\x89PNG\r\n\x1a\n\x00",
            "prohibited binary image raster outside docs/assets:",
        ),
        (
            "data/manifests/elevation_patch.json",
            b'{"elevation_grid": [[1.0, 2.0]]}',
            "prohibited derived scientific array inside data/manifests/:",
        ),
        (
            "outputs/horizon_profile.csv",
            b"azimuth_deg,elevation_m,horizon_elevation_deg\n0,10.0,1.2\n",
            "prohibited derived CSV grid/horizon output:",
        ),
    ],
)
def test_repository_policy_rejects_magic_byte_and_derived_payload_bypasses(
    tmp_path: Path, path: str, payload: bytes, expected_prefix: str
) -> None:
    policy = load_policy_module()
    write_file(tmp_path, path, payload)
    issues = policy.violations(tmp_path, [path], 4096)
    assert len(issues) == 1
    assert issues[0].startswith(expected_prefix)


def test_repository_policy_allows_web_public_assets_and_preserves_scientific_guards(
    tmp_path: Path,
) -> None:
    policy = load_policy_module()
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
    jpeg_bytes = b"\xff\xd8\xff" + b"\x00" * 100
    gzip_bytes = b"\x1f\x8b\x08" + b"\x00" * 100
    geotiff_bytes = b"II*\x00\x08\x00\x00\x00"

    # Legitimate web public assets: images, textures, pre-compressed bundles, 3D meshes (< 10 MiB)
    write_file(tmp_path, "apps/web/public/marketing/logo.png", png_bytes)
    write_file(tmp_path, "apps/web/public/marketing/photo.jpg", jpeg_bytes)
    write_file(tmp_path, "apps/web/public/marketing/public/models/nasa_lro_mesh.bin.gz", gzip_bytes)
    write_file(tmp_path, "apps/web/public/marketing/large_mesh.bin", b"x" * (2 * 1024 * 1024))

    allowed_paths = [
        "apps/web/public/marketing/logo.png",
        "apps/web/public/marketing/photo.jpg",
        "apps/web/public/marketing/public/models/nasa_lro_mesh.bin.gz",
        "apps/web/public/marketing/large_mesh.bin",
    ]
    assert policy.violations(tmp_path, allowed_paths, 1_048_576) == []

    # Unapproved archives under apps/web/public must still be rejected
    write_file(tmp_path, "apps/web/public/unapproved.bin.gz", gzip_bytes)
    assert policy.violations(tmp_path, ["apps/web/public/unapproved.bin.gz"], 1_048_576) == [
        "prohibited compressed archive artifact: apps/web/public/unapproved.bin.gz"
    ]

    # Prohibited scientific data disguised inside apps/web/public must still fail
    write_file(tmp_path, "apps/web/public/terrain.dem", b"synthetic")
    write_file(tmp_path, "apps/web/public/elevation.tif", b"synthetic")
    write_file(tmp_path, "apps/web/public/disguised.bin", geotiff_bytes)
    write_file(tmp_path, "apps/web/public/huge.bin", b"x" * (11 * 1024 * 1024))

    assert policy.violations(tmp_path, ["apps/web/public/terrain.dem"], 1_048_576) == [
        "prohibited scientific binary format: apps/web/public/terrain.dem"
    ]
    assert policy.violations(tmp_path, ["apps/web/public/elevation.tif"], 1_048_576) == [
        "prohibited scientific binary format: apps/web/public/elevation.tif"
    ]
    assert policy.violations(tmp_path, ["apps/web/public/disguised.bin"], 1_048_576) == [
        "prohibited scientific binary magic header: apps/web/public/disguised.bin"
    ]
    assert policy.violations(tmp_path, ["apps/web/public/huge.bin"], 1_048_576) == [
        f"file exceeds {policy.WEB_PUBLIC_MAX_BYTES} bytes: apps/web/public/huge.bin"
    ]
