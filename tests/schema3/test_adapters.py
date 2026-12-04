from __future__ import annotations

import math
from dataclasses import astuple
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from cv_experiment.estimators.base import EstimationResult, HandEstimate, PoseEstimationResult
from cv_experiment.schema3 import (
    BODY_LANDMARK_IDS,
    DataStatus,
    Handedness,
    Schema3Documents,
    Vec3,
    default_body,
    load_sign_skeleton,
)
from cv_experiment.schema3.adapters import (
    adapt_hand_estimate,
    build_schema3_documents,
    build_signer_frame,
)
from cv_experiment.schema3.templates import DEFAULT_POSE

from .factories import (
    detected_pose,
    hand_result,
    left_hand_only,
    no_hands,
    no_pose,
    right_hand_only,
    two_hands,
    write_sample,
)


def points_by_id(landmarks: Any) -> dict[int, tuple[float, float, float]]:
    return {
        int(point["id"]): (float(point["x"]), float(point["y"]), float(point["z"]))
        for point in landmarks
    }


def midpoint(
    first: tuple[float, float, float], second: tuple[float, float, float]
) -> tuple[float, float, float]:
    return (
        (first[0] + second[0]) / 2.0,
        (first[1] + second[1]) / 2.0,
        (first[2] + second[2]) / 2.0,
    )


def component_statuses(documents: Schema3Documents) -> tuple[str, str, str]:
    return (
        str(documents.body["body"]["data_status"]),  # type: ignore[index]
        str(documents.left_hand["data_status"]),
        str(documents.right_hand["data_status"]),
    )


def assert_documents_pass_full_round_trip(
    documents: Schema3Documents, sample_root: Path
) -> None:
    body_path = write_sample(
        sample_root,
        dict(documents.body),
        dict(documents.left_hand),
        dict(documents.right_hand),
    )
    skeleton = load_sign_skeleton(body_path)
    assert len(skeleton.all_points()) == 50


def test_detected_pose_defines_signer_world_frame() -> None:
    documents = build_schema3_documents(
        two_hands(), detected_pose(), sign_language="ASL", symbol="A"
    )
    body = documents.body["body"]["landmarks"]  # type: ignore[index]
    hips = points_by_id(body)

    assert midpoint(hips[23], hips[24]) == pytest.approx((0.0, 0.0, 0.0))
    assert tuple(hips) == BODY_LANDMARK_IDS
    assert documents.body["coordinate_system"]["z_axis"] == "away_from_viewer"  # type: ignore[index]


@pytest.mark.parametrize(
    ("hands", "pose", "statuses"),
    [
        (two_hands(), detected_pose(), ("detected", "detected", "detected")),
        (two_hands(), no_pose(), ("default", "detected", "detected")),
        (left_hand_only(), detected_pose(), ("detected", "detected", "default")),
        (right_hand_only(), detected_pose(), ("detected", "default", "detected")),
        (left_hand_only(), no_pose(), ("default", "detected", "default")),
        (right_hand_only(), no_pose(), ("default", "default", "detected")),
        (no_hands(), detected_pose(), ("detected", "default", "default")),
        (no_hands(), no_pose(), ("default", "default", "default")),
    ],
)
def test_every_missing_component_combination_uses_complete_templates(
    hands: EstimationResult,
    pose: PoseEstimationResult,
    statuses: tuple[str, str, str],
    tmp_path: Path,
) -> None:
    documents = build_schema3_documents(
        hands, pose, sign_language="ASL", symbol="A"
    )

    assert component_statuses(documents) == statuses
    assert_documents_pass_full_round_trip(documents, tmp_path)


def test_camera_facing_pose_produces_right_handed_signer_axes() -> None:
    points = np.zeros((33, 3), dtype=np.float64)
    points[23] = (1.0, 0.0, 0.0)
    points[24] = (-1.0, 0.0, 0.0)
    points[11] = (0.5, -1.0, 0.0)
    points[12] = (-0.5, -1.0, 0.0)
    points[13:17] = ((0.5, -1.5, 0.1), (-0.5, -1.5, 0.1), (0.5, -2.0, 0.2), (-0.5, -2.0, 0.2))

    frame = build_signer_frame(points)

    np.testing.assert_allclose(frame.matrix, np.diag((-1.0, -1.0, 1.0)), atol=1e-12)
    assert np.linalg.det(frame.matrix) == pytest.approx(1.0)
    transformed_right_hip = (points[24] - frame.origin) @ frame.matrix.T
    assert transformed_right_hip == pytest.approx((1.0, 0.0, 0.0))


def test_missing_pose_uses_fixed_right_handed_camera_rotation() -> None:
    frame = build_signer_frame(None)

    np.testing.assert_array_equal(frame.matrix, np.diag((-1.0, -1.0, 1.0)))
    assert np.linalg.det(frame.matrix) == pytest.approx(1.0)


