from __future__ import annotations

import pytest

from cv_experiment.schema3.models import DataStatus, Handedness, HandSkeleton, SignSkeleton, Vec3
from cv_experiment.schema3.templates import default_sign_skeleton


def test_hand_skeleton_rejects_anything_except_21_landmarks() -> None:
    """A relaxed landmark-count check would let invalid Schema 3 hands through."""
    with pytest.raises(ValueError, match="exactly 21 landmarks"):
        HandSkeleton(
            handedness=Handedness.LEFT,
            data_status=DataStatus.DETECTED,
            landmarks=(Vec3(0.0, 0.0, 0.0),) * 20,
        )


def test_hand_skeleton_copies_a_mutable_landmark_collection() -> None:
    """Retaining a caller list would mutate a validated skeleton after construction."""
    source_landmarks = [Vec3(0.0, 0.0, 0.0)] * 21
    skeleton = HandSkeleton(
        handedness=Handedness.LEFT,
        data_status=DataStatus.DETECTED,
        landmarks=source_landmarks,  # pyright: ignore[reportArgumentType]
    )

    source_landmarks[0] = Vec3(1.0, 2.0, 3.0)

    assert isinstance(skeleton.landmarks, tuple)
    assert skeleton.landmarks[0] == Vec3(0.0, 0.0, 0.0)


def test_sign_skeleton_rejects_non_schema3_version() -> None:
    """A runtime version check prevents a Schema 2 skeleton entering the Schema 3 API."""
    valid = default_sign_skeleton("ASL", "A")

    with pytest.raises(ValueError, match='exactly "3.0"'):
        SignSkeleton(
            schema_version="2.0",  # pyright: ignore[reportArgumentType]
            sign_language=valid.sign_language,
            symbol=valid.symbol,
            coordinate_system=valid.coordinate_system,
            body=valid.body,
            left_hand=valid.left_hand,
            right_hand=valid.right_hand,
        )


def test_sign_skeleton_is_deeply_immutable() -> None:
    """Mutable landmark collections could let a validated skeleton be changed later."""
    skeleton = default_sign_skeleton("ASL", "A")

    assert len(skeleton.all_points()) == 50
    with pytest.raises((AttributeError, TypeError)):
        skeleton.left_hand.landmarks += (Vec3(0.0, 0.0, 0.0),)  # pyright: ignore[reportAttributeAccessIssue]
