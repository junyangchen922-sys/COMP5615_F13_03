"""Contact preservation without collapsing separated or occluded hands."""

from copy import deepcopy

import numpy as np

from scripts.demo_d01.contact_alignment import preserve_contact


def fixture():
    targets, hands, meshes = {}, [], {}
    for i, side in enumerate(("left", "right")):
        p = np.zeros((21, 3))
        p[:, 0] = (-1 if i == 0 else 1) * 0.05
        p[1:, 1] = 0.05
        p[8] = [-0.001 if i == 0 else 0.001, 0.09, 0]
        targets[side] = p.copy()
        p[:, 0] += -0.015 if i == 0 else 0.015
        hands.append({"side": side, "scene_points": p.tolist(), "layout_z": 0.,
                      "common": {"translation_pixels": [0., 0.]}, "x": [1, 2, 3]})
        meshes[f"points_{i}"] = p.copy()
        meshes[f"vertices_{i}"] = p.copy() + [0, 0, 0.001]
        meshes[f"raw_vertices_{i}"] = p.copy()
    return hands, meshes, targets


def test_preserve_contact_and_rigid_mesh_geometry():
    hands, meshes, targets = fixture()
    original = deepcopy(meshes)
    report = preserve_contact(hands, meshes, targets, 1000.)
    assert report["status"].startswith("preserved")
    assert abs(report["after_distance_m"] - .002) < 1e-12
    for i, hand in enumerate(hands):
        np.testing.assert_allclose(meshes[f"points_{i}"], targets[hand["side"]], atol=1e-12)
        np.testing.assert_allclose(np.diff(meshes[f"vertices_{i}"], axis=0),
                                   np.diff(original[f"vertices_{i}"], axis=0), atol=1e-12)
        np.testing.assert_array_equal(meshes[f"raw_vertices_{i}"], original[f"raw_vertices_{i}"])
        assert hand["x"] == [1, 2, 3]
        # Both mirror conventions must persist the same world correction.
        np.testing.assert_allclose(hand["common"]["translation_pixels"], [15, 0])
    before = deepcopy(meshes)
    preserve_contact(hands, meshes, targets, 1000.)
    for key in meshes:
        np.testing.assert_allclose(meshes[key], before[key], atol=1e-12)


def test_xy_overlap_with_separate_depth_does_not_infer_contact():
    hands, meshes, targets = fixture()
    targets["right"][:, 2] += .04
    before = deepcopy(meshes)
    report = preserve_contact(hands, meshes, targets, 1000.)
    assert report["status"] == "no confident editor contact"
    for key in meshes:
        np.testing.assert_array_equal(meshes[key], before[key])


def test_large_correction_is_rejected_without_mutation():
    hands, meshes, targets = fixture()
    meshes["points_1"][:, 0] += .2
    before = deepcopy(meshes)
    report = preserve_contact(hands, meshes, targets, 1000.)
    assert report["status"].startswith("rejected")
    for key in meshes:
        np.testing.assert_array_equal(meshes[key], before[key])


def test_single_hand_is_unchanged():
    hands, meshes, targets = fixture()
    before = deepcopy(meshes)
    report = preserve_contact(hands[:1], meshes, targets, 1000.)
    assert report["status"] == "no confident editor contact"
    for key in meshes:
        np.testing.assert_array_equal(meshes[key], before[key])
