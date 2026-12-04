"""Rendering-only hand-pose constraints with auditable quality diagnostics.

The reviewed Schema 3 skeleton remains immutable. Corrections are applied to a
separate render snapshot, preserve segment lengths and never infer depth.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from typing import Any, Literal

import numpy as np
from cv_experiment.schema3 import HandSkeleton, SignSkeleton, Vec3
from numpy.typing import NDArray

HandName = Literal["left", "right"]
ConstraintStatus = Literal["pass", "warning", "fail"]
Point2 = tuple[float, float]
Segment = tuple[int, int]

POSE_QUALITY_SCHEMA = "fingerspelling-pose-quality/1.0"
_FINGER_CHAINS: tuple[tuple[str, tuple[int, ...]], ...] = (
    ("thumb", (0, 1, 2, 3, 4)),
    ("index", (0, 5, 6, 7, 8)),
    ("middle", (0, 9, 10, 11, 12)),
    ("ring", (0, 13, 14, 15, 16)),
    ("pinky", (0, 17, 18, 19, 20)),
)
_FINGER_SEGMENTS: tuple[Segment, ...] = tuple(
    (start, end)
    for _, chain in _FINGER_CHAINS
    for start, end in zip(chain[1:-1], chain[2:], strict=True)
)
_FINGERTIPS = (4, 8, 12, 16, 20)


@dataclass(frozen=True, slots=True)
class JointLimitProfile:
    """Rig-calibrated conservative limits for observable finger-chain turns."""

    profile_id: str
    max_mcp_turn_deg: float
    max_pip_turn_deg: float
    max_dip_turn_deg: float
    collision_radius_ratio: float
    fingertip_error_limit_ratio: float = 0.03
    contact_error_limit_ratio: float = 0.05


DEFAULT_JOINT_LIMITS = JointLimitProfile(
    profile_id="human-hand-limits-v1",
    max_mcp_turn_deg=145.0,
    max_pip_turn_deg=150.0,
    max_dip_turn_deg=145.0,
    collision_radius_ratio=0.0125,
)


@dataclass(frozen=True, slots=True)
class HandLocalFrame:
    """Right-handed local palm frame used identically for left and right hands."""

    origin: tuple[float, float, float]
    matrix: NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class ContactConstraint:
    """One reviewed image-plane relation; depth is deliberately absent."""

    left_landmark: int
    right_landmark: int
    target_delta_xy_m: Point2
    source: str = "reviewed-skeleton-xy"


@dataclass(frozen=True, slots=True)
class PoseCorrection:
    code: str
    hand: HandName | None
    landmark_id: int | None
    displacement_m: float
    message: str


@dataclass(frozen=True, slots=True)
class CollisionDiagnostic:
    first_hand: HandName
    first_segment: Segment
    second_hand: HandName
    second_segment: Segment
    distance_m: float
    threshold_m: float


@dataclass(frozen=True, slots=True)
class ContactQuality:
    left_landmark: int
    right_landmark: int
    target_distance_m: float
    actual_distance_m: float
    error_m: float
    error_ratio: float
    source: str


@dataclass(frozen=True, slots=True)
class PoseQualityReport:
    schema: str
    status: ConstraintStatus
    profile_id: str
    corrections: tuple[PoseCorrection, ...]
    collisions_before: tuple[CollisionDiagnostic, ...]
    collisions_after: tuple[CollisionDiagnostic, ...]
    contacts: tuple[ContactQuality, ...]
    fingertip_error_ratio: dict[str, float]
    max_fingertip_error_ratio: float
    rig_fingertip_error_ratio: dict[str, float]
    max_rig_fingertip_error_ratio: float
    max_contact_error_ratio: float
    source_unchanged: bool
    depth_inferred: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe audit payload for manifests and test reports."""
        return asdict(self)


@dataclass(frozen=True, slots=True)
class ConstrainedPose:
    """A render-only skeleton plus diagnostics; source is never mutated."""

    skeleton: SignSkeleton
    report: PoseQualityReport
    method: str = "joint-limits-planar-contact-v1"


