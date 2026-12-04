from dataclasses import replace
from math import inf, nan

import pytest
from cv_experiment.schema3 import DataStatus, Handedness, SignSkeleton, Vec3, default_sign_skeleton

from fingerspelling_asset_generator.joint_editor import (
    ALL_JOINTS,
    JointComponent,
    JointEditSession,
    JointRef,
    joint_name,
    joint_position,
)


def shifted(point: Vec3, x: float, y: float, z: float) -> Vec3:
    return Vec3(point.x + x, point.y + y, point.z + z)


def offsets_from_wrist(landmarks: tuple[Vec3, ...]) -> tuple[Vec3, ...]:
    wrist = landmarks[0]
    return tuple(
        Vec3(point.x - wrist.x, point.y - wrist.y, point.z - wrist.z)
        for point in landmarks
    )


def asymmetric_skeleton() -> SignSkeleton:
    skeleton = default_sign_skeleton("BSL", "B")
    left_wrist = Vec3(-0.25, 0.5, -0.125)
    right_wrist = Vec3(0.25, 0.5, -0.125)
    left_offsets = tuple(Vec3(index / 64, index / 128, -index / 256) for index in range(21))
    right_offsets = tuple(Vec3(-index / 32, index / 256, index / 512) for index in range(21))
    return replace(
        skeleton,
        body=replace(skeleton.body, left_wrist=left_wrist, right_wrist=right_wrist),
        left_hand=replace(
            skeleton.left_hand,
            data_status=DataStatus.DETECTED,
            landmarks=tuple(
                shifted(left_wrist, offset.x, offset.y, offset.z) for offset in left_offsets
            ),
        ),
        right_hand=replace(
            skeleton.right_hand,
            data_status=DataStatus.DEFAULT,
            landmarks=tuple(
                shifted(right_wrist, offset.x, offset.y, offset.z) for offset in right_offsets
            ),
        ),
    )


def test_all_joint_refs_cover_exactly_fifty_schema_records():
    assert len(ALL_JOINTS) == 50
    assert len(set(ALL_JOINTS)) == 50
    assert JointRef(JointComponent.BODY, 11) in ALL_JOINTS
    assert JointRef(JointComponent.LEFT_HAND, 20) in ALL_JOINTS
    assert JointRef(JointComponent.RIGHT_HAND, 20) in ALL_JOINTS


def test_joint_names_positions_and_selection_use_stable_addresses():
    skeleton = default_sign_skeleton("BSL", "B")
    body_ref = JointRef(JointComponent.BODY, 11)
    hand_ref = JointRef(JointComponent.LEFT_HAND, 8)
    session = JointEditSession(skeleton)

    assert joint_name(body_ref) == "Left Shoulder"
    assert joint_name(hand_ref) == "Left Hand Index Tip"
    assert joint_position(skeleton, body_ref) == skeleton.body.left_shoulder
    assert joint_position(skeleton, hand_ref) == skeleton.left_hand.landmarks[8]
    assert all(joint_position(skeleton, ref) in skeleton.all_points() for ref in ALL_JOINTS)
    session.select(hand_ref)
    assert session.selected == hand_ref


def test_invalid_joint_reference_is_rejected():
    invalid = JointRef(JointComponent.BODY, 0)
    session = JointEditSession(default_sign_skeleton("BSL", "B"))

    with pytest.raises(ValueError, match="Unknown joint reference"):
        session.select(invalid)
    with pytest.raises(ValueError, match="Unknown joint reference"):
        joint_position(session.current, invalid)


def test_body_wrist_translation_moves_the_whole_hand_and_no_other_side():
    session = JointEditSession(default_sign_skeleton("BSL", "B"))
    before = session.current
    session.move_by(JointRef(JointComponent.BODY, 15), Vec3(0.1, 0.2, -0.3))
    assert session.current.body.left_wrist == shifted(before.body.left_wrist, 0.1, 0.2, -0.3)
    assert session.current.left_hand.landmarks[0] == session.current.body.left_wrist
    assert session.current.left_hand.landmarks[8] == shifted(
        before.left_hand.landmarks[8], 0.1, 0.2, -0.3
    )
    assert session.current.right_hand == before.right_hand


