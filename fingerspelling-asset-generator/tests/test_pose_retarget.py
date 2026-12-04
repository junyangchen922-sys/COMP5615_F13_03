from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from cv_experiment.schema3 import Vec3, default_sign_skeleton

from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.pose_retarget import (
    PoseRetargetError,
    retarget_pose,
)

ASSET_ROOT = (
    Path(__file__).resolve().parents[2]
    / "hand-assets"
    / "opengameart-fps-arms-cc0-v1"
)


def _asset():
    return load_rigged_hand_asset(ASSET_ROOT)


def _apply(transform: np.ndarray, point: tuple[float, float, float]) -> np.ndarray:
    value = np.asarray(point, dtype=np.float64)
    return transform[:3, :3] @ value + transform[:3, 3]


def test_default_pose_retargets_and_deforms_both_real_meshes() -> None:
    asset = _asset()
    skeleton = default_sign_skeleton("BSL", "B")

    result = retarget_pose(asset, skeleton)
    left = linear_blend_skin(asset.left_mesh, result.bone_transforms)
    right = linear_blend_skin(asset.right_mesh, result.bone_transforms)

    assert result.method == "landmark-direction-retarget-v1"
    assert result.bone_transforms.shape == (len(asset.rig.bones), 4, 4)
    assert result.bone_transforms.flags.writeable is False
    assert result.hand_scales["left"] > 0.0
    assert result.hand_scales["right"] > 0.0
    assert np.all(np.isfinite(left.vertices))
    assert np.all(np.isfinite(right.vertices))
    assert np.linalg.norm(
        left.vertices.mean(axis=0)
        - np.asarray(
            [
                skeleton.left_hand.landmarks[0].x,
                skeleton.left_hand.landmarks[0].y,
                skeleton.left_hand.landmarks[0].z,
            ]
        )
    ) < 0.2


def test_distal_index_bone_aligns_with_landmark_segment() -> None:
    asset = _asset()
    skeleton = default_sign_skeleton("BSL", "B")
    result = retarget_pose(asset, skeleton)
    index = next(
        i for i, bone in enumerate(asset.rig.bones) if bone.name == "f_index.03.L"
    )
    bone = asset.rig.bones[index]
    posed = _apply(result.bone_transforms[index], bone.rest_tail) - _apply(
        result.bone_transforms[index], bone.rest_head
    )
    target = np.asarray(
        [
            skeleton.left_hand.landmarks[8].x - skeleton.left_hand.landmarks[7].x,
            skeleton.left_hand.landmarks[8].y - skeleton.left_hand.landmarks[7].y,
            skeleton.left_hand.landmarks[8].z - skeleton.left_hand.landmarks[7].z,
        ]
    )

    cosine = float(np.dot(posed, target) / (np.linalg.norm(posed) * np.linalg.norm(target)))
    assert cosine == pytest.approx(1.0, abs=1e-8)


def test_invalid_pose_is_rejected_before_retargeting() -> None:
    asset = _asset()
    skeleton = default_sign_skeleton("BSL", "B")
    points = list(skeleton.left_hand.landmarks)
    points[5] = points[0]
    points[17] = points[0]
    skeleton = replace(
        skeleton,
        left_hand=replace(skeleton.left_hand, landmarks=tuple(points)),
        body=replace(skeleton.body, left_wrist=Vec3(points[0].x, points[0].y, points[0].z)),
    )

    with pytest.raises(PoseRetargetError, match="PALM_FRAME_UNDEFINED"):
        retarget_pose(asset, skeleton)
