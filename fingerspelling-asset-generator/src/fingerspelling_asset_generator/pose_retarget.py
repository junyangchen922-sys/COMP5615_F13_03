"""Retarget reviewed Schema 3 hand landmarks onto a validated hand rig."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Literal

import numpy as np
from cv_experiment.schema3 import SignSkeleton, Vec3
from numpy.typing import NDArray

from .hand_asset import RiggedHandAsset
from .pose_constraints import (
    DEFAULT_JOINT_LIMITS,
    ContactConstraint,
    JointLimitProfile,
    PoseQualityReport,
    constrain_pose,
)
from .pose_validation import validate_pose

HandName = Literal["left", "right"]


class PoseRetargetError(ValueError):
    """Raised when a reviewed skeleton cannot safely drive the hand rig."""


@dataclass(frozen=True, slots=True)
class RetargetedPose:
    bone_transforms: NDArray[np.float64]
    hand_scales: dict[str, float]
    max_endpoint_error_m: dict[str, float]
    method: str = "landmark-direction-retarget-v1"
    quality_report: PoseQualityReport | None = None
    render_skeleton: SignSkeleton | None = None


_PALM_LANDMARKS = {
    "palm_thumb": 1,
    "palm_index": 5,
    "palm_middle": 9,
    "palm_ring": 13,
    "palm_pinky": 17,
}
_FINGER_STARTS = {
    "f_index": 5,
    "f_middle": 9,
    "f_ring": 13,
    "f_pinky": 17,
}


def _retarget_pose(
    asset: RiggedHandAsset, skeleton: SignSkeleton, *, match_segment_lengths: bool
) -> RetargetedPose:
    """Build global skinning transforms for both hands without changing bone lengths."""
    report = validate_pose(skeleton)
    if not report.can_export:
        codes = ", ".join(sorted({issue.code for issue in report.issues}))
        raise PoseRetargetError(f"Pose validation failed before retargeting: {codes}")

    transforms = np.repeat(np.eye(4, dtype=np.float64)[None, :, :], len(asset.rig.bones), axis=0)
    scales: dict[str, float] = {}
    errors: dict[str, float] = {}
    for side in ("left", "right"):
        hand = skeleton.left_hand if side == "left" else skeleton.right_hand
        wrist = _point(hand.landmarks[0])
        target_frame = _palm_frame(
            wrist,
            _point(hand.landmarks[5]),
            _point(hand.landmarks[9]),
            _point(hand.landmarks[17]),
        )
        rest_frame, rest_wrist, rest_middle = _rest_palm_frame(asset, side)
        base_rotation = target_frame @ rest_frame.T
        rest_span = np.linalg.norm(rest_middle - rest_wrist)
        target_span = np.linalg.norm(_point(hand.landmarks[9]) - wrist)
        if rest_span <= 1e-9 or target_span <= 1e-9:
            raise PoseRetargetError(f"{side.title()} palm scale is undefined")
        hand_scale = float(target_span / rest_span)
        scales[side] = hand_scale
        maximum_error = 0.0

        for index, bone in enumerate(asset.rig.bones):
            if not bone.name.endswith(".L" if side == "left" else ".R"):
                continue
            target_head, target_tail = _target_segment(bone.name, side, skeleton)
            source_head = np.asarray(bone.rest_head, dtype=np.float64)
            source_tail = np.asarray(bone.rest_tail, dtype=np.float64)
            if bone.name.startswith("hand."):
                rotation = base_rotation
                scale = hand_scale
                target_head = wrist
            else:
                rotation = _direction_rotation(
                    source_tail - source_head,
                    target_tail - target_head,
                    base_rotation,
                )
                if bone.name.startswith("forearm.") or match_segment_lengths:
                    source_length = np.linalg.norm(source_tail - source_head)
                    target_length = np.linalg.norm(target_tail - target_head)
                    scale = float(target_length / source_length)
                else:
                    scale = hand_scale
            transform = _around_head(source_head, target_head, rotation, scale)
            transforms[index] = transform
            posed_tail = _apply(transform, source_tail)
            maximum_error = max(maximum_error, float(np.linalg.norm(posed_tail - target_tail)))
        errors[side] = maximum_error

    if not np.all(np.isfinite(transforms)):
        raise PoseRetargetError("Retargeting produced non-finite bone transforms")
    transforms.setflags(write=False)
    return RetargetedPose(transforms, scales, errors)


def retarget_pose(asset: RiggedHandAsset, skeleton: SignSkeleton) -> RetargetedPose:
    """Retain the original unconstrained retargeter for fallback and comparison."""
    return _retarget_pose(asset, skeleton, match_segment_lengths=False)


def _rest_palm_frame(
    asset: RiggedHandAsset, side: HandName
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    suffix = "L" if side == "left" else "R"
    bones = {bone.name: bone for bone in asset.rig.bones}
    try:
        wrist = np.asarray(bones[f"hand.{suffix}"].rest_head, dtype=np.float64)
        index = np.asarray(bones[f"palm_index.{suffix}"].rest_tail, dtype=np.float64)
        middle = np.asarray(bones[f"palm_middle.{suffix}"].rest_tail, dtype=np.float64)
        pinky = np.asarray(bones[f"palm_pinky.{suffix}"].rest_tail, dtype=np.float64)
    except KeyError as error:
        raise PoseRetargetError(f"Rig is missing palm bone: {error.args[0]}") from error
    return _palm_frame(wrist, index, middle, pinky), wrist, middle


def _palm_frame(
    wrist: NDArray[np.float64],
    index: NDArray[np.float64],
    middle: NDArray[np.float64],
    pinky: NDArray[np.float64],
) -> NDArray[np.float64]:
    y_axis = _unit(middle - wrist, "wrist-to-middle direction")
    across = index - pinky
    x_axis = _unit(across - y_axis * float(np.dot(across, y_axis)), "palm width")
    z_axis = _unit(np.cross(x_axis, y_axis), "palm normal")
    x_axis = _unit(np.cross(y_axis, z_axis), "orthogonal palm width")
    return np.column_stack((x_axis, y_axis, z_axis))


def _target_segment(
    bone_name: str, side: HandName, skeleton: SignSkeleton
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    hand = skeleton.left_hand if side == "left" else skeleton.right_hand
    body = skeleton.body
    points = tuple(_point(value) for value in hand.landmarks)
    base = bone_name.rsplit(".", 1)[0]
    if base == "forearm":
        elbow = body.left_elbow if side == "left" else body.right_elbow
        wrist = body.left_wrist if side == "left" else body.right_wrist
        return _point(elbow), _point(wrist)
    if base == "hand":
        return points[0], points[9]
    if base in _PALM_LANDMARKS:
        return points[0], points[_PALM_LANDMARKS[base]]
    if base.startswith("thumb."):
        segment = int(base.rsplit(".", 1)[1])
        start = segment
        return points[start], points[start + 1]
    for prefix, first in _FINGER_STARTS.items():
        if base.startswith(prefix + "."):
            segment = int(base.rsplit(".", 1)[1])
            start = first + segment - 1
            return points[start], points[start + 1]
    raise PoseRetargetError(f"No landmark mapping for rig bone: {bone_name}")


def _direction_rotation(
    source: NDArray[np.float64],
    target: NDArray[np.float64],
    base_rotation: NDArray[np.float64],
) -> NDArray[np.float64]:
    rotated = base_rotation @ _unit(source, "rest bone direction")
    target_unit = _unit(target, "target bone direction")
    correction = _shortest_arc(rotated, target_unit)
    return correction @ base_rotation


def _shortest_arc(source: NDArray[np.float64], target: NDArray[np.float64]) -> NDArray[np.float64]:
    dot = float(np.clip(np.dot(source, target), -1.0, 1.0))
    if dot >= 1.0 - 1e-10:
        return np.eye(3, dtype=np.float64)
    if dot <= -1.0 + 1e-10:
        helper = np.asarray([1.0, 0.0, 0.0], dtype=np.float64)
        if abs(float(source[0])) > 0.8:
            helper = np.asarray([0.0, 1.0, 0.0], dtype=np.float64)
        axis = _unit(np.cross(source, helper), "opposite-direction rotation axis")
        return 2.0 * np.outer(axis, axis) - np.eye(3, dtype=np.float64)
    cross = np.cross(source, target)
    skew = np.asarray(
        [
            [0.0, -cross[2], cross[1]],
            [cross[2], 0.0, -cross[0]],
            [-cross[1], cross[0], 0.0],
        ],
        dtype=np.float64,
    )
    return np.eye(3, dtype=np.float64) + skew + (skew @ skew) / (1.0 + dot)


def _around_head(
    source_head: NDArray[np.float64],
    target_head: NDArray[np.float64],
    rotation: NDArray[np.float64],
    scale: float,
) -> NDArray[np.float64]:
    if not math.isfinite(scale) or scale <= 0.0:
        raise PoseRetargetError("Bone scale must be finite and positive")
    linear = rotation * scale
    result = np.eye(4, dtype=np.float64)
    result[:3, :3] = linear
    result[:3, 3] = target_head - linear @ source_head
    return result


def _apply(transform: NDArray[np.float64], point: NDArray[np.float64]) -> NDArray[np.float64]:
    return transform[:3, :3] @ point + transform[:3, 3]


def _point(value: Vec3) -> NDArray[np.float64]:
    return np.asarray([value.x, value.y, value.z], dtype=np.float64)


def _unit(value: NDArray[np.float64], label: str) -> NDArray[np.float64]:
    length = float(np.linalg.norm(value))
    if not math.isfinite(length) or length <= 1e-9:
        raise PoseRetargetError(f"{label} is undefined")
    return value / length


def retarget_pose_constrained(
    asset: RiggedHandAsset,
    skeleton: SignSkeleton,
    contacts: tuple[ContactConstraint, ...] = (),
    profile: JointLimitProfile = DEFAULT_JOINT_LIMITS,
) -> RetargetedPose:
    """Retarget an auditable render-only pose while retaining the V1 fallback."""
    constrained = constrain_pose(skeleton, contacts, profile)
    base = _retarget_pose(asset, constrained.skeleton, match_segment_lengths=True)
    rig_errors = _rig_fingertip_error_ratios(
        asset,
        constrained.skeleton,
        base.bone_transforms,
    )
    maximum = max(rig_errors.values(), default=0.0)
    status = constrained.report.status
    if maximum > profile.fingertip_error_limit_ratio + 1e-9:
        status = "fail"
    quality = replace(
        constrained.report,
        status=status,
        rig_fingertip_error_ratio=rig_errors,
        max_rig_fingertip_error_ratio=maximum,
    )
    return RetargetedPose(
        bone_transforms=base.bone_transforms,
        hand_scales=base.hand_scales,
        max_endpoint_error_m=base.max_endpoint_error_m,
        method="constrained-retarget-v1",
        quality_report=quality,
        render_skeleton=constrained.skeleton,
    )


def _rig_fingertip_error_ratios(
    asset: RiggedHandAsset,
    skeleton: SignSkeleton,
    transforms: NDArray[np.float64],
) -> dict[str, float]:
    tips = {
        "thumb.03": 4,
        "f_index.03": 8,
        "f_middle.03": 12,
        "f_ring.03": 16,
        "f_pinky.03": 20,
    }
    bones = {bone.name: (index, bone) for index, bone in enumerate(asset.rig.bones)}
    result: dict[str, float] = {}
    for side in ("left", "right"):
        suffix = "L" if side == "left" else "R"
        hand = skeleton.left_hand if side == "left" else skeleton.right_hand
        palm_width = np.linalg.norm(_point(hand.landmarks[5])[:2] - _point(hand.landmarks[17])[:2])
        if palm_width <= 1e-9:
            palm_width = np.linalg.norm(_point(hand.landmarks[5]) - _point(hand.landmarks[17]))
        if palm_width <= 1e-9:
            raise PoseRetargetError(f"{side.title()} palm width is undefined")
        errors: list[float] = []
        for base_name, landmark_id in tips.items():
            name = f"{base_name}.{suffix}"
            try:
                index, bone = bones[name]
            except KeyError as error:
                raise PoseRetargetError(f"Rig is missing fingertip bone: {name}") from error
            posed_tip = _apply(
                transforms[index],
                np.asarray(bone.rest_tail, dtype=np.float64),
            )
            target_tip = _point(hand.landmarks[landmark_id])
            errors.append(float(np.linalg.norm(posed_tip[:2] - target_tip[:2])))
        result[side] = max(errors, default=0.0) / float(palm_width)
    return result
