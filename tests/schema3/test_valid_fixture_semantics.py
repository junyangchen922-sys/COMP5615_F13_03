"""Semantic checks for the committed, human-inspectable Schema 3.0 fixture."""

from __future__ import annotations

import math
from pathlib import Path

from cv_experiment.schema3 import Vec3, load_sign_skeleton

ASL_A_FIXTURE = Path("schemas/schema3.0/fixtures/valid/ASL_A/body.json")
DOUBLE_THUMBS_UP_FIXTURE = Path(
    "schemas/schema3.0/fixtures/valid/DOUBLE_THUMBS_UP/body.json"
)


def _distance(start: Vec3, end: Vec3) -> float:
    return math.dist(
        (start.x, start.y, start.z),
        (end.x, end.y, end.z),
    )


def test_asl_a_fixture_uses_a_detected_right_hand_with_curled_fingers() -> None:
    """Replacing the A fist with the neutral open-hand fallback must fail."""
    skeleton = load_sign_skeleton(ASL_A_FIXTURE)
    points = skeleton.right_hand.landmarks
    wrist = points[0]

    assert skeleton.right_hand.data_status == "detected"
    for pip_id, tip_id in ((6, 8), (10, 12), (14, 16), (18, 20)):
        assert _distance(points[tip_id], wrist) < _distance(points[pip_id], wrist)


def test_asl_a_fixture_has_meaningful_three_dimensional_hand_depth() -> None:
    """Flattening the fixture back into a near-planar diagram must fail."""
    skeleton = load_sign_skeleton(ASL_A_FIXTURE)
    z_values = [point.z for point in skeleton.right_hand.landmarks]

    assert max(z_values) - min(z_values) >= 0.02


def test_asl_a_fixture_uses_the_default_forward_chest_arm_pose() -> None:
    """Leaving the committed fallback body in its old hanging pose must fail."""
    body = load_sign_skeleton(ASL_A_FIXTURE).body

    for shoulder, elbow, wrist, hip in (
        (body.left_shoulder, body.left_elbow, body.left_wrist, body.left_hip),
        (body.right_shoulder, body.right_elbow, body.right_wrist, body.right_hip),
    ):
        assert hip.y < wrist.y < elbow.y < shoulder.y
        assert abs(wrist.x) < abs(elbow.x)
        assert shoulder.z > elbow.z > wrist.z


def test_double_thumbs_up_fixture_is_complete_detected_gesture() -> None:
    """Removing or mislabelling the second valid gesture must fail."""
    assert DOUBLE_THUMBS_UP_FIXTURE.is_file()

    skeleton = load_sign_skeleton(DOUBLE_THUMBS_UP_FIXTURE)

    assert skeleton.sign_language == "GESTURE"
    assert skeleton.symbol == "DOUBLE_THUMBS_UP"
    assert skeleton.body.data_status == "detected"
    assert skeleton.left_hand.data_status == "detected"
    assert skeleton.right_hand.data_status == "detected"


def test_double_thumbs_up_fixture_places_both_raised_thumbs_at_the_chest() -> None:
    """Open hands, lowered thumbs, or hands outside the chest must fail."""
    skeleton = load_sign_skeleton(DOUBLE_THUMBS_UP_FIXTURE)

    for hand, body_wrist, shoulder, hip in (
        (
            skeleton.left_hand,
            skeleton.body.left_wrist,
            skeleton.body.left_shoulder,
            skeleton.body.left_hip,
        ),
        (
            skeleton.right_hand,
            skeleton.body.right_wrist,
            skeleton.body.right_shoulder,
            skeleton.body.right_hip,
        ),
    ):
        points = hand.landmarks
        assert hip.y < body_wrist.y < shoulder.y
        assert points[4].y > points[2].y
        assert points[4].y > max(points[index].y for index in (8, 12, 16, 20))
        for pip_id, tip_id in ((6, 8), (10, 12), (14, 16), (18, 20)):
            assert _distance(points[tip_id], points[0]) < _distance(
                points[pip_id], points[0]
            )


def test_double_thumbs_up_fixture_keeps_three_dimensional_hand_depth() -> None:
    """Flattening either detected hand into a diagram must fail."""
    skeleton = load_sign_skeleton(DOUBLE_THUMBS_UP_FIXTURE)

    for hand in (skeleton.left_hand, skeleton.right_hand):
        z_values = [point.z for point in hand.landmarks]
        assert max(z_values) - min(z_values) >= 0.02
