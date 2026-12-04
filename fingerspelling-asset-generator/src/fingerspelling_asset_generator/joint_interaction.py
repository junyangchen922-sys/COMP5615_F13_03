"""VTK display conversion and deterministic pixel-distance joint picking.

Display coordinates use VTK's bottom-left origin and physical pixels. UI callers
convert widget coordinates before using these helpers.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import hypot, isfinite

from cv_experiment.schema3 import Vec3
from vtkmodules.vtkRenderingCore import vtkRenderer

from .joint_editor import ALL_JOINTS, JointRef


@dataclass(frozen=True, slots=True)
class DisplayPoint:
    """Projected pixel position and VTK display depth."""

    x: float
    y: float
    depth: float


class DisplayProjector:
    """Convert using the active VTK renderer's current camera and viewport."""

    def __init__(self, renderer: vtkRenderer) -> None:
        self._renderer = renderer

    def world_to_display(self, point: Vec3) -> DisplayPoint:
        """Project a finite world point into VTK display coordinates."""
        _require_finite(point.x, point.y, point.z)
        self._renderer.SetWorldPoint(point.x, point.y, point.z, 1.0)
        self._renderer.WorldToDisplay()
        x, y, depth = self._renderer.GetDisplayPoint()
        _require_finite(x, y, depth)
        return DisplayPoint(x, y, depth)

    def display_to_world(self, x: float, y: float, depth: float) -> Vec3:
        """Unproject at fixed depth, normalizing the homogeneous world point."""
        _require_finite(x, y, depth)
        self._renderer.SetDisplayPoint(x, y, depth)
        self._renderer.DisplayToWorld()
        wx, wy, wz, w = self._renderer.GetWorldPoint()
        _require_finite(wx, wy, wz, w)
        if w == 0.0:
            raise ValueError("homogeneous world coordinate w must be nonzero")
        normalized = (wx / w, wy / w, wz / w)
        _require_finite(*normalized)
        return Vec3(*normalized)


def nearest_joint(
    projected: Mapping[JointRef, DisplayPoint],
    x: float,
    y: float,
    *,
    threshold_px: float = 12.0,
) -> JointRef | None:
    """Pick the nearest finite projection; resolve ties in ALL_JOINTS order."""
    _require_finite(x, y, threshold_px)
    if threshold_px < 0.0:
        raise ValueError("pixel threshold must be nonnegative")
    nearest = None
    nearest_distance = float("inf")
    for ref in ALL_JOINTS:
        point = projected.get(ref)
        if point is None or not all(isfinite(v) for v in (point.x, point.y, point.depth)):
            continue
        distance = hypot(point.x - x, point.y - y)
        if distance <= threshold_px and distance < nearest_distance:
            nearest = ref
            nearest_distance = distance
    return nearest


def _require_finite(*values: float) -> None:
    if not all(isfinite(value) for value in values):
        raise ValueError("projection coordinates must be finite")