def test_degenerate_pose_axes_fall_back_deterministically(tmp_path: Path) -> None:
    points = np.zeros((33, 3), dtype=np.float64)
    pose = PoseEstimationResult(points, {"backend": "mediapipe_pose"}, 0.0)

    first = build_schema3_documents(no_hands(), pose, sign_language="ASL", symbol="A")
    second = build_schema3_documents(no_hands(), pose, sign_language="ASL", symbol="A")

    assert component_statuses(first)[0] == "default"
    assert first == second
    assert_documents_pass_full_round_trip(first, tmp_path)


def test_nonnumeric_pose_detection_uses_default_body() -> None:
    pose = PoseEstimationResult(
        np.full((33, 3), "not-a-number", dtype=object),
        {"backend": "mediapipe_pose"},
        0.0,
    )

    documents = build_schema3_documents(
        no_hands(), pose, sign_language="ASL", symbol="A"
    )

    assert component_statuses(documents) == ("default", "default", "default")


@pytest.mark.parametrize("unused_landmark_id", [0, 32])
def test_nonfinite_unused_pose_rows_do_not_default_or_reanchor_components(
    tmp_path: Path,
    unused_landmark_id: int,
) -> None:
    clean_pose = detected_pose()
    points = clean_pose.world_joints.copy()  # type: ignore[union-attr]
    points[unused_landmark_id] = (float("nan"), float("nan"), float("nan"))
    pose = PoseEstimationResult(points, clean_pose.estimator_metadata, 0.0)
    expected = build_schema3_documents(
        two_hands(), clean_pose, sign_language="ASL", symbol="A"
    )

    documents = build_schema3_documents(
        two_hands(), pose, sign_language="ASL", symbol="A"
    )

    assert component_statuses(documents) == ("detected", "detected", "detected")
    assert documents == expected
    assert_documents_pass_full_round_trip(documents, tmp_path)


def test_nonfinite_required_pose_row_defaults_only_the_body_component(
    tmp_path: Path,
) -> None:
    pose = detected_pose()
    points = pose.world_joints.copy()  # type: ignore[union-attr]
    points[13] = (float("nan"), 0.0, 0.0)

    documents = build_schema3_documents(
        two_hands(),
        PoseEstimationResult(points, pose.estimator_metadata, 0.0),
        sign_language="ASL",
        symbol="A",
    )

    assert component_statuses(documents) == ("default", "detected", "detected")
    assert_documents_pass_full_round_trip(documents, tmp_path)


def test_post_transform_pose_overflow_uses_coherent_default_scene(
    tmp_path: Path,
) -> None:
    points = np.zeros((33, 3), dtype=np.float64)
    root_two = math.sqrt(2.0)
    x_axis = np.asarray((1.0 / root_two, 1.0 / root_two, 0.0))
    shoulder_midpoint = np.asarray((-1.0, 1.0, 0.0))
    points[23] = -x_axis
    points[24] = x_axis
    points[11] = shoulder_midpoint - 0.25 * x_axis
    points[12] = shoulder_midpoint + 0.25 * x_axis
    points[13] = (np.finfo(np.float64).max, np.finfo(np.float64).max, 0.0)
    pose = PoseEstimationResult(points, {"backend": "mediapipe_pose"}, 0.0)

    documents = build_schema3_documents(
        two_hands(), pose, sign_language="ASL", symbol="A"
    )

    assert component_statuses(documents) == ("default", "detected", "detected")
    assert_documents_pass_full_round_trip(documents, tmp_path)


def test_hamer_shape_is_scaled_from_metric_reference_and_anchored() -> None:
    model_points = np.asarray(DEFAULT_POSE, dtype=np.float64) * 2.0
    metric_points = np.asarray(DEFAULT_POSE, dtype=np.float64) * 0.08
    estimate = HandEstimate(
        image_joints=np.zeros((21, 3), dtype=np.float64),
        spatial_joints=model_points,
        metric_reference_joints=metric_points,
        handedness="Left",
        handedness_score=0.99,
        spatial_metadata={"source": "hamer", "unit": "model_unit"},
    )
    wrist = default_body().left_wrist

    hand = adapt_hand_estimate(
        estimate,
        wrist,
        build_signer_frame(detected_pose().world_joints),
        Handedness.LEFT,
    )

    adapted_distance = math.dist(astuple(hand.landmarks[0]), astuple(hand.landmarks[9]))
    reference_distance = float(np.linalg.norm(metric_points[9] - metric_points[0]))
    assert hand.data_status is DataStatus.DETECTED
    assert adapted_distance == pytest.approx(reference_distance, abs=1e-6)
    assert hand.landmarks[0] == wrist


