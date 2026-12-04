"""Schema 3.0 skeleton viewer."""

from .camera import CameraPose, fit_camera
from .renderer import RenderStats, SkeletonRenderer

__all__ = ["CameraPose", "RenderStats", "SkeletonRenderer", "fit_camera"]