def test_index_mcp_moves_only_index_distal_chain():
    session = JointEditSession(default_sign_skeleton("BSL", "B"))
    before = session.current.left_hand.landmarks
    session.move_by(JointRef(JointComponent.LEFT_HAND, 5), Vec3(0.01, 0.0, 0.0))
    assert session.current.left_hand.landmarks[5:9] != before[5:9]
    assert session.current.left_hand.landmarks[9:13] == before[9:13]


def test_hand_wrist_and_body_wrist_have_the_same_editing_effect():
    original = default_sign_skeleton("BSL", "B")
    body_session = JointEditSession(original)
    hand_session = JointEditSession(original)
    delta = Vec3(-0.04, 0.02, 0.01)

    body_session.move_by(JointRef(JointComponent.BODY, 15), delta)
    hand_session.move_by(JointRef(JointComponent.LEFT_HAND, 0), delta)

    assert hand_session.current == body_session.current


def test_shoulder_moves_arm_and_hand_but_not_hips_or_other_side():
    session = JointEditSession(default_sign_skeleton("BSL", "B"))
    before = session.current
    delta = Vec3(0.1, 0.0, 0.0)

    session.move_by(JointRef(JointComponent.BODY, 11), delta)

    assert session.current.body.left_shoulder == shifted(before.body.left_shoulder, 0.1, 0, 0)
    assert session.current.body.left_elbow == shifted(before.body.left_elbow, 0.1, 0, 0)
    assert session.current.body.left_wrist == shifted(before.body.left_wrist, 0.1, 0, 0)
    assert session.current.left_hand.landmarks[20] == shifted(
        before.left_hand.landmarks[20], 0.1, 0, 0
    )
    assert session.current.body.left_hip == before.body.left_hip
    assert session.current.body.right_shoulder == before.body.right_shoulder
    assert session.current.right_hand == before.right_hand


def test_fingertip_move_changes_only_the_selected_record():
    session = JointEditSession(default_sign_skeleton("BSL", "B"))
    before = session.current

    session.move_to(JointRef(JointComponent.RIGHT_HAND, 20), Vec3(1.0, 2.0, 3.0))

    assert session.current.right_hand.landmarks[20] == Vec3(1.0, 2.0, 3.0)
    assert session.current.right_hand.landmarks[:20] == before.right_hand.landmarks[:20]
    assert session.current.body == before.body
    assert session.current.left_hand == before.left_hand


def test_hip_translation_preserves_origin_with_opposite_peer_delta():
    session = JointEditSession(default_sign_skeleton("BSL", "B"))
    session.move_by(JointRef(JointComponent.BODY, 23), Vec3(0.02, 0.01, -0.03))
    left, right = session.current.body.left_hip, session.current.body.right_hip
    assert ((left.x + right.x) / 2, (left.y + right.y) / 2, (left.z + right.z) / 2) == (
        0,
        0,
        0,
    )


def test_many_drag_previews_commit_as_one_undo_step():
    original = default_sign_skeleton("BSL", "B")
    session = JointEditSession(original)
    wrist = JointRef(JointComponent.BODY, 15)
    session.begin_gesture(wrist)
    session.preview_gesture(Vec3(0.01, 0.0, 0.0))
    session.preview_gesture(Vec3(0.03, 0.0, 0.0))
    session.commit_gesture()
    assert session.can_undo
    assert session.edit_count == 1
    session.undo()
    assert session.current == original
    assert not session.can_undo


def test_gesture_preview_uses_total_delta_and_cancel_restores_start():
    original = default_sign_skeleton("BSL", "B")
    session = JointEditSession(original)
    fingertip = JointRef(JointComponent.LEFT_HAND, 8)
    session.begin_gesture(fingertip)

    session.preview_gesture(Vec3(0.01, 0.0, 0.0))
    session.preview_gesture(Vec3(0.03, 0.0, 0.0))

    assert joint_position(session.current, fingertip) == shifted(
        joint_position(original, fingertip), 0.03, 0, 0
    )
    session.cancel_gesture()
    assert session.current == original
    assert session.edit_count == 0
    assert not session.can_undo


