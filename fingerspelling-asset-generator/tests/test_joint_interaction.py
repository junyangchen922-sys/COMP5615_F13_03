from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest
import pyvista as pv
from cv_experiment.schema3 import Vec3

from fingerspelling_asset_generator.joint_editor import JointComponent, JointRef
from fingerspelling_asset_generator.joint_interaction import (
    DisplayPoint,
    DisplayProjector,
    nearest_joint,
)

BODY_WRIST = JointRef(JointComponent.BODY, 15)
HAND_WRIST = JointRef(JointComponent.LEFT_HAND, 0)


def test_nearest_joint_uses_twelve_pixels_and_stable_joint_order() -> None:
    projected = {
        HAND_WRIST: DisplayPoint(100, 100, 0.1),
        BODY_WRIST: DisplayPoint(100, 100, 0.9),
    }
    assert nearest_joint(projected, 107, 104) == BODY_WRIST
    assert nearest_joint(projected, 112, 100) == BODY_WRIST
    assert nearest_joint(projected, 112.001, 100) is None
    assert nearest_joint(projected, 120, 100) is None
    assert nearest_joint(projected, 107, 104, threshold_px=5) is None
    assert nearest_joint({}, 100, 100) is None


def test_nearest_joint_prefers_closer_joint_over_stable_order() -> None:
    projected = {BODY_WRIST: DisplayPoint(95, 100, 0.1), HAND_WRIST: DisplayPoint(101, 100, 0.9)}
    assert nearest_joint(projected, 100, 100) == HAND_WRIST


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
@pytest.mark.parametrize("axis", range(3))
def test_nearest_joint_skips_nonfinite_projected_points(bad: float, axis: int) -> None:
    values = [100, 100, 0.5]
    values[axis] = bad
    projected = {BODY_WRIST: DisplayPoint(*values), HAND_WRIST: DisplayPoint(101, 100, 0.5)}
    assert nearest_joint(projected, 100, 100) == HAND_WRIST


@pytest.mark.parametrize("parallel", [False, True])
def test_real_vtk_world_display_world_round_trip(parallel: bool) -> None:
    plotter = pv.Plotter(off_screen=True, window_size=[640, 480])
    try:
        plotter.camera_position = [(2, 3, -4), (0, 0, 0), (0, 1, 0)]
        plotter.camera.parallel_projection = parallel
        projector = DisplayProjector(plotter.renderer)
        display = projector.world_to_display(Vec3(0.2, 1.1, -0.4))
        restored = projector.display_to_world(display.x, display.y, display.depth)
        assert (restored.x, restored.y, restored.z) == pytest.approx((0.2, 1.1, -0.4))
    finally:
        plotter.close()


def _projection_output(*, world=(2.0, 4.0, 6.0, 2.0), display=(10.0, 20.0, 0.5)):
    # Inject invalid VTK results that real finite geometry cannot reliably generate.
    return cast(
        pv.Renderer,
        SimpleNamespace(
            SetWorldPoint=lambda *_args: None,
            WorldToDisplay=lambda: None,
            GetDisplayPoint=lambda: display,
            SetDisplayPoint=lambda *_args: None,
            DisplayToWorld=lambda: None,
            GetWorldPoint=lambda: world,
        ),
    )


def test_display_to_world_normalizes_homogeneous_coordinates() -> None:
    result = DisplayProjector(_projection_output()).display_to_world(10, 20, 0.5)
    assert result == Vec3(1, 2, 3)


@pytest.mark.parametrize(
    "world",
    [
        (1, 2, 3, 0),
        (float("nan"), 2, 3, 1),
        (1, float("inf"), 3, 1),
        (1, 2, -float("inf"), 1),
        (1, 2, 3, float("nan")),
        (1, 2, 3, float("inf")),
        (1e308, 2, 3, 1e-308),
    ],
)
def test_display_to_world_rejects_invalid_homogeneous_results(world) -> None:
    with pytest.raises(ValueError):
        DisplayProjector(_projection_output(world=world)).display_to_world(10, 20, 0.5)


@pytest.mark.parametrize(
    "display",
    [
        (float("nan"), 20, 0.5),
        (10, float("inf"), 0.5),
        (10, 20, -float("inf")),
    ],
)
def test_world_to_display_rejects_nonfinite_projection(display) -> None:
    with pytest.raises(ValueError):
        DisplayProjector(_projection_output(display=display)).world_to_display(Vec3(1, 2, 3))


@pytest.mark.parametrize(
    "values", [(float("nan"), 2, 3), (1, float("inf"), 3), (1, 2, -float("inf"))]
)
def test_projector_rejects_nonfinite_inputs(values) -> None:
    projector = DisplayProjector(_projection_output())
    with pytest.raises(ValueError):
        projector.world_to_display(Vec3(*values))
    with pytest.raises(ValueError):
        projector.display_to_world(*values)


@pytest.mark.parametrize(
    "x,y,threshold",
    [(float("nan"), 1, 12), (1, float("inf"), 12), (1, 1, -1), (1, 1, float("inf"))],
)
def test_nearest_joint_rejects_invalid_search(x, y, threshold) -> None:
    with pytest.raises(ValueError):
        nearest_joint({}, x, y, threshold_px=threshold)
