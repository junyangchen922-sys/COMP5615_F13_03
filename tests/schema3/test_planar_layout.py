"""Regression: touching image fingertips must not inherit default wrist separation."""

from dataclasses import replace

import cv2
import numpy as np
import pytest

from cv_experiment.pipeline import SignDetector, write_schema3_sample
from cv_experiment.schema3 import build_schema3_documents, load_sign_skeleton
from tests.schema3.factories import detected_pose, no_pose, two_hands


def touching_hands(width=1000, height=600):
    result = two_hands()
    left, right = result.hands
    assert left.spatial_joints is not None
    assert right.spatial_joints is not None
    left_xy = left.spatial_joints[:, :2].astype(float) * 1000 + [450, 250]
    right_xy = right.spatial_joints[:, :2].astype(float) * 1000 + [550, 250]
    right_xy += left_xy[8] - right_xy[8]
    hands = []
    for estimate, xy in ((left, left_xy), (right, right_xy)):
        image = np.column_stack((xy / [width, height], np.zeros(21)))
        hands.append(replace(estimate, image_joints=image))
    return replace(result, hands=hands)


def build(hands=None, pose=None, size=(1000, 600), **kwargs):
    return build_schema3_documents(
        touching_hands() if hands is None else hands,
        no_pose() if pose is None else pose,
        sign_language="BSL",
        symbol="B",
        image_size=size,
        **kwargs,
    )


def coords(document):
    return np.array([[p[axis] for axis in "xyz"] for p in document["landmarks"]])


def test_touching_fingertips_share_xy_and_depth_is_unchanged(tmp_path):
    hands = touching_hands()
    old = build(hands, size=None)
    new = build(hands)
    left, right = coords(new.left_hand), coords(new.right_hand)
    old_left, old_right = coords(old.left_hand), coords(old.right_hand)
    assert np.linalg.norm(old_left[8, :2] - old_right[8, :2]) > 0.1
    np.testing.assert_allclose(left[8, :2], right[8, :2], atol=1e-12)
    np.testing.assert_array_equal(left[:, 2], old_left[:, 2])
    np.testing.assert_array_equal(right[:, 2], old_right[:, 2])
    assert new.body["body"]["data_status"] == "default"
    assert new.left_hand["data_status"] == new.right_hand["data_status"] == "detected"
    path = write_schema3_sample(new, tmp_path / "sample")
    skeleton = load_sign_skeleton(path)
    assert skeleton.body.left_wrist == skeleton.left_hand.landmarks[0]
    assert skeleton.body.right_wrist == skeleton.right_hand.landmarks[0]
    assert len(skeleton.all_points()) == 50


def test_all_cross_hand_offsets_follow_one_isotropic_pixel_transform():
    hands = touching_hands()
    new = build(hands)
    scale = new.body["metadata"]["image_observations"]["layout"]["scale_m_per_px"]
    for i in range(21):
        for j in range(21):
            pixel_delta = (
                hands.hands[1].image_joints[j, :2] - hands.hands[0].image_joints[i, :2]
            ) * [1000, 600]
            actual = coords(new.right_hand)[j, :2] - coords(new.left_hand)[i, :2]
            np.testing.assert_allclose(actual, -scale * pixel_delta, atol=1e-12)


def test_portrait_and_resolution_changes_preserve_layout():
    reference = build()
    portrait = build(touching_hands(600, 1000), size=(600, 1000))
    resized = build(touching_hands(), size=(2000, 1200))
    for documents in (portrait, resized):
        np.testing.assert_allclose(coords(documents.left_hand), coords(reference.left_hand))
        np.testing.assert_allclose(coords(documents.right_hand), coords(reference.right_hand))


def test_body_detected_preserves_image_layout_and_non_wrist_body():
    hands = touching_hands()
    old = build(hands, detected_pose(), size=None)
    new = build(hands, detected_pose())
    np.testing.assert_allclose(
        coords(new.left_hand)[8, :2], coords(new.right_hand)[8, :2], atol=1e-12
    )
    for before, after in zip(
        old.body["body"]["landmarks"], new.body["body"]["landmarks"], strict=True
    ):
        if before["id"] not in (15, 16):
            assert before == after
    assert new.body["metadata"]["image_observations"]["layout"]["applied"]


