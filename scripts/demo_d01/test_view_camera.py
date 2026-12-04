"""Camera regressions: translated geometry, pan/orbit separation and no pose edits."""

import numpy as np
import pytest

from scripts.demo_d01.view_camera import front_camera, orbit_camera


def projection(points, camera):
    d = np.array(camera["focal_point"]) - camera["position"]
    d /= np.linalg.norm(d)
    right = np.cross(d, camera["view_up"])
    right /= np.linalg.norm(right)
    up = np.cross(right, d)
    return (points - camera["focal_point"]) @ np.array([right, up]).T


@pytest.mark.parametrize("aspect", [0.45, 1.0, 1.8])
def test_off_origin_mesh_centered_and_fits_all_yaw_angles(aspect):
    points = np.array([[x, y, z] for x in [8, 8.4] for y in [-3, -2.8] for z in [11, 11.12]])
    before = points.copy()
    camera = front_camera(points, aspect)
    np.testing.assert_allclose(camera["focal_point"], [8.2, -2.9, 11.06])
    assert camera["position"][2] < camera["focal_point"][2]
    for angle in range(0, 361, 15):
        turned = orbit_camera(camera, camera["focal_point"], angle)
        xy = projection(points, turned)
        scale = camera["parallel_scale"]
        assert np.abs(xy[:, 0]).max() < scale * min(aspect, 1)
        assert np.abs(xy[:, 1]).max() < scale
    np.testing.assert_array_equal(points, before)
    shifted = front_camera(points + [1, 2, 3], aspect)
    np.testing.assert_allclose(shifted["focal_point"], np.array(camera["focal_point"]) + [1, 2, 3])
    assert shifted["parallel_scale"] == pytest.approx(camera["parallel_scale"])


def test_rotation_preserves_screen_pan_zoom_and_full_turn():
    points = np.array([[-0.1, 0, -0.02], [0.1, 0.3, 0.02]])
    home = front_camera(points)
    panned = {
        **home,
        "focal_point": (np.array(home["focal_point"]) + [0.03, 0.04, 0]).tolist(),
        "position": (np.array(home["position"]) + [0.03, 0.04, 0]).tolist(),
        "parallel_scale": home["parallel_scale"] * 0.7,
    }
    center = np.array([home["focal_point"]])
    screen_before = projection(center, panned)
    current = panned
    for angle in [90, 180, 270, 360, 0]:
        current = orbit_camera(current, home["focal_point"], angle)
        np.testing.assert_allclose(projection(center, current), screen_before, atol=1e-12)
        assert current["parallel_scale"] == panned["parallel_scale"]
    np.testing.assert_allclose(current["position"], panned["position"], atol=1e-12)


def test_invalid_mesh_does_not_produce_camera():
    for points in [[], [[np.nan, 0, 0]], [[1, 2]]]:
        with pytest.raises(ValueError):
            front_camera(points)


@pytest.mark.parametrize("yaw", [0, 47, 180, 359])
def test_pitch_poles_and_full_turn_preserve_pan_without_singular_camera(yaw):
    home = front_camera(np.array([[-0.1, 0, -0.02], [0.1, 0.3, 0.02]]))
    center = np.array([home["focal_point"]])
    current = orbit_camera(home, home["focal_point"], yaw)
    offset = np.array([0.02, 0.03, 0])
    current["focal_point"] = (np.array(current["focal_point"]) + offset).tolist()
    current["position"] = (np.array(current["position"]) + offset).tolist()
    screen = projection(center, current)
    for pitch in [0, 45, 90, 135, 180, 270, 360]:
        current = orbit_camera(current, home["focal_point"], yaw, pitch)
        np.testing.assert_allclose(projection(center, current), screen, atol=1e-10)
        direction = np.array(current["position"]) - current["focal_point"]
        assert abs(np.dot(direction, current["view_up"])) < 1e-10
        assert np.isfinite(direction).all()
