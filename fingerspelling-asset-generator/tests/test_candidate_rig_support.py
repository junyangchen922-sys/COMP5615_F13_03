"""Regression checks for candidate-required, backwards-compatible rig support."""

from pathlib import Path

import numpy as np
import pytest
from cv_experiment.schema3 import load_sign_skeleton

from fingerspelling_asset_generator.hand_asset import (
    HandAssetError,
    _load_mesh,
    load_rigged_hand_asset,
)
from fingerspelling_asset_generator.illustration_fidelity import retarget_fidelity
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin

ROOT = Path(__file__).resolve().parents[2]


def test_fifth_influence_changes_actual_deformation(tmp_path):
    vertices = np.array([[0.0, 0.0, 0.0], [0.1, 0.0, 0.0], [0.0, 0.1, 0.0]])
    path = tmp_path / "mesh.npz"
    np.savez(
        path,
        vertices=vertices,
        faces=[[0, 1, 2]],
        joint_indices=np.tile(np.arange(5), (3, 1)),
        joint_weights=np.tile([0.15, 0.15, 0.15, 0.15, 0.4], (3, 1)),
    )
    mesh = _load_mesh(path, "left", 5)
    transforms = np.repeat(np.eye(4)[None], 5, axis=0)
    transforms[4, 0, 3] = 0.2
    result = linear_blend_skin(mesh, transforms)
    np.testing.assert_allclose(result.vertices, vertices + [0.08, 0, 0], atol=1e-12)


@pytest.mark.parametrize("width", [0, 33])
def test_influence_width_is_bounded(tmp_path, width):
    path = tmp_path / "mesh.npz"
    np.savez(
        path,
        vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0]],
        faces=[[0, 1, 2]],
        joint_indices=np.zeros((3, width)),
        joint_weights=np.ones((3, width)),
    )
    with pytest.raises(HandAssetError, match="1 to 32"):
        _load_mesh(path, "left", 1)


def test_candidate_preserves_extra_thumb_metacarpal_and_pose():
    asset = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
    source = (
        ROOT / "fingerspelling-asset-generator/tests/fixtures/illustration_golden/v2/E_05/source"
    )
    sk = load_sign_skeleton(source)
    result = retarget_fidelity(asset, sk)
    assert result.render_skeleton is sk
    assert asset.left_mesh.joint_weights.shape[1] == 11
    for side, suffix in [("left", "L"), ("right", "R")]:
        bones = {b.name: (i, b) for i, b in enumerate(asset.rig.bones)}
        index, b = bones["palm_thumb." + suffix]
        hand_index, _ = bones["hand." + suffix]
        transform = result.bone_transforms[index]
        hand = result.bone_transforms[hand_index]
        head = np.asarray(b.rest_head)
        np.testing.assert_allclose(
            transform[:3, :3] @ head + transform[:3, 3],
            hand[:3, :3] @ head + hand[:3, 3],
            atol=1e-10,
        )
        tail = np.asarray(b.rest_tail)
        target = getattr(sk, side + "_hand").landmarks[1]
        np.testing.assert_allclose(
            transform[:3, :3] @ tail + transform[:3, 3], [target.x, target.y, target.z], atol=1e-10
        )
