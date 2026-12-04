import numpy as np
import pyvista as pv
from cv_experiment.schema3 import default_sign_skeleton
from schema3_viewer.renderer import SkeletonRenderer

from fingerspelling_asset_generator.scene_guide import SceneGuide


def test_reference_grid_survives_edits_without_camera_changes_or_actor_accumulation():
    plotter = pv.Plotter(off_screen=True)
    try:
        renderer = SkeletonRenderer(plotter)
        guide = SceneGuide(plotter)
        skeleton = default_sign_skeleton("BSL", "B")
        renderer.render(skeleton)
        camera = plotter.camera.copy()
        guide.update(skeleton)
        count = len(plotter.actors)
        assert plotter.camera.position == camera.position
        assert plotter.camera.focal_point == camera.focal_point
        assert not guide.grid_actor.pickable
        assert not guide.grid_actor.GetUseBounds()
        assert guide.axes.GetXAxisLabelText() == "+X"
        assert guide.axes.GetYAxisLabelText() == "+Y"
        assert guide.axes.GetZAxisLabelText() == "+Z"
        grid = guide.grid_actor
        coordinates = grid.mapper.dataset.points.copy()
        renderer.render(skeleton, reset_camera=False, preview=True)
        assert plotter.actors["editor-reference-grid"] is grid
        assert np.array_equal(grid.mapper.dataset.points, coordinates)
        assert plotter.camera.position == camera.position
        guide.update(skeleton)
        assert len(plotter.actors) == count
        assert renderer.clear()
        assert "editor-reference-grid" in plotter.actors
    finally:
        plotter.close()
