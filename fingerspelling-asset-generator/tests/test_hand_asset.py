from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from fingerspelling_asset_generator.hand_asset import (
    ASSET_SCHEMA,
    ASSET_SCHEMA_V2,
    CREASE_SCHEMA,
    JOINT_MAPPING_SCHEMA,
    RIG_SCHEMA,
    SEMANTIC_REGIONS_SCHEMA,
    HandAssetError,
    discover_rigged_hand_asset,
    load_rigged_hand_asset,
)


def _write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, sort_keys=True, separators=(",", ":")),
        encoding="utf-8",
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _asset_fixture(root: Path) -> Path:
    root.mkdir()
    vertices = np.asarray(
        [[0.0, 0.0, 0.0], [0.1, 0.0, 0.0], [0.0, 0.1, 0.0]],
        dtype=np.float64,
    )
    faces = np.asarray([[0, 1, 2]], dtype=np.int64)
    joint_indices = np.zeros((3, 4), dtype=np.int64)
    joint_weights = np.zeros((3, 4), dtype=np.float64)
    joint_weights[:, 0] = 1.0
    for hand in ("left", "right"):
        np.savez(
            root / f"{hand}_hand.npz",
            vertices=vertices,
            faces=faces,
            joint_indices=joint_indices,
            joint_weights=joint_weights,
        )
    bones = [
        {
            "name": f"joint-{index:02d}",
            "parent": None if index == 0 else f"joint-{index - 1:02d}",
            "rest_head": [index * 0.01, 0.0, 0.0],
            "rest_tail": [(index + 1) * 0.01, 0.0, 0.0],
        }
        for index in range(21)
    ]
    _write_json(
        root / "rig.json",
        {"schema": RIG_SCHEMA, "rig_version": "fixture-rig-v1", "bones": bones},
    )
    mapping = [f"joint-{index:02d}" for index in range(21)]
    _write_json(
        root / "joint_mapping.json",
        {
            "schema": JOINT_MAPPING_SCHEMA,
            "mapping_version": "mediapipe21-v1",
            "left": mapping,
            "right": mapping,
        },
    )
    curve_points = [
        {"triangle": 0, "barycentric": [1.0, 0.0, 0.0]},
        {"triangle": 0, "barycentric": [0.0, 1.0, 0.0]},
    ]
    _write_json(
        root / "crease_curves.json",
        {
            "schema": CREASE_SCHEMA,
            "curves": [
                {"id": "left-crease-01", "hand": "left", "points": curve_points}
            ],
        },
    )
    _write_json(
        root / "material_profile.json",
        {"style_profile": "instruction-line-art-v1"},
    )
    (root / "LICENSE.txt").write_text("CC0 fixture asset\n", encoding="utf-8")
    files = {
        path.name: _sha256(path)
        for path in root.iterdir()
        if path.name != "asset_manifest.json"
    }
    _write_json(
        root / "asset_manifest.json",
        {
            "schema": ASSET_SCHEMA,
            "asset_version": "fixture-hands-v1",
            "units": "meter",
            "coordinate_system": "signer_world_v1",
            "licence": {
                "spdx": "CC0-1.0",
                "source_url": "https://example.invalid/fixture",
                "redistributable": True,
                "license_file": "LICENSE.txt",
            },
            "files": files,
        },
    )
    return root


def _rewrite_manifest(root: Path, transform) -> None:
    path = root / "asset_manifest.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    transform(value)
    _write_json(path, value)


def test_loads_complete_redistributable_asset(tmp_path: Path) -> None:
    asset = load_rigged_hand_asset(_asset_fixture(tmp_path / "asset"))

    assert asset.asset_version == "fixture-hands-v1"
    assert asset.licence.spdx == "CC0-1.0"
    assert asset.rig.version == "fixture-rig-v1"
    assert len(asset.rig.bones) == 21
    assert asset.joint_mapping["right"][8] == "joint-08"
    assert asset.left_mesh.vertices.shape == (3, 3)
    assert asset.right_mesh.joint_weights.flags.writeable is False
    assert asset.crease_curves[0].curve_id == "left-crease-01"


def test_rejects_asset_without_redistribution_permission(tmp_path: Path) -> None:
    root = _asset_fixture(tmp_path / "asset")
    _rewrite_manifest(
        root, lambda value: value["licence"].update(redistributable=False)
    )

    with pytest.raises(HandAssetError, match="redistribution"):
        load_rigged_hand_asset(root)


def test_rejects_tampered_file_before_parsing(tmp_path: Path) -> None:
    root = _asset_fixture(tmp_path / "asset")
    (root / "rig.json").write_text("{}", encoding="utf-8")

    with pytest.raises(HandAssetError, match="hash mismatch for rig.json"):
        load_rigged_hand_asset(root)


