from __future__ import annotations

import hashlib
from pathlib import Path

from scripts.build_hand_asset_v2 import build_asset

from fingerspelling_asset_generator.hand_asset import (
    ASSET_SCHEMA_V2,
    load_rigged_hand_asset,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SOURCE = REPOSITORY_ROOT / "hand-assets" / "opengameart-fps-arms-cc0-v1"


def _directory_hashes(root: Path) -> dict[str, str]:
    return {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.iterdir())
        if path.is_file()
    }


def test_v2_builder_is_deterministic_and_loadable(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"

    build_asset(SOURCE, first)
    build_asset(SOURCE, second)

    assert _directory_hashes(first) == _directory_hashes(second)
    asset = load_rigged_hand_asset(first)
    assert asset.asset_schema == ASSET_SCHEMA_V2
    assert asset.asset_version == "opengameart-fps-arms-cc0-v2"
    assert len(asset.left_mesh.vertices) == 6796
    assert len(asset.right_mesh.faces) == 13548
    assert asset.semantic_regions is not None
    assert asset.semantic_regions.surface_orientation_status.endswith(
        "pending-palm-calibration"
    )
