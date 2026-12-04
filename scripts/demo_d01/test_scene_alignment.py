"""Coordinate boundary regressions; no native models or network needed."""

from copy import deepcopy

import numpy as np
import pytest

from scripts.demo_d01.scene_alignment import align_import


def fixture(sides=("left", "right")):
    hands, meshes, targets = [], {}, {}
    for i, side in enumerate(sides):
        pts = np.array([[i * 0.3 + j * 0.001, -0.1 + j * 0.004, j * 0.0002] for j in range(21)])
        hands.append(
            {
                "side": side,
                "scene_points": pts.tolist(),
                "layout_z": 0.0,
                "x": [1, 2, 3],
                "betas": [0.0] * 10,
            }
        )
        meshes[f"points_{i}"] = pts.copy()
        meshes[f"vertices_{i}"] = pts.copy() + [0.002, 0.003, 0]
        meshes[f"raw_vertices_{i}"] = pts.copy()
        targets[side] = (pts * 0.5 + [0.04, 0.43, -0.1]).tolist()
    return hands, meshes, targets


@pytest.mark.parametrize("sides", [("left", "right"), ("left",), ("right",)])
def test_import_uses_editor_origin_and_one_scale(sides):
    hands, meshes, targets = fixture(sides)
    before = deepcopy(meshes)
    saved_hands = deepcopy(hands)
    result = align_import(hands, meshes, targets, 1000)
    assert result["pixel_scale"] == pytest.approx(2000)
    np.testing.assert_allclose(result["scene_origin_xy_m"], [0.04, 0.43])
    for i, h in enumerate(hands):
        np.testing.assert_allclose(h["scene_points"], targets[h["side"]])
        np.testing.assert_array_equal(meshes[f"raw_vertices_{i}"], before[f"raw_vertices_{i}"])
        assert h["x"] == saved_hands[i]["x"] and h["betas"] == saved_hands[i]["betas"]
        np.testing.assert_allclose(
            np.diff(meshes[f"vertices_{i}"], axis=0), 0.5 * np.diff(before[f"vertices_{i}"], axis=0)
        )
        # World -> original photo-space inversion used for subsequent edits.
        recovered = (meshes[f"points_{i}"][:, :2] - result["scene_origin_xy_m"]) / 0.5
        np.testing.assert_allclose(recovered, before[f"points_{i}"][:, :2], atol=1e-12)


def test_degenerate_wrist_span_uses_palm_not_unbounded_scale():
    hands, meshes, targets = fixture()
    for key in ("vertices_1", "points_1"):
        meshes[key][:, 0] -= 0.3
    hands[1]["scene_points"] = meshes["points_1"].tolist()
    targets["right"] = targets["left"]
    result = align_import(hands, meshes, targets, 1000)
    assert "MCP" in result["scene_alignment"]["method"]
    assert result["pixel_scale"] == pytest.approx(2000)


def test_inverted_identity_fails_before_applying_alignment():
    hands, meshes, targets = fixture()
    targets["left"], targets["right"] = targets["right"], targets["left"]
    before = deepcopy(meshes)
    with pytest.raises(ValueError, match="Incompatible"):
        align_import(hands, meshes, targets, 1000)
    for key in meshes:
        np.testing.assert_array_equal(meshes[key], before[key])
