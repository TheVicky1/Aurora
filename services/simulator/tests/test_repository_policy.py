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
