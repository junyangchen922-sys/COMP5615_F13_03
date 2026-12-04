from __future__ import annotations

import math
from dataclasses import astuple

import numpy as np

from cv_experiment.schema3.constants import GEOMETRY_EPSILON_M
from cv_experiment.schema3.models import Handedness
from cv_experiment.schema3.templates import default_body, default_hand


def test_templates_are_non_degenerate_and_wrist_aligned() -> None:
    """A zero-sized or detached fallback template cannot be safely rendered."""
    body = default_body()
    left = default_hand(Handedness.LEFT, body.left_wrist)
    right = default_hand(Handedness.RIGHT, body.right_wrist)

    assert left.landmarks[0] == body.left_wrist
    assert right.landmarks[0] == body.right_wrist
    points = np.asarray([(point.x, point.y, point.z) for point in left.landmarks])
    assert float(np.linalg.norm(points.max(axis=0) - points.min(axis=0))) > GEOMETRY_EPSILON_M
    assert math.dist(
        astuple(body.left_shoulder), astuple(body.right_shoulder)
    ) > GEOMETRY_EPSILON_M


def test_default_body_raises_elbows_and_places_wrists_in_front_of_chest() -> None:
    """Low, coplanar wrists would restore the unnatural hanging-arm fallback."""
    body = default_body()

    for shoulder, elbow, wrist, hip in (
        (body.left_shoulder, body.left_elbow, body.left_wrist, body.left_hip),
        (body.right_shoulder, body.right_elbow, body.right_wrist, body.right_hip),
    ):
        assert hip.y < wrist.y < elbow.y < shoulder.y
        assert abs(wrist.x) < abs(elbow.x)
        assert shoulder.z > elbow.z > wrist.z


def test_opposite_hand_template_is_mirrored_across_the_wrist() -> None:
    """Missing handedness mirroring would produce identical left and right fallback hands."""
    origin = default_body().left_wrist
    left = default_hand(Handedness.LEFT, origin)
    right = default_hand(Handedness.RIGHT, origin)

    assert left.landmarks[1].x - origin.x == -(right.landmarks[1].x - origin.x)
    assert left.landmarks[1].y == right.landmarks[1].y
    assert left.landmarks[1].z == right.landmarks[1].z


def test_default_hands_extend_away_from_the_forearms() -> None:
    """A fallback hand folded back toward its elbow looks upside down."""
    body = default_body()

    for elbow, wrist, hand in (
        (body.left_elbow, body.left_wrist, default_hand(Handedness.LEFT, body.left_wrist)),
        (
            body.right_elbow,
            body.right_wrist,
            default_hand(Handedness.RIGHT, body.right_wrist),
        ),
    ):
        fingertips = [hand.landmarks[index] for index in (4, 8, 12, 16, 20)]
        fingertip_center = np.mean(
            [(point.x, point.y, point.z) for point in fingertips], axis=0
        )
        forearm = np.asarray((elbow.x - wrist.x, elbow.y - wrist.y, elbow.z - wrist.z))
        hand_direction = fingertip_center - np.asarray((wrist.x, wrist.y, wrist.z))

        assert float(np.dot(forearm, hand_direction)) < 0.0


def test_default_hand_thumbs_face_inward_toward_the_torso() -> None:
    """Mirroring the unrotated template puts each fallback thumb on the outside."""
    body = default_body()
    left = default_hand(Handedness.LEFT, body.left_wrist)
    right = default_hand(Handedness.RIGHT, body.right_wrist)

    assert left.landmarks[1].x > body.left_wrist.x
    assert right.landmarks[1].x < body.right_wrist.x
