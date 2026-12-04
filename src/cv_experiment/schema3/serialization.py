"""Serialize immutable Schema 3.0 skeletons into complete JSON documents."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict
from typing import Any

from .constants import BODY_ID_TO_FIELD
from .models import HandSkeleton, Schema3Documents, SignSkeleton


def documents_from_skeleton(
    skeleton: SignSkeleton,
    *,
    metadata: Mapping[str, object] | None = None,
) -> Schema3Documents:
    """Serialize a complete immutable skeleton as Schema 3.0 documents."""
    if not isinstance(skeleton, SignSkeleton):
        raise TypeError("documents_from_skeleton requires a SignSkeleton")

    coordinate_system = asdict(skeleton.coordinate_system)
    body: dict[str, Any] = {
        "schema_version": skeleton.schema_version,
        "type": "sign_pose",
        "sign_language": skeleton.sign_language,
        "symbol": skeleton.symbol,
        "coordinate_system": coordinate_system,
        "hands": {
            "left": {"file": "left_hand.json"},
            "right": {"file": "right_hand.json"},
        },
        "body": {
            "data_status": skeleton.body.data_status.value,
            "landmarks": [
                {"id": landmark_id, **asdict(getattr(skeleton.body, field_name))}
                for landmark_id, field_name in BODY_ID_TO_FIELD.items()
            ],
        },
    }
    if metadata is not None:
        body["metadata"] = normalize_metadata(metadata)

    return Schema3Documents(
        body=body,
        left_hand=hand_document(skeleton.left_hand, coordinate_system),
        right_hand=hand_document(skeleton.right_hand, coordinate_system),
    )


def hand_document(
    hand: HandSkeleton, coordinate_system: Mapping[str, object]
) -> dict[str, Any]:
    """Serialize one immutable hand skeleton into a Schema 3.0 Hand document."""
    return {
        "schema_version": "3.0",
        "type": "mediapipe_hand",
        "handedness": hand.handedness.value,
        "data_status": hand.data_status.value,
        "coordinate_system": dict(coordinate_system),
        "landmarks": [
            {"id": index, **asdict(point)} for index, point in enumerate(hand.landmarks)
        ],
    }


def normalize_metadata(metadata: Mapping[str, object]) -> dict[str, Any]:
    """Return an isolated JSON-compatible metadata mapping."""
    try:
        encoded = json.dumps(dict(metadata), ensure_ascii=False, allow_nan=False)
        normalized = json.loads(encoded)
    except (TypeError, ValueError) as error:
        raise ValueError("metadata must be JSON-compatible") from error
    if not isinstance(normalized, dict):
        raise ValueError("metadata must be JSON-compatible")
    return normalized
