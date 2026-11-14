"""M6 Static Bundle, Public Assets & Fixture Redistribution Governance Auditor.

Enforces Surface 3.5 of docs/engineering/M6_PUBLIC_EXPOSURE_ENFORCEMENT.md:
Scans all frontend static fixtures, public assets, and shared contracts to ensure
zero bundled assets carry PRIVATE_RESEARCH_ONLY, CONDITIONAL, or BLOCKED tiers,
or raw PGDA restricted product references.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

AUDIT_DIRECTORIES = [
    ROOT / "apps/web/src/lib/explorer/fixtures",
    ROOT / "apps/web/public",
    ROOT / "packages/shared-contracts/fixtures",
]

FORBIDDEN_TIERS = {
    "PRIVATE_RESEARCH_ONLY",
    "CONDITIONAL",
    "BLOCKED",
}

FORBIDDEN_PATTERNS = [
    "pgda.gsfc.nasa.gov/products/78",
    "pgda.gsfc.nasa.gov/products/81",
    "pgda.gsfc.nasa.gov/products/90",
    "pgda.gsfc.nasa.gov/products/69",
    "pgda.gsfc.nasa.gov/products/104",
]


def audit_file(file_path: Path) -> list[str]:
    violations: list[str] = []
    text = file_path.read_text(encoding="utf-8")

    # 1. Pattern checks
    for pattern in FORBIDDEN_PATTERNS:
        if pattern in text:
            violations.append(f"Restricted PGDA reference detected: '{pattern}'")

    # 2. JSON structured checks
    if file_path.suffix == ".json":
        try:
            data = json.loads(text)
            violations.extend(_check_json_object(data, file_path))
        except json.JSONDecodeError as err:
            violations.append(f"Invalid JSON: {err}")

    return violations


def _check_json_object(obj: object, file_path: Path, path: str = "") -> list[str]:
    violations: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            current_path = f"{path}.{k}" if path else k
            if k == "redistribution_tier" and v in FORBIDDEN_TIERS:
                violations.append(
                    f"Forbidden redistribution tier '{v}' at '{current_path}'"
                )
            if k == "public_export_allowed" and v is False:
                violations.append(f"public_export_allowed is False at '{current_path}'")
            violations.extend(_check_json_object(v, file_path, current_path))
    elif isinstance(obj, (list, tuple)):
        for idx, item in enumerate(obj):
            violations.extend(_check_json_object(item, file_path, f"{path}[{idx}]"))
    return violations


def main() -> int:
    total_audited = 0
    all_violations: dict[str, list[str]] = {}

    for directory in AUDIT_DIRECTORIES:
        if not directory.exists():
            continue
        for file_path in directory.rglob("*"):
            if not file_path.is_file():
                continue
            if file_path.suffix not in {".json", ".geojson", ".txt", ".csv"}:
                continue

            total_audited += 1
            rel_path = file_path.relative_to(ROOT).as_posix()
            violations = audit_file(file_path)
            if violations:
                all_violations[rel_path] = violations

    print(f"=== M6 Static Bundle Auditor: Checked {total_audited} files ===")
    if all_violations:
        print(f"FAILED: Found {len(all_violations)} files with M6 policy violations:\n")
        for fpath, issues in all_violations.items():
            print(f"  File: {fpath}")
            for issue in issues:
                print(f"    - {issue}")
        return 1

    print(
        "PASS: Zero restricted research tiers or PGDA references in frontend bundles."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