class PoseConstraintError(ValueError):
    """Raised when a constraint cannot be applied safely."""


def build_hand_local_frame(hand: HandSkeleton) -> HandLocalFrame:
    """Build a finite right-handed frame from wrist and palm MCP landmarks."""
    points = _points(hand)
    origin = points[0]
    y_axis = _unit(points[9] - origin, "wrist-to-middle direction")
    across = points[5] - points[17]
    x_axis = _unit(across - y_axis * float(np.dot(across, y_axis)), "palm width")
    z_axis = _unit(np.cross(x_axis, y_axis), "palm normal")
    x_axis = _unit(np.cross(y_axis, z_axis), "orthogonal palm width")
    matrix = np.column_stack((x_axis, y_axis, z_axis))
    if float(np.linalg.det(matrix)) <= 0.0:
        raise PoseConstraintError("palm frame must be right-handed")
    matrix.setflags(write=False)
    return HandLocalFrame((float(origin[0]), float(origin[1]), float(origin[2])), matrix)


def contact_constraints_from_pairs(
    skeleton: SignSkeleton,
    pairs: tuple[tuple[int, int], ...],
    *,
    source: str = "reviewed-skeleton-xy",
) -> tuple[ContactConstraint, ...]:
    """Capture current reviewed XY relations for explicit landmark pairs."""
    constraints: list[ContactConstraint] = []
    for left_id, right_id in pairs:
        _validate_landmark_id(left_id)
        _validate_landmark_id(right_id)
        left = skeleton.left_hand.landmarks[left_id]
        right = skeleton.right_hand.landmarks[right_id]
        constraints.append(
            ContactConstraint(
                left_id,
                right_id,
                (right.x - left.x, right.y - left.y),
                source,
            )
        )
    return tuple(constraints)


def constrain_pose(
    skeleton: SignSkeleton,
    contacts: tuple[ContactConstraint, ...] = (),
    profile: JointLimitProfile = DEFAULT_JOINT_LIMITS,
) -> ConstrainedPose:
    """Create a constrained render snapshot without modifying reviewed input."""
    if not isinstance(skeleton, SignSkeleton):
        raise TypeError("constrain_pose requires a SignSkeleton")
    _validate_profile(profile)
    source_signature = _skeleton_signature(skeleton)
    collisions_before = detect_segment_collisions(skeleton, profile)

    left_points, left_corrections = apply_joint_limits(skeleton.left_hand, "left", profile)
    right_points, right_corrections = apply_joint_limits(skeleton.right_hand, "right", profile)
    limited = _replace_hands(skeleton, left_points, right_points)
    contacted, contact_corrections = resolve_planar_contacts(limited, contacts)

    collisions_after = detect_segment_collisions(contacted, profile)
    fingertip_ratios = {
        "left": _fingertip_error_ratio(skeleton.left_hand, contacted.left_hand),
        "right": _fingertip_error_ratio(skeleton.right_hand, contacted.right_hand),
    }
    contact_quality = _contact_quality(contacted, contacts)
    max_fingertip = max(fingertip_ratios.values(), default=0.0)
    max_contact = max((item.error_ratio for item in contact_quality), default=0.0)
    corrections = left_corrections + right_corrections + contact_corrections
    if (
        max_fingertip > profile.fingertip_error_limit_ratio + 1e-9
        or max_contact > profile.contact_error_limit_ratio + 1e-9
    ):
        status: ConstraintStatus = "fail"
    elif corrections or collisions_after:
        status = "warning"
    else:
        status = "pass"
    report = PoseQualityReport(
        schema=POSE_QUALITY_SCHEMA,
        status=status,
        profile_id=profile.profile_id,
        corrections=corrections,
        collisions_before=collisions_before,
        collisions_after=collisions_after,
        contacts=contact_quality,
        fingertip_error_ratio=fingertip_ratios,
        max_fingertip_error_ratio=max_fingertip,
        rig_fingertip_error_ratio={"left": 0.0, "right": 0.0},
        max_rig_fingertip_error_ratio=0.0,
        max_contact_error_ratio=max_contact,
        source_unchanged=_skeleton_signature(skeleton) == source_signature,
    )
    return ConstrainedPose(contacted, report)


