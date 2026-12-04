"""Validate every distributable rigged-hand asset before packaging."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--require", action="store_true")
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(repo_root / "fingerspelling-asset-generator" / "src"))
    from fingerspelling_asset_generator.hand_asset import (  # noqa: PLC0415
        HandAssetError,
        discover_rigged_hand_asset,
        load_rigged_hand_asset,
    )

    asset_root = repo_root / "hand-assets"
    candidates = sorted(path.parent for path in asset_root.glob("*/asset_manifest.json"))
    if not candidates:
        message = "No rigged-hand runtime asset is installed under hand-assets/<version>."
        if args.require:
            print(message, file=sys.stderr)
            return 1
        print(f"{message} Building the legacy skeleton-only demo.")
        return 0
    try:
        assets = [load_rigged_hand_asset(path) for path in candidates]
    except HandAssetError as error:
        print(f"Rigged-hand asset validation failed: {error}", file=sys.stderr)
        return 1
    for asset in assets:
        print(
            f"Validated {asset.asset_version}: "
            f"{len(asset.left_mesh.vertices)} left vertices, "
            f"{len(asset.right_mesh.vertices)} right vertices, "
            f"{asset.licence.spdx}"
        )
    try:
        active = discover_rigged_hand_asset()
    except HandAssetError as error:
        print(f"Active hand-asset selection failed: {error}", file=sys.stderr)
        return 1
    print(f"Active rigged-hand asset: {active.asset_version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