def test_detected_hand_uses_camera_rotation_before_wrist_anchor() -> None:
    estimate = left_hand_only().hands[0]
    wrist = default_body().left_wrist

    hand = adapt_hand_estimate(
        estimate, wrist, build_signer_frame(None), Handedness.LEFT
    )

    reference = estimate.metric_reference_joints
    assert reference is not None
    expected_delta = (reference[9] - reference[0]) * np.asarray((-1.0, -1.0, 1.0))
    actual_delta = np.asarray(astuple(hand.landmarks[9])) - np.asarray(astuple(wrist))
    np.testing.assert_allclose(actual_delta, expected_delta, atol=1e-9)
    assert hand.landmarks[0] == wrist


def test_degenerate_detected_hand_becomes_complete_default() -> None:
    estimate = HandEstimate(
        image_joints=np.zeros((21, 3)),
        spatial_joints=np.zeros((21, 3)),
        metric_reference_joints=np.zeros((21, 3)),
        handedness="Left",
    )
    wrist = Vec3(-0.4, 0.2, 0.1)

    hand = adapt_hand_estimate(
        estimate, wrist, build_signer_frame(None), Handedness.LEFT
    )

    assert hand.data_status is DataStatus.DEFAULT
    assert len(hand.landmarks) == 21
    assert hand.landmarks[0] == wrist
    assert len(set(hand.landmarks)) > 1


def test_detected_body_with_degenerate_standard_edge_becomes_default(
    tmp_path: Path,
) -> None:
    pose = detected_pose()
    points = pose.world_joints.copy()  # type: ignore[union-attr]
    points[15] = points[13]

    documents = build_schema3_documents(
        no_hands(),
        PoseEstimationResult(points, pose.estimator_metadata, 0.0),
        sign_language="ASL",
        symbol="A",
    )

    assert component_statuses(documents) == ("default", "default", "default")
    assert_documents_pass_full_round_trip(documents, tmp_path)


def test_detected_hand_with_degenerate_standard_edge_becomes_default() -> None:
    estimate = left_hand_only().hands[0]
    assert estimate.spatial_joints is not None
    assert estimate.metric_reference_joints is not None
    source = estimate.spatial_joints.copy()
    reference = estimate.metric_reference_joints.copy()
    source[1] = source[0]
    reference[1] = reference[0]
    degenerate = HandEstimate(
        image_joints=estimate.image_joints,
        spatial_joints=source,
        metric_reference_joints=reference,
        handedness=estimate.handedness,
        handedness_score=estimate.handedness_score,
        spatial_metadata=estimate.spatial_metadata,
    )

    hand = adapt_hand_estimate(
        degenerate,
        default_body().left_wrist,
        build_signer_frame(detected_pose().world_joints),
        Handedness.LEFT,
    )

    assert hand.data_status is DataStatus.DEFAULT


def test_labeled_hands_keep_anatomical_identity_when_detection_order_changes() -> None:
    reversed_result = two_hands()
    reversed_result.hands.reverse()

    documents = build_schema3_documents(
        reversed_result, detected_pose(), sign_language="ASL", symbol="A"
    )
    body_points = points_by_id(documents.body["body"]["landmarks"])  # type: ignore[index]
    left_points = points_by_id(documents.left_hand["landmarks"])
    right_points = points_by_id(documents.right_hand["landmarks"])

    assert left_points[1][0] < body_points[15][0]
    assert right_points[1][0] > body_points[16][0]


def test_nested_body_metadata_has_no_aliases_with_caller() -> None:
    metadata: dict[str, object] = {
        "source": "unit-test",
        "details": {"labels": ["original"]},
    }

    documents = build_schema3_documents(
        hand_result(),
        no_pose(),
        sign_language="ASL",
        symbol="A",
        metadata=metadata,
    )

    output_metadata = documents.body["metadata"]
    assert isinstance(output_metadata, dict)
    caller_details = metadata["details"]
    output_details = output_metadata["details"]
    assert isinstance(caller_details, dict)
    assert isinstance(output_details, dict)
    caller_labels = caller_details["labels"]
    output_labels = output_details["labels"]
    assert isinstance(caller_labels, list)
    assert isinstance(output_labels, list)

    caller_labels.append("caller-only")
    output_labels.append("output-only")

    assert output_labels == ["original", "output-only"]
    assert caller_labels == ["original", "caller-only"]


def test_body_metadata_rejects_non_json_values() -> None:
    with pytest.raises(ValueError, match="metadata must be JSON-compatible"):
        build_schema3_documents(
            no_hands(),
            no_pose(),
            sign_language="ASL",
            symbol="A",
            metadata={"unsupported": object()},
        )