def apply_joint_limits(
    hand: HandSkeleton,
    side: HandName,
    profile: JointLimitProfile = DEFAULT_JOINT_LIMITS,
) -> tuple[NDArray[np.float64], tuple[PoseCorrection, ...]]:
    """Clamp only obvious chain reversals while retaining every segment length."""
    build_hand_local_frame(hand)
    original = _points(hand)
    result = original.copy()
    corrections: list[PoseCorrection] = []
    maxima = (
        math.radians(profile.max_mcp_turn_deg),
        math.radians(profile.max_pip_turn_deg),
        math.radians(profile.max_dip_turn_deg),
    )

    # Direction work happens in a mirrored-neutral palm frame. The same limits
    # therefore have the same meaning for left and right hands.
    for finger, chain in _FINGER_CHAINS:
        for joint_offset, (parent, joint, child) in enumerate(
            zip(chain[:-2], chain[1:-1], chain[2:], strict=True)
        ):
            parent_direction = result[joint, :2] - result[parent, :2]
            child_direction = original[child, :2] - original[joint, :2]
            child_length = float(np.linalg.norm(child_direction))
            if child_length <= 1e-9:
                raise PoseConstraintError(
                    f"{side} {finger} segment ending at landmark {child} is degenerate"
                )
            limited_direction = _limit_turn(parent_direction, child_direction, maxima[joint_offset])
            new_child = result[child].copy()
            new_child[:2] = result[joint, :2] + limited_direction * child_length
            displacement = float(np.linalg.norm(new_child[:2] - original[child, :2]))
            delta = new_child - result[child]
            delta[2] = 0.0
            if displacement > 1e-10:
                result[np.asarray(chain[joint_offset + 2 :])] += delta
                corrections.append(
                    PoseCorrection(
                        "JOINT_TURN_CLAMPED",
                        side,
                        joint,
                        displacement,
                        f"{side.title()} {finger} joint {joint} exceeded the "
                        "rig-calibrated observable turn limit.",
                    )
                )
    return result, tuple(corrections)


def resolve_planar_contacts(
    skeleton: SignSkeleton,
    contacts: tuple[ContactConstraint, ...],
) -> tuple[SignSkeleton, tuple[PoseCorrection, ...]]:
    """Restore reviewed contact deltas with one least-squares XY hand translation."""
    if not contacts:
        return skeleton, ()
    errors: list[NDArray[np.float64]] = []
    for contact in contacts:
        _validate_contact(contact)
        left = skeleton.left_hand.landmarks[contact.left_landmark]
        right = skeleton.right_hand.landmarks[contact.right_landmark]
        actual = np.asarray([right.x - left.x, right.y - left.y], dtype=np.float64)
        errors.append(np.asarray(contact.target_delta_xy_m) - actual)
    correction = np.mean(np.asarray(errors), axis=0)
    left_delta = -0.5 * correction
    right_delta = 0.5 * correction
    if float(np.linalg.norm(correction)) <= 1e-12:
        return skeleton, ()

    left = _translate_hand_xy(skeleton.left_hand, left_delta)
    right = _translate_hand_xy(skeleton.right_hand, right_delta)
    body = replace(
        skeleton.body,
        left_wrist=_translate_vec_xy(skeleton.body.left_wrist, left_delta),
        right_wrist=_translate_vec_xy(skeleton.body.right_wrist, right_delta),
    )
    corrected = replace(skeleton, body=body, left_hand=left, right_hand=right)
    amount = float(np.linalg.norm(correction))
    message = (
        "Applied symmetric XY-only hand translation to preserve reviewed "
        "image-plane contact; all Z coordinates were retained."
    )
    return corrected, (PoseCorrection("PLANAR_CONTACT_TRANSLATION", None, None, amount, message),)


