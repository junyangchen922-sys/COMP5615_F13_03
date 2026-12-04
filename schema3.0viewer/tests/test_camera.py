from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
from schema3_viewer.camera import fit_camera

from cv_experiment.schema3 import GEOMETRY_EPSILON_M, Vec3, load_sign_skeleton

FIXTURE = Path("schemas/schema3.0/fixtures/valid/ASL_A/body.json")


def test_camera_contains_all_fifty_points() -> None:
    skeleton = load_sign_skeleton(FIXTURE)

    pose = fit_camera(skeleton.all_points())

    points = np.asarray([(point.x, point.y, point.z) for point in skeleton.all_points()])
    expected_center = (points.min(axis=0) + points.max(axis=0)) / 2.0
    expected_radius = np.linalg.norm(points.max(axis=0) - points.min(axis=0)) / 2.0
    assert pose.target == pytest.approx(expected_center)
    assert pose.distance > expected_radius


def test_camera_uses_the_last_point_when_fitting_bounds() -> None:
    points = (Vec3(0.0, 0.0, 0.0),) * 49 + (Vec3(10.0, 4.0, 2.0),)

    pose = fit_camera(points)

    assert pose.target == pytest.approx((5.0, 2.0, 1.0))
    assert pose.position[0:2] == pytest.approx(pose.target[0:2])
    assert pose.position[2] < pose.target[2]


def test_camera_applies_fov_and_padding_deterministically() -> None:
    points = (Vec3(-1.0, 0.0, 0.0), Vec3(1.0, 0.0, 0.0))

    pose = fit_camera(points, fov_degrees=60.0, padding=2.0)

    assert pose.distance == pytest.approx(2.0 / math.tan(math.radians(30.0)))


def test_camera_keeps_same_sign_1e308_bounds_finite() -> None:
    points = (Vec3(9.0e307, 9.0e307, 9.0e307), Vec3(1.0e308, 1.0e308, 1.0e308))

    pose = fit_camera(points)

    assert pose.target == pytest.approx((9.5e307, 9.5e307, 9.5e307))
    assert all(math.isfinite(value) for value in (*pose.position, *pose.target, pose.distance))


def test_camera_rejects_an_unrepresentable_extreme_span() -> None:
    points = (Vec3(-1.0e308, 0.0, 0.0), Vec3(1.0e308, 0.0, 0.0))

    with pytest.raises(ValueError, match="representable as a finite positive float"):
        fit_camera(points)


def test_camera_preserves_finite_distance_when_left_product_overflows() -> None:
    radius = 1.5e308
    fov_degrees = 179.0
    points = (Vec3(-radius, 0.0, 0.0), Vec3(radius, 0.0, 0.0))

    pose = fit_camera(points, fov_degrees=fov_degrees)

    tan_half_fov = math.tan(math.radians(fov_degrees) / 2.0)
    expected = radius * (1.25 / tan_half_fov)
    assert math.isfinite(pose.distance)
    assert pose.distance == pytest.approx(expected)


def test_camera_preserves_accuracy_when_intermediate_factor_is_subnormal() -> None:
    radius = 1.0e308
    points = (Vec3(-radius, 0.0, 0.0), Vec3(radius, 0.0, 0.0))

    pose = fit_camera(points, fov_degrees=179.0, padding=5.0e-322)

    assert pose.distance == pytest.approx(4.3547620269245186e-16, rel=1.0e-15, abs=0.0)


def test_camera_preserves_finite_distance_for_subnormal_positive_fov() -> None:
    points = (Vec3(0.0, 0.0, 0.0),) * 50
    fov_degrees = 1.0e-310

    pose = fit_camera(points, fov_degrees=fov_degrees)

    tan_half_fov = math.tan(math.radians(fov_degrees) / 2.0)
    expected = GEOMETRY_EPSILON_M * 1.25 / tan_half_fov
    assert math.isfinite(pose.distance)
    assert pose.distance == pytest.approx(expected)


def test_camera_rejects_fov_when_tangent_underflows_to_zero() -> None:
    points = (Vec3(0.0, 0.0, 0.0),) * 50

    with pytest.raises(ValueError, match="half-FOV radians must be finite and positive"):
        fit_camera(points, fov_degrees=1.0e-323)


def test_camera_has_deterministic_non_degenerate_fallback() -> None:
    points = (Vec3(1.0, 2.0, 3.0),) * 50

    first = fit_camera(points)
    second = fit_camera(points)

    assert first == second
    assert first.target == (1.0, 2.0, 3.0)
    assert math.isfinite(first.distance)
    assert first.distance > 0.0
    assert first.position[2] < first.target[2]