def test_no_op_edits_and_gestures_do_not_create_history():
    session = JointEditSession(default_sign_skeleton("BSL", "B"))
    fingertip = JointRef(JointComponent.LEFT_HAND, 8)

    session.move_by(fingertip, Vec3(0.0, 0.0, 0.0))
    session.begin_gesture(fingertip)
    session.preview_gesture(Vec3(0.0, 0.0, 0.0))
    session.commit_gesture()

    assert session.edit_count == 0
    assert not session.can_undo
    assert not session.is_dirty


def test_reset_restores_original_as_an_undoable_zero_count_edit():
    original = default_sign_skeleton("BSL", "B")
    session = JointEditSession(original)
    session.move_by(JointRef(JointComponent.LEFT_HAND, 8), Vec3(0.01, 0, 0))
    edited = session.current

    session.reset()

    assert session.current == original
    assert session.edit_count == 0
    assert session.can_undo
    session.undo()
    assert session.current == edited
    assert session.edit_count == 1


def test_reset_clears_count_when_edits_already_restored_original_coordinates():
    original = default_sign_skeleton("BSL", "B")
    session = JointEditSession(original)
    fingertip = JointRef(JointComponent.LEFT_HAND, 8)
    session.move_by(fingertip, Vec3(0.01, 0, 0))
    session.move_by(fingertip, Vec3(-0.01, 0, 0))
    assert session.current == original
    assert session.edit_count == 2

    session.reset()

    assert session.current == original
    assert session.edit_count == 0
    session.undo()
    assert session.current == original
    assert session.edit_count == 2


def test_saved_baseline_controls_dirty_state_without_clearing_undo():
    session = JointEditSession(default_sign_skeleton("BSL", "B"))
    session.move_by(JointRef(JointComponent.LEFT_HAND, 8), Vec3(0.01, 0, 0))
    session.mark_saved()
    assert not session.is_dirty
    assert session.can_undo
    session.undo()
    assert session.is_dirty


def test_swap_hands_exchanges_local_offsets_and_keeps_target_wrists():
    session = JointEditSession(asymmetric_skeleton())
    before = session.current
    left_offsets = offsets_from_wrist(before.left_hand.landmarks)
    right_offsets = offsets_from_wrist(before.right_hand.landmarks)
    session.swap_hands()
    assert session.current.left_hand.landmarks[0] == session.current.body.left_wrist
    assert session.current.right_hand.landmarks[0] == session.current.body.right_wrist
    assert offsets_from_wrist(session.current.left_hand.landmarks) == right_offsets
    assert offsets_from_wrist(session.current.right_hand.landmarks) == left_offsets
    assert session.current.left_hand.handedness is Handedness.LEFT
    assert session.current.right_hand.handedness is Handedness.RIGHT
    assert session.current.left_hand.data_status is DataStatus.DEFAULT
    assert session.current.right_hand.data_status is DataStatus.DETECTED
    assert session.current.body == before.body
    assert session.edit_count == 1
    session.undo()
    assert session.current == before


def test_swap_hands_fixes_handedness_to_each_target_side():
    skeleton = asymmetric_skeleton()
    wrong_handedness = replace(
        skeleton,
        left_hand=replace(skeleton.left_hand, handedness=Handedness.RIGHT),
        right_hand=replace(skeleton.right_hand, handedness=Handedness.LEFT),
    )
    session = JointEditSession(wrong_handedness)

    session.swap_hands()

    assert session.current.left_hand.handedness is Handedness.LEFT
    assert session.current.right_hand.handedness is Handedness.RIGHT


@pytest.mark.parametrize("invalid", [Vec3(nan, 0, 0), Vec3(0, inf, 0), Vec3(0, 0, -inf)])
def test_non_finite_movement_is_rejected_without_changing_state(invalid: Vec3):
    original = default_sign_skeleton("BSL", "B")
    session = JointEditSession(original)
    wrist = JointRef(JointComponent.BODY, 15)

    with pytest.raises(ValueError, match="finite"):
        session.move_by(wrist, invalid)

    assert session.current == original
    assert not session.can_undo


def test_non_finite_gesture_preview_is_rejected_without_changing_state():
    original = default_sign_skeleton("BSL", "B")
    session = JointEditSession(original)
    session.begin_gesture(JointRef(JointComponent.LEFT_HAND, 8))

    with pytest.raises(ValueError, match="finite"):
        session.preview_gesture(Vec3(nan, 0, 0))

    assert session.current == original
    session.cancel_gesture()