@pytest.mark.parametrize("bad", ["missing", "nan", "out_of_frame", "collapsed", "bad_shape"])
def test_unusable_image_data_keeps_safe_existing_geometry(bad):
    hands = touching_hands()
    first = hands.hands[0]
    if bad == "missing":
        hands = replace(hands, hands=hands.hands[:1])
    else:
        image = first.image_joints.copy()
        if bad == "nan":
            image[0, 0] = np.nan
        elif bad == "out_of_frame":
            image[0, 0] = -0.1
        elif bad == "bad_shape":
            image = np.zeros((20, 3))
        else:
            # Force an actual collapsed edge in both XY and existing Z.
            image[:] = image[0]
            assert first.spatial_joints is not None
            assert first.metric_reference_joints is not None
            first = replace(
                first,
                spatial_joints=first.spatial_joints * [1, 1, 0],
                metric_reference_joints=first.metric_reference_joints * [1, 1, 0],
            )
        hands = replace(hands, hands=[replace(first, image_joints=image), hands.hands[1]])
    old, new = build(hands, size=None), build(hands)
    assert not new.body["metadata"]["image_observations"]["layout"]["applied"]
    assert old.body["body"] == new.body["body"]
    assert old.left_hand == new.left_hand
    assert old.right_hand == new.right_hand


def test_observations_ignore_image_z_and_preserve_caller_metadata():
    hands = touching_hands()
    for hand in hands.hands:
        hand.image_joints[:, 2] = np.nan
    metadata = {"source": {"id": "frame_001"}}
    new = build(hands, metadata=metadata)
    observations = new.body["metadata"]["image_observations"]
    assert observations["layout"]["applied"]
    assert observations["hands"]["left"]["landmarks"][8]["x_px"] == pytest.approx(
        hands.hands[0].image_joints[8, 0] * 1000
    )
    assert observations["right_minus_left_wrist_px"]["x"] == pytest.approx(
        (hands.hands[1].image_joints[0, 0] - hands.hands[0].image_joints[0, 0]) * 1000
    )
    new.body["metadata"]["source"]["id"] = "edited"
    assert metadata["source"]["id"] == "frame_001"


def test_production_detector_passes_actual_decoded_image_size(tmp_path):
    class HandEstimator:
        def estimate(self, rgb_image):
            return touching_hands()

        def close(self):
            pass

    class PoseEstimator:
        def estimate(self, rgb_image):
            return no_pose()

        def close(self):
            pass

    image_path = tmp_path / "frame.png"
    assert cv2.imwrite(str(image_path), np.zeros((600, 1000, 3), dtype=np.uint8))
    detector = SignDetector(HandEstimator(), PoseEstimator())
    documents = detector.detect(image_path, sign_language="BSL", symbol="B")
    observations = documents.body["metadata"]["image_observations"]
    assert observations["image_width_px"] == 1000
    assert observations["image_height_px"] == 600
    assert observations["layout"]["applied"]


def test_visible_gap_is_preserved_without_forcing_contact():
    hands = touching_hands()
    image = hands.hands[1].image_joints.copy()
    image[:, 0] += 0.03
    hands = replace(hands, hands=[hands.hands[0], replace(hands.hands[1], image_joints=image)])
    new = build(hands)
    scale = new.body["metadata"]["image_observations"]["layout"]["scale_m_per_px"]
    gap = coords(new.right_hand)[8, :2] - coords(new.left_hand)[8, :2]
    np.testing.assert_allclose(gap, [-30 * scale, 0], atol=1e-12)


def test_detection_order_does_not_change_anatomical_hand_assignment():
    hands = touching_hands()
    assert build(hands) == build(replace(hands, hands=list(reversed(hands.hands))))
