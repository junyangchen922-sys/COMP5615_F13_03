"""Studio view controls in schema coordinates; never transform pose or mesh data."""

import numpy as np


def front_camera(points, aspect=1.0):
    """Negative-Z photo/skeleton front; fit both viewport and square output.

    A yaw-invariant horizontal radius keeps both hands in frame during a full
    turn. This is framing only, not normalization of the underlying hand shape.
    """
    points = np.asarray(points, dtype=float)
    if points.ndim != 2 or points.shape[1] != 3 or not len(points):
        raise ValueError("A nonempty 3D mesh is required")
    if not np.isfinite(points).all() or not np.isfinite(aspect) or aspect <= 0:
        raise ValueError("Invalid mesh bounds or viewport aspect")
    center = (points.min(axis=0) + points.max(axis=0)) * 0.5
    relative = points - center
    horizontal = np.linalg.norm(relative[:, [0, 2]], axis=1).max()
    vertical = np.abs(relative[:, 1]).max()
    scale = 1.15 * max(vertical, horizontal / min(aspect, 1.0), 0.001)
    distance = max(np.linalg.norm(relative, axis=1).max() * 4, scale * 4)
    return {
        "position": (center + [0, 0, -distance]).tolist(),
        "focal_point": center.tolist(),
        "view_up": [0.0, 1.0, 0.0],
        "parallel_scale": float(scale),
        "projection": "orthographic",
        "canvas": [512, 512],
    }


def orbit_camera(camera, center, degrees, pitch_degrees=0):
    """Absolute yaw, preserving screen-space pan and wheel zoom.

    Re-express pan in the new viewing plane so an off-center, deliberately
    repositioned hand rotates in place instead of orbiting the old focal point.
    """
    center = np.asarray(center, dtype=float)
    focal = np.asarray(camera["focal_point"], dtype=float)
    offset = np.asarray(camera["position"], dtype=float) - focal
    distance = np.linalg.norm(offset)
    direction = -offset / distance
    right = np.cross(direction, camera["view_up"])
    right /= np.linalg.norm(right)
    up = np.cross(right, direction)
    pan = focal - center
    angle = np.deg2rad(float(degrees) % 360)
    pitch = np.deg2rad(float(pitch_degrees) % 360)
    new_offset = np.array(
        [np.sin(angle) * np.cos(pitch), np.sin(pitch), -np.cos(angle) * np.cos(pitch)]
    )
    new_up = np.array(
        [-np.sin(angle) * np.sin(pitch), np.cos(pitch), np.cos(angle) * np.sin(pitch)]
    )
    new_right = np.cross(-new_offset, new_up)
    new_focal = center + new_right * np.dot(pan, right) + new_up * np.dot(pan, up)
    return {
        **camera,
        "position": (new_focal + new_offset * distance).tolist(),
        "focal_point": new_focal.tolist(),
        "view_up": new_up.tolist(),
    }
