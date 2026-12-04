"""Fuse both hands in a shared camera plane before freezing the source skeleton.

Image evidence controls projection. Depth corrections are explicitly recorded
as monocular priors, not measured contact or calibrated reconstruction.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

import numpy as np

from cv_experiment.estimators.base import HandEstimate

from .connections import BODY_CONNECTIONS, HAND_CONNECTIONS
from .constants import BODY_ID_TO_FIELD, GEOMETRY_EPSILON_M
from .models import BodySkeleton, DataStatus, Handedness, HandSkeleton, Vec3


def preserve_image_layout(
    body: BodySkeleton,
    left: HandSkeleton,
    right: HandSkeleton,
    assigned: Mapping[Handedness, HandEstimate],
    image_size: tuple[int, int],
    camera_to_signer: np.ndarray | None = None,
) -> tuple[BodySkeleton, HandSkeleton, HandSkeleton, dict[str, Any]]:
    """Return a new skeleton; never mutate estimator arrays or caller objects."""
    rotation = (
        np.diag([-1.0, -1.0, 1.0])
        if camera_to_signer is None
        else np.asarray(camera_to_signer, dtype=float)
    )
    if (
        rotation.shape != (3, 3)
        or not np.isfinite(rotation).all()
        or not np.allclose(rotation @ rotation.T, np.eye(3), atol=1e-6)
    ):
        raise ValueError("camera_to_signer must be an orthogonal 3x3 matrix")
    width, height = image_size
    if any(type(value) is not int or value <= 0 for value in image_size):
        raise ValueError("image_size must contain positive integer width and height")
    pixels: dict[Handedness, np.ndarray] = {}
    observations: dict[str, Any] = {
        "version": 1,
        "image_width_px": width,
        "image_height_px": height,
        "coordinate_system": "input_image_top_left_x_right_y_down",
        "source": "hand_estimator.image_joints",
        "hands": {},
        "layout": {"applied": False, "reason": "requires_two_usable_hands"},
    }
    for side in (Handedness.LEFT, Handedness.RIGHT):
        estimate = assigned.get(side)
        try:
            points = np.asarray(estimate.image_joints, dtype=float) if estimate else None
        except (TypeError, ValueError, OverflowError):
            points = None
        # Only visible, finite 2D observations are used; Z is deliberately ignored.
        if (
            points is None
            or points.shape != (21, 3)
            or not np.isfinite(points[:, :2]).all()
            or np.any(points[:, :2] < 0)
            or np.any(points[:, :2] > 1)
        ):
            observations["hands"][side.value] = {"available": False}
            continue
        xy = points[:, :2] * np.array([width, height])
        pixels[side] = xy
        observations["hands"][side.value] = {
            "available": True,
            "landmarks": [
                {
                    "id": i,
                    "x_normalized": float(points[i, 0]),
                    "y_normalized": float(points[i, 1]),
                    "x_px": float(point[0]),
                    "y_px": float(point[1]),
                }
                for i, point in enumerate(xy)
            ],
        }
    if len(pixels) == 2:
        delta = pixels[Handedness.RIGHT][0] - pixels[Handedness.LEFT][0]
        observations["right_minus_left_wrist_px"] = {"x": float(delta[0]), "y": float(delta[1])}
    if (
        len(pixels) != 2
        or left.data_status is not DataStatus.DETECTED
        or right.data_status is not DataStatus.DETECTED
    ):
        return body, left, right, observations

    # Estimate a display scale from existing projected hand bones. It is not a
    # calibrated metric measurement. Use both hands and one isotropic scale.
    camera = {
        side: np.array([[p.x, p.y, p.z] for p in hand.landmarks]) @ rotation
        for side, hand in ((Handedness.LEFT, left), (Handedness.RIGHT, right))
    }
    ratios = []
    for side in (Handedness.LEFT, Handedness.RIGHT):
        xy = pixels[side]
        for start, end in HAND_CONNECTIONS:
            pixel_length = float(np.linalg.norm(xy[end] - xy[start]))
            metric_length = float(np.linalg.norm(camera[side][end, :2] - camera[side][start, :2]))
            if pixel_length > 1e-6 and metric_length > GEOMETRY_EPSILON_M:
                ratios.append(metric_length / pixel_length)
    if not ratios:
        observations["layout"]["reason"] = "degenerate_image_scale"
        return body, left, right, observations
    scale = float(np.median(ratios))
    centre = (pixels[Handedness.LEFT][0] + pixels[Handedness.RIGHT][0]) / 2
    anchor = (camera[Handedness.LEFT][0] + camera[Handedness.RIGHT][0]) / 2
    depth_reviews = {}
    for side in (Handedness.LEFT, Handedness.RIGHT):
        camera[side][:, :2] = anchor[:2] + scale * (pixels[side] - centre)
        camera[side], corrected = regularize_straight_depth(camera[side])
        depth_reviews[side.value] = corrected
    contact = align_projected_contact_depth(camera, pixels, scale)

    def project(hand: HandSkeleton, side: Handedness) -> HandSkeleton:
        return replace(
            hand, landmarks=tuple(Vec3(*map(float, p)) for p in camera[side] @ rotation.T)
        )

    updated_left = project(left, Handedness.LEFT)
    updated_right = project(right, Handedness.RIGHT)
    updated_body = replace(
        body, left_wrist=updated_left.landmarks[0], right_wrist=updated_right.landmarks[0]
    )
    if not _valid_geometry(updated_body, updated_left, updated_right):
        observations["layout"]["reason"] = "invalid_projected_geometry"
        return body, left, right, observations
    observations["layout"] = {
        "applied": True,
        "method": "shared_camera_plane_v2",
        "scale_m_per_px": scale,
        "scale_source": "estimated_projected_hand_bones",
        "image_anchor_px": {"x": float(centre[0]), "y": float(centre[1])},
        "camera_anchor_m": anchor.tolist(),
        "camera_to_signer": rotation.tolist(),
        "depth": "estimated_with_conservative_priors",
        "straight_depth_regularization": depth_reviews,
        "contact_depth_hypothesis": contact,
        "body_anchor": "wrist_midpoint",
        "metric_calibrated": False,
    }
    return updated_body, updated_left, updated_right, observations


def _valid_geometry(body: BodySkeleton, left: HandSkeleton, right: HandSkeleton) -> bool:
    components = [
        ({i: getattr(body, field) for i, field in BODY_ID_TO_FIELD.items()}, BODY_CONNECTIONS),
        (dict(enumerate(left.landmarks)), HAND_CONNECTIONS),
        (dict(enumerate(right.landmarks)), HAND_CONNECTIONS),
    ]
    for points, connections in components:
        # Match the editor's usable coordinate range, including all descendants.
        for point in points.values():
            values = np.array([point.x, point.y, point.z])
            if not np.isfinite(values).all() or np.any(np.abs(values) > 5.0):
                return False
        for start, end in connections:
            a, b = points[start], points[end]
            if np.linalg.norm([a.x - b.x, a.y - b.y, a.z - b.z]) <= GEOMETRY_EPSILON_M:
                return False
    return True


def regularize_straight_depth(points: np.ndarray) -> tuple[np.ndarray, list[int]]:
    """Suppress depth zigzags only in long, near-straight projected fingers.

    Preserve all XY and endpoint depths. Exclude the thumb, short/foreshortened
    chains, and visible bends. This is a prior, not proof of 3D straightness.
    """
    result = points.copy()
    corrected = []
    palm = np.linalg.norm(points[9, :2] - points[0, :2])
    for start in (5, 9, 13, 17):
        chain = points[start : start + 4]
        delta = np.diff(chain[:, :2], axis=0)
        lengths = np.linalg.norm(delta, axis=1)
        if np.min(lengths) < 1e-6 or lengths.sum() < 0.65 * palm:
            continue
        cosine = np.sum(delta[:-1] * delta[1:], axis=1) / (lengths[:-1] * lengths[1:])
        spatial_length = np.linalg.norm(np.diff(chain, axis=0), axis=1).sum()
        if (
            np.min(cosine) < np.cos(np.deg2rad(15))
            or np.linalg.norm(chain[-1, :2] - chain[0, :2]) / lengths.sum() < 0.98
            or lengths.sum() / max(spatial_length, 1e-9) < 0.75
        ):
            continue
        t = np.r_[0.0, np.cumsum(lengths)] / lengths.sum()
        z = chain[0, 2] + t * (chain[-1, 2] - chain[0, 2])
        # Avoid pointless rewrites and large, unsupported depth changes.
        shift = np.max(np.abs(z - chain[:, 2]))
        if 1e-4 < shift <= 0.3 * spatial_length:
            result[start : start + 4, 2] = z
            corrected.append(start)
    return result, corrected


def align_projected_contact_depth(camera, pixels, scale):
    """Bounded depth-only hypothesis for nearby, mutually approaching fingertips.

    Never snap image positions. An overlap alone does not establish contact;
    require visible approach directions and record uncertainty for review.
    """
    left, right = Handedness.LEFT, Handedness.RIGHT
    a, b = pixels[left], pixels[right]
    palm = np.sqrt(np.linalg.norm(a[9] - a[0]) * np.linalg.norm(b[9] - b[0]))
    candidates = []
    for i in (4, 8, 12, 16, 20):
        for j in (4, 8, 12, 16, 20):
            gap = b[j] - a[i]
            distance = np.linalg.norm(gap)
            if palm < 1e-6 or distance > 0.3 * palm:
                continue
            da, db = a[i] - a[i - 1], b[j] - b[j - 1]
            if distance <= 1e-6:
                if np.dot(da, db) < -0.5 * np.linalg.norm(da) * np.linalg.norm(db):
                    candidates.append((distance, i, j))
                continue
            if np.dot(da, gap) > 0 and np.dot(db, -gap) > 0:
                candidates.append((distance, i, j))
    if not candidates:
        return {"applied": False, "reason": "no_unambiguous_approach_pair"}
    candidates.sort()
    distance, i, j = candidates[0]
    # Multiple equally plausible different contacts can require incompatible Z.
    dz = camera[right][j, 2] - camera[left][i, 2]
    for other_distance, k, other_tip in candidates[1:]:
        if (
            other_distance <= distance * 1.25
            and abs(camera[right][other_tip, 2] - camera[left][k, 2] - dz) > 0.01
        ):
            return {"applied": False, "reason": "conflicting_contact_depths"}
    if abs(dz) > min(0.25, 2 * palm * scale):
        return {"applied": False, "reason": "depth_correction_exceeds_bound"}
    camera[left][:, 2] += dz / 2
    camera[right][:, 2] -= dz / 2
    return {
        "applied": True,
        "left_tip": i,
        "right_tip": j,
        "projected_gap_m": float(distance * scale),
        "relative_depth_correction_m": float(dz),
        "requires_review": True,
        "evidence": "nearby_mutually_approaching_image_tips",
    }