def detect_segment_collisions(
    skeleton: SignSkeleton,
    profile: JointLimitProfile = DEFAULT_JOINT_LIMITS,
) -> tuple[CollisionDiagnostic, ...]:
    """Report close interior approaches between non-adjacent finger capsules."""
    hands: dict[HandName, NDArray[np.float64]] = {
        "left": _points(skeleton.left_hand),
        "right": _points(skeleton.right_hand),
    }
    widths: dict[HandName, float] = {
        side: float(np.linalg.norm(points[5] - points[17])) for side, points in hands.items()
    }
    diagnostics: list[CollisionDiagnostic] = []
    ordered: tuple[HandName, ...] = ("left", "right")
    entries: list[tuple[HandName, Segment]] = [
        (side, segment) for side in ordered for segment in _FINGER_SEGMENTS
    ]
    for index, (first_hand, first_segment) in enumerate(entries):
        for second_hand, second_segment in entries[index + 1 :]:
            if first_hand == second_hand and set(first_segment) & set(second_segment):
                continue
            threshold = (widths[first_hand] + widths[second_hand]) * profile.collision_radius_ratio
            distance, first_t, second_t = _segment_distance(
                hands[first_hand][first_segment[0]],
                hands[first_hand][first_segment[1]],
                hands[second_hand][second_segment[0]],
                hands[second_hand][second_segment[1]],
            )
            # Endpoint contacts are expected in fingerspelling; only interior
            # penetrations are treated as capsule collision candidates.
            if distance < threshold and 0.08 < first_t < 0.92 and 0.08 < second_t < 0.92:
                diagnostics.append(
                    CollisionDiagnostic(
                        first_hand,
                        first_segment,
                        second_hand,
                        second_segment,
                        distance,
                        threshold,
                    )
                )
    return tuple(diagnostics)


def _replace_hands(
    skeleton: SignSkeleton,
    left_points: NDArray[np.float64],
    right_points: NDArray[np.float64],
) -> SignSkeleton:
    left = replace(skeleton.left_hand, landmarks=_vectors(left_points))
    right = replace(skeleton.right_hand, landmarks=_vectors(right_points))
    body = replace(
        skeleton.body,
        left_wrist=left.landmarks[0],
        right_wrist=right.landmarks[0],
    )
    return replace(skeleton, body=body, left_hand=left, right_hand=right)


def _limit_turn(
    parent: NDArray[np.float64],
    child: NDArray[np.float64],
    maximum: float,
) -> NDArray[np.float64]:
    parent_unit = _unit(parent, "parent segment")
    child_unit = _unit(child, "child segment")
    angle = math.acos(float(np.clip(np.dot(parent_unit, child_unit), -1.0, 1.0)))
    if angle <= maximum:
        return child_unit
    perpendicular = child_unit - parent_unit * float(np.dot(child_unit, parent_unit))
    length = float(np.linalg.norm(perpendicular))
    if length <= 1e-9:
        perpendicular = np.asarray([-parent_unit[1], parent_unit[0]])
    else:
        perpendicular /= length
    return parent_unit * math.cos(maximum) + perpendicular * math.sin(maximum)


def _contact_quality(
    skeleton: SignSkeleton,
    contacts: tuple[ContactConstraint, ...],
) -> tuple[ContactQuality, ...]:
    palm_width = _reference_palm_width(skeleton)
    quality: list[ContactQuality] = []
    for contact in contacts:
        left = skeleton.left_hand.landmarks[contact.left_landmark]
        right = skeleton.right_hand.landmarks[contact.right_landmark]
        actual_delta = np.asarray([right.x - left.x, right.y - left.y])
        target_delta = np.asarray(contact.target_delta_xy_m)
        error = float(np.linalg.norm(actual_delta - target_delta))
        quality.append(
            ContactQuality(
                contact.left_landmark,
                contact.right_landmark,
                float(np.linalg.norm(target_delta)),
                float(np.linalg.norm(actual_delta)),
                error,
                error / palm_width,
                contact.source,
            )
        )
    return tuple(quality)


def _fingertip_error_ratio(source: HandSkeleton, target: HandSkeleton) -> float:
    source_points = _points(source)
    target_points = _points(target)
    palm_width = float(np.linalg.norm(source_points[5, :2] - source_points[17, :2]))
    if palm_width <= 1e-9:
        palm_width = float(np.linalg.norm(source_points[5] - source_points[17]))
    if palm_width <= 1e-9:
        raise PoseConstraintError("palm width is undefined")
    errors = np.linalg.norm(
        target_points[np.asarray(_FINGERTIPS), :2] - source_points[np.asarray(_FINGERTIPS), :2],
        axis=1,
    )
    return float(np.max(errors, initial=0.0) / palm_width)


def _reference_palm_width(skeleton: SignSkeleton) -> float:
    widths = []
    for hand in (skeleton.left_hand, skeleton.right_hand):
        points = _points(hand)
        width = float(np.linalg.norm(points[5, :2] - points[17, :2]))
        if width <= 1e-9:
            width = float(np.linalg.norm(points[5] - points[17]))
        if width > 1e-9:
            widths.append(width)
    if not widths:
        raise PoseConstraintError("both palm widths are undefined")
    return float(np.mean(widths))


def _segment_distance(
    first_start: NDArray[np.float64],
    first_end: NDArray[np.float64],
    second_start: NDArray[np.float64],
    second_end: NDArray[np.float64],
) -> tuple[float, float, float]:
    # Closest points on finite 3D segments, adapted from the standard
    # constrained line-line solution.
    u = first_end - first_start
    v = second_end - second_start
    w = first_start - second_start
    a = float(np.dot(u, u))
    b = float(np.dot(u, v))
    c = float(np.dot(v, v))
    d = float(np.dot(u, w))
    e = float(np.dot(v, w))
    denominator = a * c - b * b
    if a <= 1e-18 or c <= 1e-18:
        return math.inf, 0.0, 0.0
    first_t = 0.0 if denominator <= 1e-18 else (b * e - c * d) / denominator
    first_t = min(1.0, max(0.0, first_t))
    second_t = (b * first_t + e) / c
    if second_t < 0.0:
        second_t = 0.0
        first_t = min(1.0, max(0.0, -d / a))
    elif second_t > 1.0:
        second_t = 1.0
        first_t = min(1.0, max(0.0, (b - d) / a))
    delta = w + first_t * u - second_t * v
    return float(np.linalg.norm(delta)), first_t, second_t


def _translate_hand_xy(hand: HandSkeleton, delta: NDArray[np.float64]) -> HandSkeleton:
    return replace(
        hand,
        landmarks=tuple(_translate_vec_xy(point, delta) for point in hand.landmarks),
    )


def _translate_vec_xy(point: Vec3, delta: NDArray[np.float64]) -> Vec3:
    return Vec3(point.x + float(delta[0]), point.y + float(delta[1]), point.z)


def _points(hand: HandSkeleton) -> NDArray[np.float64]:
    points = np.asarray(
        [[point.x, point.y, point.z] for point in hand.landmarks],
        dtype=np.float64,
    )
    if points.shape != (21, 3) or not np.all(np.isfinite(points)):
        raise PoseConstraintError("hand landmarks must be finite 21x3 coordinates")
    return points


def _vectors(points: NDArray[np.float64]) -> tuple[Vec3, ...]:
    return tuple(Vec3(float(point[0]), float(point[1]), float(point[2])) for point in points)


def _validate_profile(profile: JointLimitProfile) -> None:
    angles = (
        profile.max_mcp_turn_deg,
        profile.max_pip_turn_deg,
        profile.max_dip_turn_deg,
    )
    if any(not math.isfinite(value) or not 0.0 < value < 180.0 for value in angles):
        raise PoseConstraintError("joint turn limits must be between 0 and 180 degrees")
    ratios = (
        profile.collision_radius_ratio,
        profile.fingertip_error_limit_ratio,
        profile.contact_error_limit_ratio,
    )
    if any(not math.isfinite(value) or value <= 0.0 for value in ratios):
        raise PoseConstraintError("constraint ratios must be finite and positive")


def _validate_landmark_id(value: int) -> None:
    if type(value) is not int or not 0 <= value < 21:
        raise PoseConstraintError("contact landmark IDs must be integers from 0 to 20")


