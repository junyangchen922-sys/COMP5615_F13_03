"""Monocular depth priors must be bounded and leave image evidence untouched."""

from dataclasses import replace

import numpy as np
import pytest

from cv_experiment.schema3.adapters import build_signer_frame
from cv_experiment.schema3.models import Handedness
from cv_experiment.schema3.planar import align_projected_contact_depth, regularize_straight_depth
from tests.schema3.factories import detected_pose
from tests.schema3.test_planar_layout import build, coords, touching_hands


def straight():
    points = np.zeros((21, 3))
    points[9] = [0, 0.06, 0]
    points[5:9] = [[0.02, 0.06, 0], [0.02, 0.09, 0.014], [0.02, 0.115, -0.006], [0.02, 0.14, 0.01]]
    return points


def test_straight_depth_retains_projection_endpoints_and_input():
    points = straight()
    before = points.copy()
    result, changed = regularize_straight_depth(points)
    assert changed == [5]
    np.testing.assert_array_equal(points, before)
    np.testing.assert_array_equal(result[:, :2], points[:, :2])
    np.testing.assert_array_equal(result[[5, 8]], points[[5, 8]])
    vectors = np.diff(result[5:9], axis=0)
    assert np.linalg.norm(np.cross(vectors[0], vectors[1])) < 1e-12


@pytest.mark.parametrize("kind", ["bent", "foreshortened", "short", "collapsed"])
def test_ambiguous_or_curved_fingers_are_not_straightened(kind):
    p = straight()
    if kind == "bent":
        p[7:9, 0] += [0.025, 0.04]
    if kind == "foreshortened":
        p[6:9, 2] = [0.07, 0.08, 0.14]
    if kind == "short":
        p[5:9, :2] *= 0.1
    if kind == "collapsed":
        p[6] = p[5]
    result, changed = regularize_straight_depth(p)
    assert changed == []
    np.testing.assert_array_equal(result, p)


def contact_inputs(gap=10):
    a = np.zeros((21, 2))
    b = np.zeros((21, 2))
    a[9] = [0, 100]
    b[9] = [0, 100]
    # Only these two tips approach each other; other distal edges have no direction.
    a[3:5] = [[20, 100], [40, 100]]
    b[7:9] = [[60 + gap, 100], [40 + gap, 100]]
    pixels = {Handedness.LEFT: a, Handedness.RIGHT: b}
    camera = {
        Handedness.LEFT: np.column_stack((a * 0.001, np.zeros(21))),
        Handedness.RIGHT: np.column_stack((b * 0.001, np.full(21, 0.08))),
    }
    return camera, pixels


@pytest.mark.parametrize("gap", [0, 10])
def test_contact_prior_only_translates_depth_and_preserves_local_geometry(gap):
    camera, pixels = contact_inputs(gap)
    before = {k: v.copy() for k, v in camera.items()}
    review = align_projected_contact_depth(camera, pixels, 0.001)
    assert review["applied"] and review["requires_review"]
    assert camera[Handedness.LEFT][4, 2] == pytest.approx(camera[Handedness.RIGHT][8, 2])
    for k in camera:
        np.testing.assert_array_equal(camera[k][:, :2], before[k][:, :2])
        np.testing.assert_allclose(camera[k] - camera[k][0], before[k] - before[k][0], atol=1e-12)


@pytest.mark.parametrize("kind", ["separated", "away", "huge_depth", "conflict"])
def test_contact_prior_rejects_unsupported_pairs(kind):
    camera, pixels = contact_inputs(100 if kind == "separated" else 10)
    if kind == "away":
        pixels[Handedness.LEFT][3] = [60, 100]
    if kind == "huge_depth":
        camera[Handedness.RIGHT][:, 2] = 1
    if kind == "conflict":
        pixels[Handedness.RIGHT][11:13] = [[70, 100], [50, 100]]
        camera[Handedness.RIGHT][12, 2] += 0.05
    before = {k: v.copy() for k, v in camera.items()}
    review = align_projected_contact_depth(camera, pixels, 0.001)
    assert not review["applied"]
    for k in camera:
        np.testing.assert_array_equal(camera[k], before[k])


def test_rotated_body_frame_does_not_distort_image_offsets():
    pose = detected_pose()
    angle = 0.7
    rotation = np.array(
        [[np.cos(angle), 0, np.sin(angle)], [0, 1, 0], [-np.sin(angle), 0, np.cos(angle)]]
    )
    pose = replace(pose, world_joints=pose.world_joints @ rotation.T)
    frame = build_signer_frame(pose.world_joints)
    hands = touching_hands()
    new = build(hands, pose)
    a, b = coords(new.left_hand) @ frame.matrix, coords(new.right_hand) @ frame.matrix
    scale = new.body["metadata"]["image_observations"]["layout"]["scale_m_per_px"]
    expected = (
        (hands.hands[1].image_joints[:, :2] - hands.hands[0].image_joints[:, :2])
        * [1000, 600]
        * scale
    )
    np.testing.assert_allclose(b[:, :2] - a[:, :2], expected, atol=1e-12)


def test_captured_a_detection_regression_and_input_immutability():
    import json
    from pathlib import Path

    from cv_experiment.estimators.base import EstimationResult, HandEstimate, PoseEstimationResult

    raw = json.loads((Path(__file__).parent / "fixtures/source_layout_a.json").read_text())
    hands = EstimationResult(
        [
            HandEstimate(
                image_joints=np.array(h["image"]),
                spatial_joints=np.array(h["world"]),
                metric_reference_joints=np.array(h["world"]),
                handedness=h["side"],
                handedness_score=h["score"],
            )
            for h in raw["hands"]
        ],
        {},
        0,
    )
    pose = PoseEstimationResult(np.array(raw["pose"]), {}, 0)
    snapshots = [(h.image_joints.copy(), h.spatial_joints.copy()) for h in hands.hands]
    old = build(hands, pose, size=None)
    new = build(hands, pose, size=tuple(raw["size"]))
    assert np.linalg.norm(coords(old.left_hand)[8] - coords(old.right_hand)[4]) > 0.1
    assert np.linalg.norm(coords(new.left_hand)[8] - coords(new.right_hand)[4]) < 0.025
    v = np.diff(coords(new.left_hand)[5:9], axis=0)
    cos = np.sum(v[:-1] * v[1:], axis=1) / (
        np.linalg.norm(v[:-1], axis=1) * np.linalg.norm(v[1:], axis=1)
    )
    assert np.min(cos) > np.cos(np.deg2rad(15))
    for hand, (xy, world) in zip(hands.hands, snapshots, strict=True):
        np.testing.assert_array_equal(hand.image_joints, xy)
        np.testing.assert_array_equal(hand.spatial_joints, world)
    repeated = build(hands, pose, size=tuple(raw["size"]))
    assert new.left_hand == repeated.left_hand and new.right_hand == repeated.right_hand
