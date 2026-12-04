from __future__ import annotations

from dataclasses import replace

from cv_experiment.schema3 import (
    SIGNER_WORLD_V1,
    DataStatus,
    Handedness,
    Vec3,
    default_sign_skeleton,
)

from fingerspelling_asset_generator.pose_validation import validate_pose


def test_default_skeleton_is_exportable_with_explicit_warnings() -> None:
    report = validate_pose(default_sign_skeleton("BSL", "B"))

    assert report.status == "warning"
    assert report.can_export is True
    assert {issue.code for issue in report.warnings} == {"BODY_DEFAULT", "HAND_DEFAULT"}
    assert report.metrics["left_wrist_error_m"] == 0.0
    assert report.metrics["minimum_interhand_distance_m"] > 0.0


def test_detected_valid_skeleton_passes() -> None:
    skeleton = default_sign_skeleton("BSL", "B")
    skeleton = replace(
        skeleton,
        body=replace(skeleton.body, data_status=DataStatus.DETECTED),
        left_hand=replace(skeleton.left_hand, data_status=DataStatus.DETECTED),
        right_hand=replace(skeleton.right_hand, data_status=DataStatus.DETECTED),
    )

    report = validate_pose(skeleton)

    assert report.status == "pass"
    assert report.can_export is True
    assert report.issues == ()


def test_wrong_handedness_blocks_export() -> None:
    skeleton = default_sign_skeleton("BSL", "B")
    skeleton = replace(
        skeleton,
        left_hand=replace(skeleton.left_hand, handedness=Handedness.RIGHT),
    )

    report = validate_pose(skeleton)

    assert report.status == "fail"
    assert report.can_export is False
    assert "HANDEDNESS_MISMATCH" in {issue.code for issue in report.issues}


def test_body_hand_wrist_misalignment_blocks_export() -> None:
    skeleton = default_sign_skeleton("BSL", "B")
    skeleton = replace(
        skeleton,
        body=replace(skeleton.body, left_wrist=Vec3(2.0, 2.0, 2.0)),
    )

    report = validate_pose(skeleton)

    assert report.status == "fail"
    assert "WRIST_MISALIGNED" in {issue.code for issue in report.issues}


def test_degenerate_palm_and_bone_block_export() -> None:
    skeleton = default_sign_skeleton("BSL", "B")
    points = list(skeleton.left_hand.landmarks)
    points[5] = points[0]
    points[17] = points[0]
    skeleton = replace(
        skeleton,
        left_hand=replace(skeleton.left_hand, landmarks=tuple(points)),
        body=replace(skeleton.body, left_wrist=points[0]),
    )

    report = validate_pose(skeleton)
    codes = {issue.code for issue in report.issues}

    assert report.status == "fail"
    assert "ZERO_LENGTH_SEGMENT" in codes
    assert "PALM_FRAME_UNDEFINED" in codes


def test_unsupported_coordinate_system_blocks_export() -> None:
    skeleton = default_sign_skeleton("BSL", "B")
    coordinate_system = replace(SIGNER_WORLD_V1, units="centimeter")

    report = validate_pose(replace(skeleton, coordinate_system=coordinate_system))

    assert report.status == "fail"
    assert report.issues[0].code == "COORDINATE_SYSTEM_UNSUPPORTED"
