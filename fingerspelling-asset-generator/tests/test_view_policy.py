from __future__ import annotations

import math

import pytest

from fingerspelling_asset_generator.svg_asset import CameraSnapshot
from fingerspelling_asset_generator.view_policy import (
    ViewPolicyError,
    camera_quaternion,
    quaternion_distance_deg,
    resolve_view,
)


def _camera(
    direction: tuple[float, float, float] = (0.0, 0.0, 1.0),
    view_up: tuple[float, float, float] = (0.0, 1.0, 0.0),
) -> CameraSnapshot:
    return CameraSnapshot(
        position=(0.0, 0.0, -3.0),
        focal_point=(0.0, 0.0, 0.0),
        view_up=view_up,
        direction=direction,
    )


def test_free_preview_preserves_arbitrary_camera() -> None:
    camera = _camera((1.0, 0.3, 0.2))

    result = resolve_view(camera, "free-preview")

    assert result.exported is camera
    assert result.view_profile is None
    assert result.snapped is False
    assert result.formal_export_allowed is False


def test_approved_policy_snaps_to_nearest_deterministic_preset() -> None:
    yaw = math.radians(31.0)
    camera = _camera((math.sin(yaw), 0.0, math.cos(yaw)))

    result = resolve_view(camera, "approved-presets")

    assert result.view_profile == "three-quarter-right"
    assert result.exported.direction == pytest.approx(
        (0.573576436351046, 0.0, 0.819152044288992)
    )
    assert result.angular_difference_deg == pytest.approx(4.0)
    assert result.snapped is True
    assert result.formal_export_allowed is True


def test_exact_preset_is_not_marked_as_snapped() -> None:
    result = resolve_view(_camera(), "approved-presets")

    assert result.view_profile == "front"
    assert result.angular_difference_deg == pytest.approx(0.0)
    assert result.snapped is False


def test_approved_policy_rejects_extreme_back_view() -> None:
    with pytest.raises(ViewPolicyError, match="too far"):
        resolve_view(_camera((0.0, 0.0, -1.0)), "approved-presets")


def test_free_export_requires_explicit_feature_flag() -> None:
    with pytest.raises(ViewPolicyError, match="disabled"):
        resolve_view(_camera((1.0, 0.0, 0.0)), "free-export")

    result = resolve_view(
        _camera((1.0, 0.0, 0.0)),
        "free-export",
        allow_free_export=True,
    )
    assert result.view_profile == "free"
    assert result.formal_export_allowed is True


def test_orientation_distance_accounts_for_roll() -> None:
    upright = camera_quaternion((0.0, 0.0, 1.0), (0.0, 1.0, 0.0))
    rolled = camera_quaternion((0.0, 0.0, 1.0), (1.0, 0.0, 0.0))

    assert quaternion_distance_deg(upright, rolled) == pytest.approx(90.0)


@pytest.mark.parametrize(
    ("direction", "view_up"),
    [
        ((0.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
        ((0.0, 0.0, 1.0), (0.0, 0.0, 2.0)),
        ((float("nan"), 0.0, 1.0), (0.0, 1.0, 0.0)),
    ],
)
def test_rejects_degenerate_camera(direction, view_up) -> None:
    with pytest.raises(ViewPolicyError, match="camera"):
        resolve_view(_camera(direction, view_up), "approved-presets")
