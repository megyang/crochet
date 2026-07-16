#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "evals" / "licensed" / "manifest.json"
ALLOWED_LICENSES = {"self_owned", "licensed", "public_domain"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate licensed crochet eval metadata.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--release", action="store_true", help="Enforce minimum release coverage")
    args = parser.parse_args()
    payload = json.loads(args.manifest.read_text())
    assets = payload.get("assets", [])
    errors: list[str] = []
    supported = ambiguous = 0
    seen: set[str] = set()
    for index, asset in enumerate(assets):
        prefix = f"asset[{index}]"
        asset_id = asset.get("id")
        if not asset_id or asset_id in seen:
            errors.append(f"{prefix}: missing or duplicate id")
        seen.add(asset_id)
        if asset.get("license") not in ALLOWED_LICENSES:
            errors.append(f"{prefix}: license must be one of {sorted(ALLOWED_LICENSES)}")
        relative_path = asset.get("path")
        if not relative_path or Path(relative_path).is_absolute() or ".." in Path(relative_path).parts:
            errors.append(f"{prefix}: path must be a safe relative path")
        if not asset.get("accepted_stitches"):
            errors.append(f"{prefix}: accepted_stitches is required")
        if asset.get("should_abstain"):
            ambiguous += 1
        else:
            supported += 1
    targets = payload["release_targets"]
    if args.release:
        if supported < targets["supported_closeups"]:
            errors.append(f"supported coverage {supported}/{targets['supported_closeups']}")
        if ambiguous < targets["ambiguous_closeups"]:
            errors.append(f"ambiguous coverage {ambiguous}/{targets['ambiguous_closeups']}")
    print(f"licensed eval manifest: {len(assets)} assets ({supported} supported, {ambiguous} ambiguous)")
    for error in errors:
        print(f"  ERROR {error}")
    if not args.release and not assets:
        print("  fixture debt: add licensed assets before using photographic accuracy claims")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
