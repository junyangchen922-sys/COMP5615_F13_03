"""World-space reference floor and camera-linked orientation for the desktop editor."""

from __future__ import annotations

import math

import numpy as np
import pyvista as pv
from cv_experiment.schema3 import SignSkeleton

from .theme import COLORS


class SceneGuide:
    """Reference actors are separate from skeleton actors and cannot be picked."""

    def __init__(self, plotter: pv.Plotter) -> None:
        self.plotter = plotter
        plotter.renderer.set_background(COLORS["scene_bottom"], top=COLORS["scene_top"])
        self.axes = plotter.renderer.add_axes(
            interactive=False, color=COLORS["text"],
            x_color=COLORS["axis_x"], y_color=COLORS["axis_y"], z_color=COLORS["axis_z"],
            xlabel="+X", ylabel="+Y", zlabel="+Z",
            viewport=(0.01, 0.01, 0.24, 0.24),
            line_width=2, cone_radius=0.25, label_size=(0.28, 0.14),
        )
        self.update(None)
        plotter.camera_position = [(1.6, 1.1, -2.8), (0, 0.15, 0), (0, 1, 0)]

    def update(self, skeleton: SignSkeleton | None) -> None:
        """Fit the reference floor on new samples only, keeping it still during edits."""
        points = np.array([(p.x, p.y, p.z) for p in skeleton.all_points()]) if (
            skeleton is not None
        ) else np.array([(-0.5, 0.0, -0.3), (0.5, 0.8, 0.3)])
        low, high = points.min(axis=0), points.max(axis=0)
        span = max(float((high - low).max()), 0.1)
        # A 1/2/5 metric interval, anchored to world coordinates rather than the camera.
        rough_step = span / 10
        base = 10 ** math.floor(math.log10(rough_step))
        self.grid_step = next(n * base for n in (1, 2, 5, 10) if n * base >= rough_step)
        step = self.grid_step
        center = (low + high) / 2
        floor_y = math.floor((low[1] - span * 0.12) / step) * step
        extent = math.ceil(span / step)
        cx, cz = (round(center[i] / step) * step for i in (0, 2))
        coords = np.arange(-extent, extent + 1) * step
        vertices = []
        for offset in coords:
            vertices.extend([
                (cx + offset, floor_y, cz + coords[0]),
                (cx + offset, floor_y, cz + coords[-1]),
                (cx + coords[0], floor_y, cz + offset),
                (cx + coords[-1], floor_y, cz + offset),
            ])
        grid = pv.PolyData()
        grid.points = np.array(vertices)
        grid.lines = np.array([(2, i, i + 1) for i in range(0, len(vertices), 2)])
        self.grid_actor = self.plotter.add_mesh(
            grid, color=COLORS["grid"], line_width=1, opacity=0.55,
            lighting=False, pickable=False, reset_camera=False, render=False,
            name="editor-reference-grid",
        )
        # Reference geometry must never participate in skeleton camera fitting.
        self.grid_actor.SetUseBounds(False)
        self.plotter.add_text(
            f"WORLD SPACE  /  grid {step:g} m", position="upper_left",
            font_size=9, color=COLORS["muted"], font="arial", shadow=False,
            name="editor-grid-caption", render=False,
        )
        self.plotter.render()