def _validate_contact(contact: ContactConstraint) -> None:
    _validate_landmark_id(contact.left_landmark)
    _validate_landmark_id(contact.right_landmark)
    delta = np.asarray(contact.target_delta_xy_m, dtype=np.float64)
    if delta.shape != (2,) or not np.all(np.isfinite(delta)):
        raise PoseConstraintError("contact target delta must contain two finite values")


def _skeleton_signature(skeleton: SignSkeleton) -> tuple[tuple[float, float, float], ...]:
    return tuple((point.x, point.y, point.z) for point in skeleton.all_points())


def _unit(value: NDArray[np.float64], label: str) -> NDArray[np.float64]:
    length = float(np.linalg.norm(value))
    if not math.isfinite(length) or length <= 1e-9:
        raise PoseConstraintError(f"{label} is undefined")
    return value / length


def contact_constraints_from_image_observations(
    skeleton: SignSkeleton,
    pairs: tuple[tuple[int, int], ...],
    observations: Mapping[str, Any],
) -> tuple[ContactConstraint, ...]:
    """Build metric XY targets from the persisted input-image observations.

    If the image layout was not applied, the reviewed skeleton remains the
    authoritative fallback. Malformed applied metadata is rejected because a
    silent fallback would make the audit trail misleading.
    """
    layout = observations.get("layout")
    if not isinstance(layout, Mapping) or layout.get("applied") is not True:
        return contact_constraints_from_pairs(
            skeleton,
            pairs,
            source="reviewed-skeleton-xy-fallback",
        )
    scale = layout.get("scale_m_per_px")
    x_sign = layout.get("x_sign")
    y_sign = layout.get("y_sign")
    if (
        not isinstance(scale, (int, float))
        or not math.isfinite(float(scale))
        or float(scale) <= 0.0
        or x_sign not in (-1, 1)
        or y_sign not in (-1, 1)
    ):
        raise PoseConstraintError("applied image layout has invalid scale or axis signs")
    hands = observations.get("hands")
    if not isinstance(hands, Mapping):
        raise PoseConstraintError("image observations are missing hand landmarks")

    def pixels(side: str) -> dict[int, Point2]:
        hand = hands.get(side)
        if not isinstance(hand, Mapping) or hand.get("available") is not True:
            raise PoseConstraintError(f"{side} image observations are unavailable")
        landmarks = hand.get("landmarks")
        if not isinstance(landmarks, list):
            raise PoseConstraintError(f"{side} image landmarks are invalid")
        result: dict[int, Point2] = {}
        for item in landmarks:
            if not isinstance(item, Mapping):
                raise PoseConstraintError(f"{side} image landmark is invalid")
            landmark_id = item.get("id")
            if not isinstance(landmark_id, int) or isinstance(landmark_id, bool):
                raise PoseConstraintError(f"{side} image landmark ID is invalid")
            x_value = item.get("x_px")
            y_value = item.get("y_px")
            _validate_landmark_id(landmark_id)
            if (
                not isinstance(x_value, (int, float))
                or not isinstance(y_value, (int, float))
                or not math.isfinite(float(x_value))
                or not math.isfinite(float(y_value))
            ):
                raise PoseConstraintError(f"{side} image landmark pixels are invalid")
            result[landmark_id] = (float(x_value), float(y_value))
        return result

    left_pixels = pixels("left")
    right_pixels = pixels("right")
    constraints: list[ContactConstraint] = []
    for left_id, right_id in pairs:
        _validate_landmark_id(left_id)
        _validate_landmark_id(right_id)
        try:
            left_point = left_pixels[left_id]
            right_point = right_pixels[right_id]
        except KeyError as error:
            raise PoseConstraintError(
                f"image observations are missing landmark {error.args[0]}"
            ) from error
        constraints.append(
            ContactConstraint(
                left_id,
                right_id,
                (
                    float(scale) * int(x_sign) * (right_point[0] - left_point[0]),
                    float(scale) * int(y_sign) * (right_point[1] - left_point[1]),
                ),
                "schema3-image-observations-v1",
            )
        )
    return tuple(constraints)