def test_rejects_missing_manifest_file_entry(tmp_path: Path) -> None:
    root = _asset_fixture(tmp_path / "asset")
    _rewrite_manifest(root, lambda value: value["files"].pop("LICENSE.txt"))

    with pytest.raises(HandAssetError, match="missing=.*LICENSE.txt"):
        load_rigged_hand_asset(root)


def test_rejects_invalid_skin_weights(tmp_path: Path) -> None:
    root = _asset_fixture(tmp_path / "asset")
    mesh_path = root / "left_hand.npz"
    with np.load(mesh_path, allow_pickle=False) as archive:
        arrays = {name: archive[name].copy() for name in archive.files}
    arrays["joint_weights"][0] = [0.5, 0.0, 0.0, 0.0]
    np.savez(mesh_path, **arrays)
    _rewrite_manifest(
        root,
        lambda value: value["files"].update(
            {"left_hand.npz": _sha256(mesh_path)}
        ),
    )

    with pytest.raises(HandAssetError, match="weights must sum to one"):
        load_rigged_hand_asset(root)


def test_rejects_crease_outside_mesh(tmp_path: Path) -> None:
    root = _asset_fixture(tmp_path / "asset")
    path = root / "crease_curves.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    value["curves"][0]["points"][0]["triangle"] = 99
    _write_json(path, value)
    _rewrite_manifest(
        root,
        lambda manifest: manifest["files"].update(
            {"crease_curves.json": _sha256(path)}
        ),
    )

    with pytest.raises(HandAssetError, match="invalid triangle"):
        load_rigged_hand_asset(root)

def _upgrade_fixture_to_v2(root: Path) -> Path:
    semantic_path = root / "semantic_regions.json"
    hand = {
        "anatomical": ["palm"],
        "surface": ["positive-z"],
        "cuff_edges": [[0, 1]],
    }
    _write_json(
        semantic_path,
        {
            "schema": SEMANTIC_REGIONS_SCHEMA,
            "version": "fixture-regions-v1",
            "surface_orientation_status": "axis-labelled-pending-palm-calibration",
            "hands": {"left": hand, "right": hand},
        },
    )
    _rewrite_manifest(
        root,
        lambda value: (
            value.update(schema=ASSET_SCHEMA_V2, asset_version="fixture-hands-v2"),
            value["files"].update(
                {"semantic_regions.json": _sha256(semantic_path)}
            ),
        ),
    )
    return root


def test_loads_v2_semantic_regions(tmp_path: Path) -> None:
    asset = load_rigged_hand_asset(
        _upgrade_fixture_to_v2(_asset_fixture(tmp_path / "asset"))
    )

    assert asset.asset_schema == ASSET_SCHEMA_V2
    assert asset.semantic_regions is not None
    assert asset.semantic_regions.version == "fixture-regions-v1"
    assert asset.semantic_regions.anatomical["left"] == ("palm",)
    assert asset.semantic_regions.surface["right"] == ("positive-z",)
    assert asset.semantic_regions.cuff_edges["left"] == ((0, 1),)


def test_rejects_v2_semantic_face_count_mismatch(tmp_path: Path) -> None:
    root = _upgrade_fixture_to_v2(_asset_fixture(tmp_path / "asset"))
    path = root / "semantic_regions.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    value["hands"]["left"]["anatomical"] = []
    _write_json(path, value)
    _rewrite_manifest(
        root,
        lambda manifest: manifest["files"].update(
            {"semantic_regions.json": _sha256(path)}
        ),
    )

    with pytest.raises(HandAssetError, match="anatomical must label every face"):
        load_rigged_hand_asset(root)


def test_repository_v2_asset_is_valid_and_smoothed() -> None:
    root = (
        Path(__file__).resolve().parents[2]
        / "hand-assets"
        / "opengameart-fps-arms-cc0-v2"
    )
    asset = load_rigged_hand_asset(root)

    assert asset.asset_schema == ASSET_SCHEMA_V2
    assert len(asset.left_mesh.vertices) == 6796
    assert len(asset.left_mesh.faces) == 13548
    assert asset.semantic_regions is not None
    assert len(asset.semantic_regions.anatomical["left"]) == 13548
    assert len(asset.semantic_regions.cuff_edges["left"]) == 34


def test_active_asset_selector_keeps_v1_as_runtime_default() -> None:
    asset = discover_rigged_hand_asset()

    assert asset.asset_version == "opengameart-fps-arms-cc0-v1"
    assert asset.semantic_regions is None

