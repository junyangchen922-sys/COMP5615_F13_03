"""Adapt estimator output into the canonical Schema 3.0 signer-world frame."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

from cv_experiment.estimators.base import EstimationResult, HandEstimate, PoseEstimationResult

from .connections import BODY_CONNECTIONS, HAND_CONNECTIONS
from .constants import (
    BODY_ID_TO_FIELD,
    BODY_LANDMARK_IDS,
    GEOMETRY_EPSILON_M,
    SCHEMA_VERSION,
    SIGNER_WORLD_V1,
)
from .models import (
    BodySkeleton,
    DataStatus,
    Handedness,
    HandSkeleton,
    Schema3Documents,
    SignSkeleton,
    Vec3,
)
from .planar import preserve_image_layout
from .serialization import documents_from_skeleton
from .templates import default_body, default_hand

_CAMERA_TO_SIGNER = np.diag((-1.0, -1.0, 1.0))
_EXPECTED_POSE_SHAPE = (33, 3)
_EXPECTED_HAND_SHAPE = (21, 3)
_PALM_BASIS_IDS = (0, 5, 9, 17)


@dataclass(frozen=True, slots=True)
class SignerFrame:
    """Rigid camera-to-signer transform derived from one Pose detection."""

    origin: np.ndarray
    matrix: np.ndarray
    has_detected_pose: bool


def build_signer_frame(pose_world: np.ndarray | None) -> SignerFrame:
    """Build signer_world_v1 axes, or the deterministic camera fallback."""
    points = _coerce_points(pose_world, _EXPECTED_POSE_SHAPE)
    if points is None:
        return _fallback_frame()

    required = points[np.asarray(BODY_LANDMARK_IDS)]
    if not np.isfinite(required).all():
        return _fallback_frame()

    left_hip = points[23]
    right_hip = points[24]
    left_shoulder = points[11]
    right_shoulder = points[12]
    origin = (left_hip + right_hip) / 2.0
    x_axis = _normalized(right_hip - left_hip)
    if x_axis is None:
        return _fallback_frame()

    shoulder_midpoint = (left_shoulder + right_shoulder) / 2.0
    y_hint = shoulder_midpoint - origin
    y_axis = _normalized(y_hint - np.dot(y_hint, x_axis) * x_axis)
    if y_axis is None:
        return _fallback_frame()

    z_axis = _normalized(np.cross(x_axis, y_axis))
    if z_axis is None:
        return _fallback_frame()
    if float(np.linalg.norm(right_shoulder - left_shoulder)) <= GEOMETRY_EPSILON_M:
        return _fallback_frame()

    matrix = np.stack((x_axis, y_axis, z_axis))
    if float(np.linalg.det(matrix)) <= 0.0:
        return _fallback_frame()
    if _transform_body_points(points, origin, matrix) is None:
        return _fallback_frame()
    return SignerFrame(origin=origin, matrix=matrix, has_detected_pose=True)


def adapt_hand_estimate(
    estimate: HandEstimate,
    wrist: Vec3,
    frame: SignerFrame,
    side: Handedness,
) -> HandSkeleton:
    """Fit a backend Hand shape to its metric reference and anchor its wrist."""
    detected_side = _handedness(estimate.handedness)
    if detected_side is not side:
        return default_hand(side, wrist)

    source = _valid_points(estimate.spatial_joints, _EXPECTED_HAND_SHAPE)
    reference = _valid_points(estimate.metric_reference_joints, _EXPECTED_HAND_SHAPE)
    if source is None or reference is None:
        return default_hand(side, wrist)

    source_basis = _palm_basis(source)
    reference_basis = _palm_basis(reference)
    source_scale = float(np.linalg.norm(source[9] - source[0]))
    reference_scale = float(np.linalg.norm(reference[9] - reference[0]))
    if (
        source_basis is None
        or reference_basis is None
        or source_scale <= GEOMETRY_EPSILON_M
        or reference_scale <= GEOMETRY_EPSILON_M
    ):
        return default_hand(side, wrist)

    source_relative = source - source[0]
    fitted = (
        source_relative
        @ source_basis.T
        @ reference_basis
        * (reference_scale / source_scale)
    )
    canonical = fitted @ frame.matrix.T
    wrist_point = np.asarray((wrist.x, wrist.y, wrist.z), dtype=np.float64)
    canonical += wrist_point
    canonical[0] = wrist_point
    if not np.isfinite(canonical).all() or _has_degenerate_topology(
        canonical, HAND_CONNECTIONS
    ):
        return default_hand(side, wrist)

    return HandSkeleton(
        handedness=side,
        data_status=DataStatus.DETECTED,
        landmarks=tuple(Vec3(*(float(value) for value in point)) for point in canonical),
    )


def build_schema3_documents(
    hand_result: EstimationResult,
    pose_result: PoseEstimationResult,
    *,
    sign_language: str,
    symbol: str,
    metadata: Mapping[str, object] | None = None,
    image_size: tuple[int, int] | None = None,
) -> Schema3Documents:
    """Build complete Body, left Hand, and right Hand Schema 3.0 documents."""
    frame = build_signer_frame(pose_result.world_joints)
    body = _adapt_body(pose_result.world_joints, frame)
    assigned = _assign_hands(hand_result.hands)
    left = _adapt_or_default(
        assigned.get(Handedness.LEFT), body.left_wrist, frame, Handedness.LEFT
    )
    right = _adapt_or_default(
        assigned.get(Handedness.RIGHT), body.right_wrist, frame, Handedness.RIGHT
    )
    if image_size is not None:
        body, left, right, observations = preserve_image_layout(
            body, left, right, assigned, image_size, frame.matrix
        )
        metadata = {**(metadata or {}), "image_observations": observations}
    return _documents(
        body,
        left,
        right,
        sign_language=sign_language,
        symbol=symbol,
        metadata=metadata,
    )


def _fallback_frame() -> SignerFrame:
    return SignerFrame(
        origin=np.zeros(3, dtype=np.float64),
        matrix=_CAMERA_TO_SIGNER.copy(),
        has_detected_pose=False,
    )


def _valid_points(points: np.ndarray | None, shape: tuple[int, int]) -> np.ndarray | None:
    array = _coerce_points(points, shape)
    if array is None or not np.isfinite(array).all():
        return None
    return array


def _coerce_points(points: np.ndarray | None, shape: tuple[int, int]) -> np.ndarray | None:
    if points is None:
        return None
    try:
        array = np.asarray(points, dtype=np.float64)
    except (TypeError, ValueError, OverflowError):
        return None
    if array.shape != shape:
        return None
    return array


def _normalized(vector: np.ndarray) -> np.ndarray | None:
    length = float(np.linalg.norm(vector))
    if not np.isfinite(length) or length <= GEOMETRY_EPSILON_M:
        return None
    return vector / length


def _palm_basis(points: np.ndarray) -> np.ndarray | None:
    wrist_id, index_mcp_id, middle_mcp_id, little_mcp_id = _PALM_BASIS_IDS
    across = _normalized(points[index_mcp_id] - points[little_mcp_id])
    if across is None:
        return None
    middle = points[middle_mcp_id] - points[wrist_id]
    forward = _normalized(middle - np.dot(middle, across) * across)
    if forward is None:
        return None
    normal = _normalized(np.cross(across, forward))
    if normal is None:
        return None
    return np.stack((across, forward, normal))


def _adapt_body(pose_world: np.ndarray | None, frame: SignerFrame) -> BodySkeleton:
    points = _coerce_points(pose_world, _EXPECTED_POSE_SHAPE)
    if not frame.has_detected_pose or points is None:
        return default_body()
    canonical = _transform_body_points(points, frame.origin, frame.matrix)
    body_indices = {
        landmark_id: index for index, landmark_id in enumerate(BODY_LANDMARK_IDS)
    }
    if canonical is None or _has_degenerate_topology(
        canonical,
        BODY_CONNECTIONS,
        body_indices,
    ):
        return default_body()
    values = {
        field: Vec3(*(float(value) for value in canonical[index]))
        for index, field in enumerate(BODY_ID_TO_FIELD.values())
    }
    return BodySkeleton(data_status=DataStatus.DETECTED, **values)


def _transform_body_points(
    points: np.ndarray, origin: np.ndarray, matrix: np.ndarray
) -> np.ndarray | None:
    with np.errstate(over="ignore", invalid="ignore"):
        canonical = (points[np.asarray(BODY_LANDMARK_IDS)] - origin) @ matrix.T
    if not np.isfinite(canonical).all():
        return None
    return canonical


def _has_degenerate_topology(
    points: np.ndarray,
    connections: tuple[tuple[int, int], ...],
    id_to_index: Mapping[int, int] | None = None,
) -> bool:
    for start_id, end_id in connections:
        start_index = id_to_index[start_id] if id_to_index is not None else start_id
        end_index = id_to_index[end_id] if id_to_index is not None else end_id
        length = math.dist(points[start_index], points[end_index])
        if length <= GEOMETRY_EPSILON_M:
            return True
    return False


def _handedness(value: str | None) -> Handedness | None:
    if not isinstance(value, str):
        return None
    normalized = value.casefold()
    if normalized == Handedness.LEFT.value:
        return Handedness.LEFT
    if normalized == Handedness.RIGHT.value:
        return Handedness.RIGHT
    return None


def _assign_hands(hands: list[HandEstimate]) -> dict[Handedness, HandEstimate]:
    candidates = sorted(
        enumerate(hands),
        key=lambda item: (
            -(item[1].handedness_score if item[1].handedness_score is not None else 0.0),
            item[0],
        ),
    )
    assigned: dict[Handedness, HandEstimate] = {}
    for _, estimate in candidates:
        side = _handedness(estimate.handedness)
        if side is not None and side not in assigned:
            assigned[side] = estimate
    return assigned


def _adapt_or_default(
    estimate: HandEstimate | None,
    wrist: Vec3,
    frame: SignerFrame,
    side: Handedness,
) -> HandSkeleton:
    if estimate is None:
        return default_hand(side, wrist)
    return adapt_hand_estimate(estimate, wrist, frame, side)


def _documents(
    body: BodySkeleton,
    left: HandSkeleton,
    right: HandSkeleton,
    *,
    sign_language: str,
    symbol: str,
    metadata: Mapping[str, object] | None,
) -> Schema3Documents:
    return documents_from_skeleton(
        SignSkeleton(
            schema_version=SCHEMA_VERSION,
            sign_language=sign_language,
            symbol=symbol,
            coordinate_system=SIGNER_WORLD_V1,
            body=body,
            left_hand=left,
            right_hand=right,
        ),
        metadata=metadata,
    )
