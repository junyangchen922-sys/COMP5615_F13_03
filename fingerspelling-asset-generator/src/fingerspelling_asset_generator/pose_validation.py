"""Non-mutating pose checks that gate rig retargeting and formal SVG export."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from cv_experiment.schema3 import (
    GEOMETRY_EPSILON_M,
    SIGNER_WORLD_V1,
    DataStatus,
    Handedness,
    HandSkeleton,
    SignSkeleton,
    Vec3,
)
from cv_experiment.schema3.connections import HAND_CONNECTIONS

ValidationStatus = Literal["pass", "warning", "fail"]
IssueSeverity = Literal["warning", "fail"]
HandName = Literal["left", "right"]


@dataclass(frozen=True, slots=True)
class PoseIssue:
    code: str
    severity: IssueSeverity
    message: str
    hand: Literal["left", "right"] | None = None
    landmark_id: int | None = None


@dataclass(frozen=True, slots=True)
class PoseValidationReport:
    status: ValidationStatus
    validator_version: str
    issues: tuple[PoseIssue, ...]
    metrics: dict[str, float]

    @property
    def can_export(self) -> bool:
        return self.status != "fail"

    @property
    def warnings(self) -> tuple[PoseIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "warning")


VALIDATOR_VERSION = "pose-validator-v1"
WRIST_ALIGNMENT_FAIL_M = 0.03
PALM_AREA_EPSILON_M2 = 1e-8
FINGER_SEGMENT_RATIO_WARNING = 4.0


def validate_pose(skeleton: SignSkeleton) -> PoseValidationReport:
    """Validate a reviewed skeleton without altering or repairing it."""
    if not isinstance(skeleton, SignSkeleton):
        raise TypeError("validate_pose requires a SignSkeleton")
    issues: list[PoseIssue] = []
    metrics: dict[str, float] = {}

    if skeleton.coordinate_system != SIGNER_WORLD_V1:
        issues.append(
            PoseIssue(
                "COORDINATE_SYSTEM_UNSUPPORTED",
                "fail",
                "Pose must use the signer_world_v1 meter coordinate system.",
            )
        )
    if not all(_finite(point) for point in skeleton.all_points()):
        issues.append(
            PoseIssue(
                "NON_FINITE_COORDINATE",
                "fail",
                "All body and hand coordinates must be finite.",
            )
        )
        return _report(issues, metrics)

    if skeleton.body.data_status is DataStatus.DEFAULT:
        issues.append(
            PoseIssue(
                "BODY_DEFAULT",
                "warning",
                "Body detection used fallback geometry; verify both-hand placement.",
            )
        )

    pairs: tuple[tuple[HandName, HandSkeleton, Vec3, Handedness], ...] = (
        ("left", skeleton.left_hand, skeleton.body.left_wrist, Handedness.LEFT),
        ("right", skeleton.right_hand, skeleton.body.right_wrist, Handedness.RIGHT),
    )
    for hand_name, hand, body_wrist, expected_handedness in pairs:
        if hand.handedness is not expected_handedness:
            issues.append(
                PoseIssue(
                    "HANDEDNESS_MISMATCH",
                    "fail",
                    f"{hand_name.title()} hand has the wrong handedness label.",
                    hand_name,
                )
            )
        if hand.data_status is DataStatus.DEFAULT:
            issues.append(
                PoseIssue(
                    "HAND_DEFAULT",
                    "warning",
                    f"{hand_name.title()} hand uses fallback landmarks.",
                    hand_name,
                )
            )
        wrist_error = _distance(hand.landmarks[0], body_wrist)
        metrics[f"{hand_name}_wrist_error_m"] = wrist_error
        if wrist_error > WRIST_ALIGNMENT_FAIL_M:
            issues.append(
                PoseIssue(
                    "WRIST_MISALIGNED",
                    "fail",
                    f"{hand_name.title()} hand wrist is {wrist_error:.4f} m "
                    "from the body wrist.",
                    hand_name,
                    0,
                )
            )
        _validate_hand(hand_name, hand, issues, metrics)

    minimum_distance = min(
        _distance(left, right)
        for left in skeleton.left_hand.landmarks
        for right in skeleton.right_hand.landmarks
    )
    wrist_distance = _distance(
        skeleton.left_hand.landmarks[0], skeleton.right_hand.landmarks[0]
    )
    metrics["minimum_interhand_distance_m"] = minimum_distance
    metrics["wrist_distance_m"] = wrist_distance
    return _report(issues, metrics)


def _validate_hand(
    hand_name: HandName,
    hand: HandSkeleton,
    issues: list[PoseIssue],
    metrics: dict[str, float],
) -> None:
    lengths: dict[tuple[int, int], float] = {}
    for start, end in HAND_CONNECTIONS:
        length = _distance(hand.landmarks[start], hand.landmarks[end])
        lengths[start, end] = length
        if length <= GEOMETRY_EPSILON_M:
            issues.append(
                PoseIssue(
                    "ZERO_LENGTH_SEGMENT",
                    "fail",
                    f"{hand_name.title()} hand segment {start}-{end} is degenerate.",
                    hand_name,
                    end,
                )
            )

    palm_normal_length = _norm(
        _cross(
            _subtract(hand.landmarks[5], hand.landmarks[0]),
            _subtract(hand.landmarks[17], hand.landmarks[0]),
        )
    )
    metrics[f"{hand_name}_palm_area_measure_m2"] = palm_normal_length
    if palm_normal_length <= PALM_AREA_EPSILON_M2:
        issues.append(
            PoseIssue(
                "PALM_FRAME_UNDEFINED",
                "fail",
                f"{hand_name.title()} palm points cannot define a stable palm plane.",
                hand_name,
            )
        )

    chains = (
        ("thumb", (1, 2, 3, 4)),
        ("index", (5, 6, 7, 8)),
        ("middle", (9, 10, 11, 12)),
        ("ring", (13, 14, 15, 16)),
        ("pinky", (17, 18, 19, 20)),
    )
    for finger_name, chain in chains:
        segment_lengths = [
            _distance(hand.landmarks[start], hand.landmarks[end])
            for start, end in zip(chain[:-1], chain[1:], strict=True)
        ]
        positive = [value for value in segment_lengths if value > GEOMETRY_EPSILON_M]
        if not positive:
            continue
        ratio = max(positive) / min(positive)
        metrics[f"{hand_name}_{finger_name}_segment_ratio"] = ratio
        if ratio > FINGER_SEGMENT_RATIO_WARNING:
            issues.append(
                PoseIssue(
                    "IMPLAUSIBLE_FINGER_PROPORTION",
                    "warning",
                    f"{hand_name.title()} {finger_name} segment ratio is {ratio:.2f}.",
                    hand_name,
                )
            )


def _report(
    issues: list[PoseIssue], metrics: dict[str, float]
) -> PoseValidationReport:
    if any(issue.severity == "fail" for issue in issues):
        status: ValidationStatus = "fail"
    elif issues:
        status = "warning"
    else:
        status = "pass"
    return PoseValidationReport(status, VALIDATOR_VERSION, tuple(issues), metrics)


def _finite(point: Vec3) -> bool:
    return all(math.isfinite(value) for value in (point.x, point.y, point.z))


def _distance(left: Vec3, right: Vec3) -> float:
    return math.dist((left.x, left.y, left.z), (right.x, right.y, right.z))


def _subtract(left: Vec3, right: Vec3) -> tuple[float, float, float]:
    return left.x - right.x, left.y - right.y, left.z - right.z


def _cross(
    left: tuple[float, float, float], right: tuple[float, float, float]
) -> tuple[float, float, float]:
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )


def _norm(value: tuple[float, float, float]) -> float:
    return math.sqrt(sum(component * component for component in value))
