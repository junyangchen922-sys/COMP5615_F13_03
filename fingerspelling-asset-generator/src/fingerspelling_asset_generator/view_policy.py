"""Camera policies for free preview and reproducible formal SVG export."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from .svg_asset import CameraSnapshot, Point3

ViewPolicyName = Literal["free-preview", "approved-presets", "free-export"]
Quaternion = tuple[float, float, float, float]


class ViewPolicyError(ValueError):
    """Raised when a camera cannot be used by the requested export policy."""


@dataclass(frozen=True, slots=True)
class ApprovedView:
    profile_id: str
    direction: Point3
    view_up: Point3 = (0.0, 1.0, 0.0)


@dataclass(frozen=True, slots=True)
class ViewResolution:
    policy: ViewPolicyName
    requested: CameraSnapshot
    exported: CameraSnapshot
    view_profile: str | None
    angular_difference_deg: float
    snapped: bool
    formal_export_allowed: bool


APPROVED_VIEWS = (
    ApprovedView("front", (0.0, 0.0, 1.0)),
    ApprovedView(
        "three-quarter-left",
        (-0.573576436351046, 0.0, 0.819152044288992),
    ),
    ApprovedView(
        "three-quarter-right",
        (0.573576436351046, 0.0, 0.819152044288992),
    ),
)
MAX_PRESET_DIFFERENCE_DEG = 50.0


def resolve_view(
    camera: CameraSnapshot,
    policy: ViewPolicyName,
    *,
    allow_free_export: bool = False,
    approved_views: tuple[ApprovedView, ...] = APPROVED_VIEWS,
    max_preset_difference_deg: float = MAX_PRESET_DIFFERENCE_DEG,
) -> ViewResolution:
    """Resolve an interactive camera to a preview or formal-export camera."""
    requested_quaternion = camera_quaternion(camera.direction, camera.view_up)
    if policy == "free-preview":
        return ViewResolution(policy, camera, camera, None, 0.0, False, False)
    if policy == "free-export":
        if not allow_free_export:
            raise ViewPolicyError("free-export is disabled")
        return ViewResolution(policy, camera, camera, "free", 0.0, False, True)
    if policy != "approved-presets":
        raise ViewPolicyError(f"unknown view policy: {policy}")
    if not approved_views:
        raise ViewPolicyError("approved-presets requires at least one view")
    if (
        not math.isfinite(max_preset_difference_deg)
        or max_preset_difference_deg <= 0.0
        or max_preset_difference_deg > 180.0
    ):
        raise ViewPolicyError("max preset difference must be in (0, 180]")

    candidates = [
        (
            quaternion_distance_deg(
                requested_quaternion,
                camera_quaternion(profile.direction, profile.view_up),
            ),
            profile.profile_id,
            profile,
        )
        for profile in approved_views
    ]
    difference, _, selected = min(candidates, key=lambda item: (item[0], item[1]))
    if difference > max_preset_difference_deg:
        raise ViewPolicyError(
            "camera is too far from an approved export view "
            f"({difference:.1f} degrees > {max_preset_difference_deg:.1f} degrees)"
        )
    exported = CameraSnapshot(
        position=camera.position,
        focal_point=camera.focal_point,
        view_up=selected.view_up,
        direction=selected.direction,
        projection="orthographic",
        parallel_scale=camera.parallel_scale,
    )
    return ViewResolution(
        policy,
        camera,
        exported,
        selected.profile_id,
        difference,
        difference > 1e-9,
        True,
    )


def camera_quaternion(direction: Point3, view_up: Point3) -> Quaternion:
    """Return a normalized camera-orientation quaternion (w, x, y, z)."""
    forward = _unit(direction, "camera direction")
    requested_up = _unit(view_up, "camera view-up")
    right = _unit(_cross(forward, requested_up), "camera orientation")
    up = _unit(_cross(right, forward), "camera orientation")
    matrix = (
        (right[0], up[0], -forward[0]),
        (right[1], up[1], -forward[1]),
        (right[2], up[2], -forward[2]),
    )
    return _matrix_quaternion(matrix)


def quaternion_distance_deg(first: Quaternion, second: Quaternion) -> float:
    """Return the shortest angular distance between two orientations."""
    left = _unit_quaternion(first)
    right = _unit_quaternion(second)
    dot = abs(sum(a * b for a, b in zip(left, right, strict=True)))
    return math.degrees(2.0 * math.acos(max(-1.0, min(1.0, dot))))


def _matrix_quaternion(matrix: tuple[Point3, Point3, Point3]) -> Quaternion:
    m00, m01, m02 = matrix[0]
    m10, m11, m12 = matrix[1]
    m20, m21, m22 = matrix[2]
    trace = m00 + m11 + m22
    if trace > 0.0:
        scale = math.sqrt(trace + 1.0) * 2.0
        value = (
            0.25 * scale,
            (m21 - m12) / scale,
            (m02 - m20) / scale,
            (m10 - m01) / scale,
        )
    elif m00 > m11 and m00 > m22:
        scale = math.sqrt(1.0 + m00 - m11 - m22) * 2.0
        value = (
            (m21 - m12) / scale,
            0.25 * scale,
            (m01 + m10) / scale,
            (m02 + m20) / scale,
        )
    elif m11 > m22:
        scale = math.sqrt(1.0 + m11 - m00 - m22) * 2.0
        value = (
            (m02 - m20) / scale,
            (m01 + m10) / scale,
            0.25 * scale,
            (m12 + m21) / scale,
        )
    else:
        scale = math.sqrt(1.0 + m22 - m00 - m11) * 2.0
        value = (
            (m10 - m01) / scale,
            (m02 + m20) / scale,
            (m12 + m21) / scale,
            0.25 * scale,
        )
    return _unit_quaternion(value)


def _unit(value: Point3, label: str) -> Point3:
    if not all(math.isfinite(component) for component in value):
        raise ViewPolicyError(f"{label} must be finite")
    length = math.sqrt(sum(component * component for component in value))
    if length <= 1e-12:
        raise ViewPolicyError(f"{label} must be non-zero")
    return tuple(component / length for component in value)  # type: ignore[return-value]


def _unit_quaternion(value: Quaternion) -> Quaternion:
    if not all(math.isfinite(component) for component in value):
        raise ViewPolicyError("camera quaternion must be finite")
    length = math.sqrt(sum(component * component for component in value))
    if length <= 1e-12:
        raise ViewPolicyError("camera quaternion must be non-zero")
    return tuple(component / length for component in value)  # type: ignore[return-value]


def _cross(left: Point3, right: Point3) -> Point3:
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )
