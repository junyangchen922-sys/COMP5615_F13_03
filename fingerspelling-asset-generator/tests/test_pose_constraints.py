from __future__ import annotations

import json
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from cv_experiment.schema3 import Vec3, default_sign_skeleton, load_sign_skeleton
from cv_experiment.schema3.connections import HAND_CONNECTIONS

from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.pose_constraints import (
    DEFAULT_JOINT_LIMITS,
    build_hand_local_frame,
    constrain_pose,
    contact_constraints_from_pairs,
    detect_segment_collisions,
)
from fingerspelling_asset_generator.pose_retarget import retarget_pose_constrained

REPOSITORY = Path(__file__).resolve().parents[2]
V2_ASSET = REPOSITORY / "hand-assets" / "opengameart-fps-arms-cc0-v2"
GOLDEN = Path(__file__).parent / "fixtures" / "illustration_golden" / "v2"


def _array(hand) -> np.ndarray:
    return np.asarray(
        [[point.x, point.y, point.z] for point in hand.landmarks],
        dtype=np.float64,
    )


def _replace_hand_points(skeleton, side: str, points: np.ndarray):
    hand = skeleton.left_hand if side == "left" else skeleton.right_hand
    updated = replace(
        hand,
        landmarks=tuple(Vec3(*map(float, point)) for point in points),
    )
    body = skeleton.body
    if side == "left":
        return replace(
            skeleton,
            left_hand=updated,
            body=replace(body, left_wrist=updated.landmarks[0]),
        )
    return replace(
        skeleton,
        right_hand=updated,
        body=replace(body, right_wrist=updated.landmarks[0]),
    )


def _segment_lengths(points: np.ndarray) -> np.ndarray:
    return np.asarray(
        [np.linalg.norm(points[end] - points[start]) for start, end in HAND_CONNECTIONS]
    )


def test_local_frames_are_orthonormal_and_right_handed() -> None:
    skeleton = default_sign_skeleton("BSL", "B")

    for hand in (skeleton.left_hand, skeleton.right_hand):
        frame = build_hand_local_frame(hand)
        np.testing.assert_allclose(frame.matrix.T @ frame.matrix, np.eye(3), atol=1e-10)
        assert np.linalg.det(frame.matrix) == pytest.approx(1.0, abs=1e-10)
        assert frame.matrix.flags.writeable is False


def test_joint_limit_clamps_reversal_without_mutating_source_or_bone_lengths() -> None:
    skeleton = default_sign_skeleton("BSL", "B")
    points = _array(skeleton.left_hand)
    parent = points[6] - points[5]
    points[7] = points[6] - parent
    points[8] = points[7] - parent * 0.8
    skeleton = _replace_hand_points(skeleton, "left", points)
    before = _array(skeleton.left_hand).copy()

    result = constrain_pose(skeleton)
    after = _array(result.skeleton.left_hand)

    np.testing.assert_array_equal(_array(skeleton.left_hand), before)
    np.testing.assert_allclose(_segment_lengths(after), _segment_lengths(before), atol=1e-10)
    first = after[6] - after[5]
    second = after[7] - after[6]
    angle = math.degrees(
        math.acos(
            float(
                np.clip(
                    np.dot(first, second) / (np.linalg.norm(first) * np.linalg.norm(second)),
                    -1.0,
                    1.0,
                )
            )
        )
    )
    assert angle <= DEFAULT_JOINT_LIMITS.max_pip_turn_deg + 1e-8
    assert any(item.code == "JOINT_TURN_CLAMPED" for item in result.report.corrections)
    assert result.report.source_unchanged


def test_planar_contact_restores_pair_delta_and_keeps_every_depth_value() -> None:
    skeleton = default_sign_skeleton("BSL", "B")
    points = _array(skeleton.left_hand)
    parent = points[6] - points[5]
    points[7] = points[6] - parent
    points[8] = points[7] - parent * 0.8
    skeleton = _replace_hand_points(skeleton, "left", points)
    contacts = contact_constraints_from_pairs(skeleton, ((8, 8),))
    source_z = {
        "left": _array(skeleton.left_hand)[:, 2].copy(),
        "right": _array(skeleton.right_hand)[:, 2].copy(),
    }

    result = constrain_pose(skeleton, contacts)
    left = result.skeleton.left_hand.landmarks[8]
    right = result.skeleton.right_hand.landmarks[8]
    actual = np.asarray([right.x - left.x, right.y - left.y])

    np.testing.assert_allclose(actual, contacts[0].target_delta_xy_m, atol=1e-12)
    np.testing.assert_array_equal(_array(result.skeleton.left_hand)[:, 2], source_z["left"])
    np.testing.assert_array_equal(_array(result.skeleton.right_hand)[:, 2], source_z["right"])
    assert result.report.max_contact_error_ratio == pytest.approx(0.0, abs=1e-12)
    assert result.report.depth_inferred is False


def test_collision_diagnostic_reports_interior_finger_segment_crossing() -> None:
    skeleton = default_sign_skeleton("BSL", "B")
    points = _array(skeleton.left_hand)
    centre = points[6].copy()
    points[6] = centre + [-0.02, 0.0, 0.0]
    points[7] = centre + [0.02, 0.0, 0.0]
    points[10] = centre + [0.0, -0.02, 0.0]
    points[11] = centre + [0.0, 0.02, 0.0]
    skeleton = _replace_hand_points(skeleton, "left", points)

    collisions = detect_segment_collisions(skeleton)

    assert any(
        item.first_hand == item.second_hand == "left"
        and {item.first_segment, item.second_segment} == {(6, 7), (10, 11)}
        and item.distance_m == pytest.approx(0.0, abs=1e-12)
        for item in collisions
    )


@pytest.mark.parametrize("case_name", ["B_05", "E_05", "F_05", "M_05"])
def test_golden_pose_meets_phase2_contact_and_rig_tip_thresholds(
    case_name: str,
) -> None:
    case = GOLDEN / case_name
    expected = json.loads((case / "expected.json").read_text(encoding="utf-8"))
    pairs = tuple(
        (item["left_landmark"], item["right_landmark"]) for item in expected["contact_candidates"]
    )
    skeleton = load_sign_skeleton(case / "source")
    contacts = contact_constraints_from_pairs(
        skeleton,
        pairs,
        source="golden-contact-candidate",
    )

    result = retarget_pose_constrained(
        load_rigged_hand_asset(V2_ASSET),
        skeleton,
        contacts,
    )

    assert result.method == "constrained-retarget-v1"
    assert result.render_skeleton is not None
    assert result.quality_report is not None
    assert result.quality_report.source_unchanged
    assert result.quality_report.max_contact_error_ratio <= 0.05
    assert result.quality_report.max_rig_fingertip_error_ratio <= 0.03
    assert np.all(np.isfinite(result.bone_transforms))


def test_contact_builder_uses_persisted_image_observations() -> None:
    case = GOLDEN / "B_05"
    skeleton = load_sign_skeleton(case / "source")
    body = json.loads((case / "source" / "body.json").read_text(encoding="utf-8"))
    observations = body["metadata"]["image_observations"]

    from fingerspelling_asset_generator.pose_constraints import (
        contact_constraints_from_image_observations,
    )

    constraints = contact_constraints_from_image_observations(
        skeleton,
        ((16, 8),),
        observations,
    )

    left = skeleton.left_hand.landmarks[16]
    right = skeleton.right_hand.landmarks[8]
    assert constraints[0].source == "schema3-image-observations-v1"
    np.testing.assert_allclose(
        constraints[0].target_delta_xy_m,
        (right.x - left.x, right.y - left.y),
        atol=1e-12,
    )
