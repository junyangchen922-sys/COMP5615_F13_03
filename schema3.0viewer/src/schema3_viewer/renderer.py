"""PyVista rendering for immutable Schema 3.0 skeletons."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import cast
from uuid import uuid4

import numpy as np
import pyvista as pv

from cv_experiment.schema3 import (
    BODY_CONNECTIONS,
    BODY_ID_TO_FIELD,
    GEOMETRY_EPSILON_M,
    HAND_CONNECTIONS,
    Schema3Error,
    Schema3ErrorCode,
    Schema3Phase,
    SignSkeleton,
    Vec3,
)

from .camera import CameraPose, _measure_bounds, _midpoint, fit_camera

BODY_COLOR = "#3A86FF"
LEFT_HAND_COLOR = "#FF006E"
RIGHT_HAND_COLOR = "#FB5607"
BACKGROUND_COLOR = "#17212B"
_BODY_POINT_RADIUS_RATIO = 0.036
_HAND_POINT_RADIUS_RATIO = 0.020
_TUBE_RADIUS_RATIO = 0.012
_CAMERA_FOV_DEGREES = 30.0


@dataclass(frozen=True, slots=True)
class RenderStats:
    """Topology counts produced by one complete render."""

    point_count: int
    body_connection_count: int
    hand_connection_count: int
    wrist_bridge_count: int
    actor_count: int


class SkeletonRenderer:
    """Render complete immutable skeletons while owning only its named actors."""

    def __init__(
        self, plotter: pv.Plotter, *, palette: tuple[str, str, str] | None = None,
        selection_color: str = "yellow",
    ) -> None:
        self._plotter = plotter
        defaults = (BODY_COLOR, LEFT_HAND_COLOR, RIGHT_HAND_COLOR)
        self._colors: dict[str, str] = dict(zip(defaults, palette or defaults, strict=True))
        self._selection_color = selection_color
        set_background = getattr(plotter, "set_background", None)
        if callable(set_background):
            set_background(BACKGROUND_COLOR)
        self._actor_prefix = f"schema3-{uuid4().hex}"
        self._render_generation = 0
        self._owned_actors: list[pv.Actor] = []
        self._selection_actors: list[pv.Actor] = []
        self._selection_point: Vec3 | None = None
        self._skeleton: SignSkeleton | None = None
        self._skeleton_cleanup_incomplete = False
        self._cleanup_incomplete = False
        self._scene_preserved_after_failure = False

    @property
    def plotter(self) -> pv.Plotter:
        """Return the plotter used by the interactive UI."""
        return self._plotter

    @property
    def cleanup_incomplete(self) -> bool:
        """Whether live actors remain owned after the most recent cleanup."""
        return self._cleanup_incomplete

    @property
    def scene_preserved_after_failure(self) -> bool:
        """Whether the most recent render failed before replacing the old scene."""
        return self._scene_preserved_after_failure

    def render(
        self, skeleton: SignSkeleton, *, reset_camera: bool = True, preview: bool = False
    ) -> RenderStats:
        """Replace the scene; editor previews retain points but omit collapsed connectors."""
        if not isinstance(skeleton, SignSkeleton):
            raise TypeError("SkeletonRenderer.render requires a SignSkeleton")

        replacement_started = False
        self._scene_preserved_after_failure = False
        try:
            camera = self._plotter.camera.copy() if not reset_camera else None
            camera_position = self._plotter.camera_position if not reset_camera else None
            pose = (
                fit_camera(skeleton.all_points(), fov_degrees=_CAMERA_FOV_DEGREES)
                if reset_camera
                else None
            )
            actors, stats = _build_actor_meshes(skeleton, omit_collapsed_connections=preview)
            selection = self._selection_point
            replacement_started = True
            if not self.clear():
                raise _rendering_error(
                    "previous skeleton actors could not be removed",
                    RuntimeError("owned actor cleanup is incomplete"),
                )
            self._render_generation += 1
            for role, mesh, color in actors:
                self._add_owned_mesh(role, mesh, color)

            self._skeleton = skeleton
            self.show_selection(selection)
            if pose is not None:
                self._apply_camera(pose)
            else:
                assert camera_position is not None and camera is not None
                self._plotter.camera_position = camera_position
                self._plotter.camera.DeepCopy(camera)
                self._plotter.reset_camera_clipping_range()
                self._plotter.render()
            return stats
        except Schema3Error:
            self._scene_preserved_after_failure = not replacement_started
            if replacement_started:
                self.clear()
            raise
        except Exception as error:
            self._scene_preserved_after_failure = not replacement_started
            if replacement_started:
                self.clear()
            raise _rendering_error("skeleton could not be rendered", error) from error

    def clear(self) -> bool:
        """Remove owned actors, retaining live failures so cleanup can be retried."""
        self._selection_point = None
        self._skeleton = None
        self._owned_actors = self._remove_actors(self._owned_actors)
        self._skeleton_cleanup_incomplete = bool(self._owned_actors)
        self._selection_actors = self._remove_actors(self._selection_actors)
        self._cleanup_incomplete = bool(self._owned_actors or self._selection_actors)
        return not self._cleanup_incomplete

    def _remove_actors(self, actors: list[pv.Actor]) -> list[pv.Actor]:
        if self._plotter_is_closed():
            return []

        failed: list[pv.Actor] = []
        for actor in reversed(tuple(actors)):
            registered = self._registered_actors()
            if registered is not None and not _contains_actor(registered, actor):
                continue
            try:
                removed = self._plotter.renderer.remove_actor(
                    actor, reset_camera=False, render=False
                )
            except Exception:
                registered = self._registered_actors()
                if self._plotter_is_closed() or (
                    registered is not None and not _contains_actor(registered, actor)
                ):
                    continue
                failed.append(actor)
                continue
            registered = self._registered_actors()
            if self._plotter_is_closed() or (
                registered is not None and not _contains_actor(registered, actor)
            ):
                continue
            if registered is None and removed is True:
                continue
            failed.append(actor)

        return list(reversed(failed))

    def show_selection(self, point: Vec3 | None) -> None:
        """Replace the separately owned joint highlight, or remove it."""
        replacement_started = False
        try:
            mesh = None
            if point is not None:
                if self._skeleton is None:
                    raise ValueError("a skeleton must be rendered before selecting a joint")
                bounds = _measure_bounds(self._skeleton.all_points())
                ratio = (
                    _BODY_POINT_RADIUS_RATIO
                    if point in self._skeleton.body.points()
                    else _HAND_POINT_RADIUS_RATIO
                )
                radius = max(bounds.radius, GEOMETRY_EPSILON_M / 2.0) * ratio * 1.6
                mesh = _point_mesh((point,), radius)
            replacement_started = True
            self._selection_actors = self._remove_actors(self._selection_actors)
            self._cleanup_incomplete = self._skeleton_cleanup_incomplete or bool(
                self._selection_actors
            )
            if self._selection_actors:
                raise RuntimeError("selection actor cleanup is incomplete")
            self._selection_point = None
            if mesh is not None:
                self._add_owned_mesh(
                    f"selection-{uuid4().hex}", mesh, self._selection_color, self._selection_actors
                )
                self._selection_point = point
            self._plotter.render()
        except Exception as error:
            if replacement_started:
                self._selection_point = None
                self._selection_actors = self._remove_actors(self._selection_actors)
                self._cleanup_incomplete = self._skeleton_cleanup_incomplete or bool(
                    self._selection_actors
                )
            raise _rendering_error("joint selection could not be rendered", error) from error

    def fit(self, skeleton: SignSkeleton) -> None:
        """Restore the signer-facing camera for a complete skeleton."""
        if not isinstance(skeleton, SignSkeleton):
            raise TypeError("SkeletonRenderer.fit requires a SignSkeleton")
        try:
            pose = fit_camera(skeleton.all_points(), fov_degrees=_CAMERA_FOV_DEGREES)
            self._apply_camera(pose)
        except Schema3Error:
            raise
        except Exception as error:
            raise _rendering_error("skeleton camera could not be fitted", error) from error

    def _apply_camera(self, pose: CameraPose) -> None:
        self._plotter.camera.view_angle = _CAMERA_FOV_DEGREES
        self._plotter.camera_position = [
            pose.position,
            pose.target,
            pose.view_up,
        ]
        self._plotter.render()

    def _actor_name(self, role: str) -> str:
        return f"{self._actor_prefix}-{self._render_generation}-{role}"

    def _add_owned_mesh(
        self, role: str, mesh: pv.DataSet, color: str, owned: list[pv.Actor] | None = None
    ) -> None:
        if owned is None:
            owned = self._owned_actors
        actor_name = self._actor_name(role)
        registered_before = self._registered_actors()
        try:
            actor = self._plotter.add_mesh(
                mesh,
                color=self._colors.get(color, color),
                name=actor_name,
                smooth_shading=True,
                reset_camera=False,
                render=False,
            )
        except Exception:
            self._adopt_new_registered_actor(actor_name, registered_before, owned)
            raise
        if not _contains_actor(tuple(owned), actor):
            owned.append(actor)

    def _adopt_new_registered_actor(
        self, actor_name: str, before: tuple[pv.Actor, ...] | None, owned: list[pv.Actor]
    ) -> None:
        if before is None:
            return
        try:
            actor = self._plotter.actors.get(actor_name)
        except Exception:
            return
        if (
            actor is not None
            and not _contains_actor(before, actor)
            and not _contains_actor(tuple(owned), actor)
        ):
            owned.append(cast(pv.Actor, actor))

    def _registered_actors(self) -> tuple[pv.Actor, ...] | None:
        try:
            actors = self._plotter.actors.values()
        except Exception:
            return () if self._plotter_is_closed() else None
        return tuple(cast(pv.Actor, actor) for actor in actors)

    def _plotter_is_closed(self) -> bool:
        return bool(getattr(self._plotter, "_closed", False))

    def save_png(self, path: Path) -> None:
        """Write the current scene to a non-empty PNG file."""
        output = Path(path)
        if output.suffix.lower() != ".png":
            raise Schema3Error(
                phase=Schema3Phase.RENDER,
                code=Schema3ErrorCode.RENDERING_ERROR,
                message="render output must use the .png extension",
                file=str(output),
                field_path="output",
                expected=".png",
                actual=output.suffix,
            )
        temporary = output.with_name(f".{output.name}.{uuid4().hex}.tmp.png")
        try:
            self._plotter.screenshot(temporary)
            _verify_png(temporary)
            os.replace(temporary, output)
        except Exception as error:
            raise _rendering_error("PNG output could not be written", error, output) from error
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


def _build_actor_meshes(
    skeleton: SignSkeleton, *, omit_collapsed_connections: bool = False,
) -> tuple[list[tuple[str, pv.DataSet, str]], RenderStats]:
    all_points = skeleton.all_points()
    bounds = _measure_bounds(all_points)
    effective_radius = max(bounds.radius, GEOMETRY_EPSILON_M / 2.0)
    body_point_radius = effective_radius * _BODY_POINT_RADIUS_RATIO
    hand_point_radius = effective_radius * _HAND_POINT_RADIUS_RATIO
    tube_radius = effective_radius * _TUBE_RADIUS_RATIO
    if not all(
        math.isfinite(value) and value > 0.0
        for value in (body_point_radius, hand_point_radius, tube_radius)
    ):
        raise ValueError("derived point and tube geometry sizes must be finite and positive")
    actors: list[tuple[str, pv.DataSet, str]] = [
        (
            "body-points",
            _point_mesh(skeleton.body.points(), body_point_radius),
            BODY_COLOR,
        ),
        (
            "left-hand-points",
            _point_mesh(skeleton.left_hand.landmarks, hand_point_radius),
            LEFT_HAND_COLOR,
        ),
        (
            "right-hand-points",
            _point_mesh(skeleton.right_hand.landmarks, hand_point_radius),
            RIGHT_HAND_COLOR,
        ),
    ]

    body_points = {
        landmark_id: getattr(skeleton.body, field_name)
        for landmark_id, field_name in BODY_ID_TO_FIELD.items()
    }
    body_connection_count = 0
    for index, (start_id, end_id) in enumerate(BODY_CONNECTIONS):
        if omit_collapsed_connections and (
            _distance(body_points[start_id], body_points[end_id]) <= GEOMETRY_EPSILON_M
        ):
            continue
        actors.append(
            (
                f"body-connection-{index}",
                _connection_mesh(body_points[start_id], body_points[end_id], tube_radius),
                BODY_COLOR,
            )
        )
        body_connection_count += 1

    hand_connection_count = 0
    for side, points, color in (
        ("left", skeleton.left_hand.landmarks, LEFT_HAND_COLOR),
        ("right", skeleton.right_hand.landmarks, RIGHT_HAND_COLOR),
    ):
        for index, (start_id, end_id) in enumerate(HAND_CONNECTIONS):
            if omit_collapsed_connections and (
                _distance(points[start_id], points[end_id]) <= GEOMETRY_EPSILON_M
            ):
                continue
            actors.append(
                (
                    f"{side}-hand-connection-{index}",
                    _connection_mesh(points[start_id], points[end_id], tube_radius),
                    color,
                )
            )
            hand_connection_count += 1

    wrist_bridge_count = 0
    for side, body_wrist, hand_wrist, color in (
        (
            "left",
            skeleton.body.left_wrist,
            skeleton.left_hand.landmarks[0],
            LEFT_HAND_COLOR,
        ),
        (
            "right",
            skeleton.body.right_wrist,
            skeleton.right_hand.landmarks[0],
            RIGHT_HAND_COLOR,
        ),
    ):
        if _distance(body_wrist, hand_wrist) <= GEOMETRY_EPSILON_M:
            continue
        actors.append(
            (
                f"{side}-wrist-bridge",
                _connection_mesh(body_wrist, hand_wrist, tube_radius),
                color,
            )
        )
        wrist_bridge_count += 1

    return actors, RenderStats(
        point_count=len(all_points),
        body_connection_count=body_connection_count,
        hand_connection_count=hand_connection_count,
        wrist_bridge_count=wrist_bridge_count,
        actor_count=len(actors),
    )


def _point_mesh(points: tuple[Vec3, ...], radius: float) -> pv.DataSet:
    spheres: list[pv.PolyData] = []
    for point in points:
        sphere = pv.Sphere(
            radius=1.0,
            theta_resolution=12,
            phi_resolution=12,
        )
        sphere.points = np.asarray(sphere.points, dtype=np.float64) * radius + np.asarray(
            (point.x, point.y, point.z), dtype=np.float64
        )
        spheres.append(_require_finite_mesh(sphere))
    return _require_finite_mesh(cast(pv.PolyData, pv.merge(spheres)))


def _connection_mesh(start: Vec3, end: Vec3, radius: float) -> pv.DataSet:
    delta = np.asarray((end.x - start.x, end.y - start.y, end.z - start.z), dtype=np.float64)
    length = math.hypot(*delta)
    if not math.isfinite(length) or length <= 0.0:
        raise ValueError("derived connection length must be finite and positive")
    direction = delta / length
    cylinder = pv.Cylinder(
        center=(0.0, 0.0, 0.0),
        direction=direction,
        radius=1.0,
        height=1.0,
        resolution=8,
        capping=True,
    )
    unit_points = np.asarray(cylinder.points, dtype=np.float64)
    axial = unit_points @ direction
    radial = unit_points - np.outer(axial, direction)
    midpoint = np.asarray(
        (
            _midpoint(start.x, end.x),
            _midpoint(start.y, end.y),
            _midpoint(start.z, end.z),
        ),
        dtype=np.float64,
    )
    cylinder.points = radial * radius + np.outer(axial * length, direction) + midpoint
    return _require_finite_mesh(cylinder)


def _require_finite_mesh(mesh: pv.PolyData) -> pv.PolyData:
    if mesh.n_points == 0 or not np.isfinite(mesh.points).all():
        raise ValueError("derived VTK geometry points must be finite and nonempty")
    return mesh


def _distance(start: Vec3, end: Vec3) -> float:
    return math.dist((start.x, start.y, start.z), (end.x, end.y, end.z))


def _contains_actor(actors: tuple[pv.Actor, ...], target: object) -> bool:
    return any(actor is target for actor in actors)


def _verify_png(path: Path) -> None:
    if not path.is_file() or path.stat().st_size == 0:
        raise OSError("renderer did not create a non-empty PNG")
    if path.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
        raise OSError("renderer output is not a PNG file")


def _rendering_error(message: str, error: Exception, path: Path | None = None) -> Schema3Error:
    return Schema3Error(
        phase=Schema3Phase.RENDER,
        code=Schema3ErrorCode.RENDERING_ERROR,
        message=message,
        file=str(path) if path is not None else None,
        actual=str(error),
    )
