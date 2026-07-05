from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read_json(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _check(name: str, actual: str | None, expected: str, errors: list[str]) -> None:
    if actual != expected:
        errors.append(f"{name}: expected {expected!r}, got {actual!r}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("version", help="Release version without a leading v, for example 1.0.0")
    args = parser.parse_args()
    version = args.version.removeprefix("v")
    errors: list[str] = []

    manifest = _read_json("custom_components/config_editor/manifest.json")
    package = _read_json("package.json")
    package_lock = _read_json("package-lock.json")
    const_source = (ROOT / "custom_components/config_editor/const.py").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")

    _check("manifest.json version", manifest.get("version"), version, errors)
    _check("package.json version", package.get("version"), version, errors)
    _check("package-lock root version", package_lock.get("version"), version, errors)
    _check(
        "package-lock package version",
        package_lock.get("packages", {}).get("", {}).get("version"),
        version,
        errors,
    )

    const_match = re.search(r'^PANEL_ASSET_VERSION = "([^"]+)"$', const_source, re.MULTILINE)
    _check("const.py PANEL_ASSET_VERSION", const_match.group(1) if const_match else None, version, errors)

    if not re.search(rf"^## {re.escape(version)}(?:\s+-|\s*$)", changelog, re.MULTILINE):
        errors.append(f"CHANGELOG.md: missing release heading for {version!r}")

    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"release version {version} is consistent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
