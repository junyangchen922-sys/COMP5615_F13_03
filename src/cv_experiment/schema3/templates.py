"""Deterministic non-degenerate fallbacks for missing Schema 3.0 detections."""

from __future__ import annotations

from .constants import SCHEMA_VERSION, SIGNER_WORLD_V1
from .models import BodySkeleton, DataStatus, Handedness, HandSkeleton, SignSkeleton, Vec3

DEFAULT_POSE: tuple[tuple[float, float, float], ...] = (
    (0.00, -1.00, 0.00),
    (-0.22, -0.78, 0.02), (-0.45, -0.52, 0.04), (-0.68, -0.24, 0.03), (-0.90, 0.02, 0.00),
    (-0.38, -0.35, 0.00), (-0.41, 0.12, 0.00), (-0.43, 0.53, 0.00), (-0.44, 0.88, 0.00),
    (0.00, -0.30, 0.00), (0.00, 0.22, 0.00), (0.00, 0.67, 0.00), (0.00, 1.04, 0.00),
    (0.34, -0.36, 0.00), (0.37, 0.12, 0.00), (0.39, 0.52, 0.00), (0.40, 0.84, 0.00),
    (0.63, -0.50, 0.00), (0.68, -0.08, 0.00), (0.71, 0.25, 0.00), (0.73, 0.53, 0.00),
)
_HAND_TEMPLATE_SCALE_M = 0.08


def default_body() -> BodySkeleton:
    """Return the neutral signer-world body fallback in meters."""
    return BodySkeleton(
        data_status=DataStatus.DEFAULT,
        left_hip=Vec3(-0.15, 0.00, 0.00),
        right_hip=Vec3(0.15, 0.00, 0.00),
        left_shoulder=Vec3(-0.20, 0.55, 0.00),
        right_shoulder=Vec3(0.20, 0.55, 0.00),
        left_elbow=Vec3(-0.38, 0.42, -0.04),
        right_elbow=Vec3(0.38, 0.42, -0.04),
        left_wrist=Vec3(-0.24, 0.38, -0.10),
        right_wrist=Vec3(0.24, 0.38, -0.10),
    )


def default_hand(handedness: Handedness, wrist: Vec3) -> HandSkeleton:
    """Return an outward wrist-anchored hand, mirrored for the opposite side."""
    origin_x, origin_y, origin_z = DEFAULT_POSE[0]
    x_mirror = 1.0 if handedness is Handedness.LEFT else -1.0
    landmarks = tuple(
        Vec3(
            wrist.x - x_mirror * (x - origin_x) * _HAND_TEMPLATE_SCALE_M,
            wrist.y - (y - origin_y) * _HAND_TEMPLATE_SCALE_M,
            wrist.z + (z - origin_z) * _HAND_TEMPLATE_SCALE_M,
        )
        for x, y, z in DEFAULT_POSE
    )
    return HandSkeleton(
        handedness=handedness,
        data_status=DataStatus.DEFAULT,
        landmarks=landmarks,
    )


def default_sign_skeleton(sign_language: str, symbol: str) -> SignSkeleton:
    """Return a complete deterministic fallback sample for tests and producers."""
    body = default_body()
    return SignSkeleton(
        schema_version=SCHEMA_VERSION,
        sign_language=sign_language,
        symbol=symbol,
        coordinate_system=SIGNER_WORLD_V1,
        body=body,
        left_hand=default_hand(Handedness.LEFT, body.left_wrist),
        right_hand=default_hand(Handedness.RIGHT, body.right_wrist),
    )
