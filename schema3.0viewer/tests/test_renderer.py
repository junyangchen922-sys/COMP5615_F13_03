from __future__ import annotations

import math
import os
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest
import pyvista as pv
import schema3_viewer.renderer as renderer_module
from schema3_viewer.app import ViewerApp
from schema3_viewer.renderer import SkeletonRenderer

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
    default_sign_skeleton,
    load_sign_skeleton,
)
from tests.schema3.factories import make_body_document, make_hand_document, write_sample

FIXTURE = Path("schemas/schema3.0/fixtures/valid/ASL_A/body.json")


def test_refresh_preserves_camera_pose_projection_and_zoom() -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        renderer = SkeletonRenderer(plotter)
        skeleton = default_sign_skeleton("ASL", "A")
        renderer.render(skeleton)
        plotter.camera_position = [(2, 3, 4), (0.1, 0.2, 0.3), (0, 1, 0)]
        plotter.camera.view_angle = 17
        plotter.camera.parallel_projection = True
        plotter.camera.parallel_scale = 3.7
        plotter.camera.clipping_range = (0.2, 42)
        before = plotter.camera.copy()
        changed = replace(skeleton, body=replace(skeleton.body, left_elbow=Vec3(2, 1, 0)))

        renderer.render(changed, reset_camera=False)

        before.clipping_range = plotter.camera.clipping_range
        assert plotter.camera == before
        assert any(
            np.linalg.norm(cast(pv.Actor, actor).mapper.dataset.points - (2, 1, 0), axis=1).min()
            < 0.1
            for name, actor in plotter.actors.items()
            if name.endswith("body-points")
        )
    finally:
        plotter.close()


def test_wrist_depth_refresh_expands_clipping_to_keep_hand_visible() -> None:
    plotter = pv.Plotter(off_screen=True, window_size=[640, 480])
    try:
        renderer = SkeletonRenderer(plotter)
        skeleton = default_sign_skeleton("ASL", "A")
        renderer.render(skeleton)
        camera = plotter.camera.copy()
        direction = camera.direction

        def shift(point: Vec3) -> Vec3:
            return Vec3(*(v + 0.5 * d for v, d in zip(
                (point.x, point.y, point.z), direction, strict=True
            )))

        changed = replace(
            skeleton,
            body=replace(skeleton.body, left_wrist=shift(skeleton.body.left_wrist)),
            left_hand=replace(
                skeleton.left_hand, landmarks=tuple(map(shift, skeleton.left_hand.landmarks))
            ),
        )
        renderer.render(changed, reset_camera=False)

        for point in changed.left_hand.landmarks:
            plotter.renderer.SetWorldPoint(point.x, point.y, point.z, 1)
            plotter.renderer.WorldToDisplay()
            x, y, depth = plotter.renderer.GetDisplayPoint()
            assert 0 < x < 640 and 0 < y < 480
            assert 0 < depth < 1, "edited hand must remain inside the camera clipping planes"
        pixels = plotter.screenshot(return_img=True)
        assert pixels is not None
        # Pink is the left-hand actor color, distinct from body and background.
        pink = (pixels[:, :, 0] > 100) & (pixels[:, :, 1] < 45) & (pixels[:, :, 2] > 40)
        assert pink.any(), "edited left hand must contribute visible pixels"
        camera.clipping_range = plotter.camera.clipping_range
        assert plotter.camera == camera
    finally:
        plotter.close()


@pytest.mark.parametrize("gap", [0.0, GEOMETRY_EPSILON_M / 2])
def test_editor_preview_keeps_all_points_and_omits_collapsed_connectors(gap: float) -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        renderer = SkeletonRenderer(plotter)
        skeleton = default_sign_skeleton("ASL", "A")
        renderer.render(skeleton)
        points = list(skeleton.left_hand.landmarks)
        points[8] = replace(points[7], x=points[7].x + gap)
        changed = replace(
            skeleton,
            body=replace(skeleton.body, left_elbow=skeleton.body.left_shoulder),
            left_hand=replace(skeleton.left_hand, landmarks=tuple(points)),
        )

        stats = renderer.render(changed, reset_camera=False, preview=True)

        assert stats.point_count == 50
        assert stats.body_connection_count == len(BODY_CONNECTIONS) - 1
        assert stats.hand_connection_count == 2 * len(HAND_CONNECTIONS) - 1
        assert stats.actor_count == len(plotter.actors)
        for role, landmarks in (
            ("body", changed.body.points()),
            ("left-hand", changed.left_hand.landmarks),
            ("right-hand", changed.right_hand.landmarks),
        ):
            actor = cast(pv.Actor, next(
                actor for name, actor in plotter.actors.items()
                if name.endswith(f"{role}-points")
            ))
            for point in landmarks:
                distances = np.linalg.norm(
                    actor.mapper.dataset.points - (point.x, point.y, point.z), axis=1
                )
                assert distances.min() < 0.02
        if gap == 0:
            with pytest.raises(Schema3Error):
                renderer.render(changed, reset_camera=False)
            assert renderer.scene_preserved_after_failure
    finally:
        plotter.close()


def test_selection_replaces_refreshes_and_clears_independently() -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        renderer = SkeletonRenderer(plotter)
        skeleton = default_sign_skeleton("ASL", "A")
        renderer.render(skeleton)
        skeleton_actors = dict(plotter.actors)
        before = plotter.camera.copy()
        renderer.show_selection(skeleton.body.left_elbow)
        assert len(plotter.actors) == len(skeleton_actors) + 1
        highlight = cast(pv.Actor, next(
            a for a in plotter.actors.values() if a not in skeleton_actors.values()
        ))
        assert highlight.prop.color.hex_rgb == "#ffff00"
        assert highlight.mapper.dataset.center == pytest.approx(
            (skeleton.body.left_elbow.x, skeleton.body.left_elbow.y, skeleton.body.left_elbow.z)
        )
        renderer.show_selection(skeleton.body.right_elbow)
        assert len(plotter.actors) == len(skeleton_actors) + 1
        assert all(plotter.actors[name] is actor for name, actor in skeleton_actors.items())
        renderer.render(skeleton, reset_camera=False)
        assert len(plotter.actors) == len(skeleton_actors) + 1
        assert plotter.camera == before
        renderer.show_selection(None)
        assert len(plotter.actors) == len(skeleton_actors)
        renderer.show_selection(skeleton.body.left_elbow)
        renderer.clear()
        assert not plotter.actors
    finally:
        plotter.close()


def test_selection_preserves_foreign_replacement_of_its_name() -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        renderer = SkeletonRenderer(plotter)
        skeleton = default_sign_skeleton("ASL", "A")
        renderer.render(skeleton)
        original_names = set(plotter.actors)
        renderer.show_selection(skeleton.body.left_elbow)
        selection_name = (set(plotter.actors) - original_names).pop()
        foreign = plotter.add_mesh(pv.Cube(), name=selection_name)

        renderer.show_selection(skeleton.body.right_elbow)

        assert plotter.actors[selection_name] is foreign
        renderer.clear()
        assert plotter.actors == {selection_name: foreign}
    finally:
        plotter.close()


def test_actor_meshes_use_smaller_hand_landmarks_than_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    radii: list[float] = []
    original_point_mesh = renderer_module._point_mesh

    def capture_point_radius(points: tuple[Vec3, ...], radius: float) -> pv.DataSet:
        radii.append(radius)
        return original_point_mesh(points, radius)

    monkeypatch.setattr(renderer_module, "_point_mesh", capture_point_radius)

    renderer_module._build_actor_meshes(default_sign_skeleton("ASL", "A"))

    body_radius, left_hand_radius, right_hand_radius = radii[:3]
    assert left_hand_radius == pytest.approx(right_hand_radius)
    assert left_hand_radius < body_radius


def test_renderer_sets_a_dark_high_contrast_background() -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        SkeletonRenderer(plotter)

        assert plotter.background_color.hex_rgb == "#17212b"
    finally:
        plotter.close()


def _with_wrist_gap(skeleton: SignSkeleton, gap: float) -> SignSkeleton:
    body = replace(
        skeleton.body,
        left_wrist=Vec3(0.0, 0.0, 0.0),
        right_wrist=Vec3(0.0, 0.0, 0.0),
    )
    left_hand = replace(
        skeleton.left_hand,
        landmarks=(Vec3(-gap, 0.0, 0.0),) + skeleton.left_hand.landmarks[1:],
    )
    right_hand = replace(
        skeleton.right_hand,
        landmarks=(Vec3(gap, 0.0, 0.0),) + skeleton.right_hand.landmarks[1:],
    )
    return replace(skeleton, body=body, left_hand=left_hand, right_hand=right_hand)


def _with_large_same_sign_coordinates(skeleton: SignSkeleton) -> SignSkeleton:
    def transform(point: Vec3) -> Vec3:
        return Vec3(
            9.5e307 + point.x * 1.0e307,
            point.y * 1.0e307,
            point.z * 1.0e307,
        )

    body = replace(
        skeleton.body,
        **{
            field_name: transform(getattr(skeleton.body, field_name))
            for field_name in BODY_ID_TO_FIELD.values()
        },
    )
    return replace(
        skeleton,
        body=body,
        left_hand=replace(
            skeleton.left_hand,
            landmarks=tuple(transform(point) for point in skeleton.left_hand.landmarks),
        ),
        right_hand=replace(
            skeleton.right_hand,
            landmarks=tuple(transform(point) for point in skeleton.right_hand.landmarks),
        ),
    )


def _with_extreme_span(skeleton: SignSkeleton) -> SignSkeleton:
    return replace(
        skeleton,
        body=replace(
            skeleton.body,
            left_shoulder=Vec3(-1.0e308, skeleton.body.left_shoulder.y, 0.0),
            right_shoulder=Vec3(1.0e308, skeleton.body.right_shoulder.y, 0.0),
        ),
    )


def test_renderer_skips_zero_length_wrist_bridges(tmp_path: Path) -> None:
    plotter = pv.Plotter(off_screen=True, window_size=[320, 240])
    try:
        renderer = SkeletonRenderer(plotter)

        stats = renderer.render(load_sign_skeleton(FIXTURE))

        assert stats.point_count == 50
        assert stats.wrist_bridge_count == 0
        output = tmp_path / "preview.png"
        renderer.save_png(output)
        assert output.stat().st_size > 0
    finally:
        plotter.close()


def test_loader_rejects_zero_standard_edge_before_real_renderer(
    tmp_path: Path,
) -> None:
    body = cast(dict[str, Any], make_body_document())
    left = cast(dict[str, Any], make_hand_document("left"))
    right = cast(dict[str, Any], make_hand_document("right"))
    for field in ("x", "y", "z"):
        left["landmarks"][1][field] = left["landmarks"][0][field]
    body_path = write_sample(tmp_path / "degenerate", body, left, right)
    plotter = pv.Plotter(off_screen=True)
    try:
        app = ViewerApp(SkeletonRenderer(plotter))

        assert app.load(body_path) is False
        assert app.error is not None
        assert app.error.code is Schema3ErrorCode.DEGENERATE_GEOMETRY
        assert not plotter.actors
    finally:
        plotter.close()


def test_renderer_creates_two_bridges_above_geometry_epsilon() -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        renderer = SkeletonRenderer(plotter)
        skeleton = _with_wrist_gap(default_sign_skeleton("ASL", "A"), GEOMETRY_EPSILON_M * 2.0)

        stats = renderer.render(skeleton)

        assert stats.wrist_bridge_count == 2
        assert any(name.endswith("left-wrist-bridge") for name in plotter.actors)
        assert any(name.endswith("right-wrist-bridge") for name in plotter.actors)
    finally:
        plotter.close()


def test_renderer_skips_bridges_at_geometry_epsilon() -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        stats = SkeletonRenderer(plotter).render(
            _with_wrist_gap(default_sign_skeleton("ASL", "A"), GEOMETRY_EPSILON_M)
        )

        assert stats.wrist_bridge_count == 0
    finally:
        plotter.close()


def test_renderer_draws_fixed_topology_and_clears_only_owned_actors() -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        plotter.add_mesh(pv.Sphere(), name="foreign")
        renderer = SkeletonRenderer(plotter)

        stats = renderer.render(default_sign_skeleton("ASL", "A"))

        assert stats.body_connection_count == len(BODY_CONNECTIONS)
        assert stats.hand_connection_count == 2 * len(HAND_CONNECTIONS)
        assert "foreign" in plotter.actors
        assert any(name.endswith("body-points") for name in plotter.actors)
        assert any(name.endswith("left-hand-points") for name in plotter.actors)
        assert any(name.endswith("right-hand-points") for name in plotter.actors)
        assert sum("-body-connection-" in name for name in plotter.actors) == len(BODY_CONNECTIONS)
        assert sum("-hand-connection-" in name for name in plotter.actors) == 2 * len(
            HAND_CONNECTIONS
        )

        renderer.clear()

        assert set(plotter.actors) == {"foreign"}
    finally:
        plotter.close()


def test_preparation_failure_preserves_previous_scene(monkeypatch) -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        renderer = SkeletonRenderer(plotter)
        renderer.render(default_sign_skeleton("ASL", "A"))
        previous_actors = dict(plotter.actors)

        def fail_build(_skeleton: SignSkeleton):
            raise ValueError("mesh preparation failed")

        monkeypatch.setattr(renderer_module, "_build_actor_meshes", fail_build)
        with pytest.raises(Schema3Error):
            renderer.render(default_sign_skeleton("ASL", "B"))

        assert renderer.scene_preserved_after_failure
        assert plotter.actors == previous_actors
    finally:
        plotter.close()


def test_old_scene_cleanup_failure_is_not_reported_as_preserved(monkeypatch) -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        renderer = SkeletonRenderer(plotter)
        renderer.render(default_sign_skeleton("ASL", "A"))

        monkeypatch.setattr(renderer, "clear", lambda: False)
        with pytest.raises(Schema3Error):
            renderer.render(default_sign_skeleton("ASL", "B"))

        assert not renderer.scene_preserved_after_failure
    finally:
        plotter.close()


def test_renderer_preserves_foreign_static_names_before_and_after_render() -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        foreign_before = plotter.add_mesh(pv.Sphere(), name="schema3-body-points")
        renderer = SkeletonRenderer(plotter)

        renderer.render(default_sign_skeleton("ASL", "A"))

        assert any(actor is foreign_before for actor in plotter.actors.values())

        foreign_after = plotter.add_mesh(pv.Cube(), name="schema3-body-points")
        renderer.clear()

        assert plotter.actors["schema3-body-points"] is foreign_after
    finally:
        plotter.close()


def test_renderer_instances_own_disjoint_actor_sets() -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        first = SkeletonRenderer(plotter)
        second = SkeletonRenderer(plotter)
        first_stats = first.render(default_sign_skeleton("ASL", "A"))
        first_actors = set(plotter.actors.values())

        second_stats = second.render(default_sign_skeleton("ASL", "B"))
        second_actors = set(plotter.actors.values()) - first_actors

        assert len(plotter.actors) == first_stats.actor_count + second_stats.actor_count
        assert len(second_actors) == second_stats.actor_count

        first.clear()

        assert second_actors == set(plotter.actors.values())
    finally:
        plotter.close()


def test_clear_preserves_a_foreign_replacement_of_an_owned_name() -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        renderer = SkeletonRenderer(plotter)
        renderer.render(default_sign_skeleton("ASL", "A"))
        owned_name = next(name for name in plotter.actors if name.endswith("body-points"))
        replacement = plotter.add_mesh(pv.Cube(), name=owned_name)

        renderer.clear()

        assert plotter.actors[owned_name] is replacement

        renderer.render(default_sign_skeleton("ASL", "B"))

        assert plotter.actors[owned_name] is replacement
        renderer.clear()
        assert plotter.actors[owned_name] is replacement
    finally:
        plotter.close()


def test_renderer_fits_a_signer_facing_camera_for_default_skeleton() -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        renderer = SkeletonRenderer(plotter)

        renderer.render(default_sign_skeleton("ASL", "A"))

        assert plotter.camera.position[2] < plotter.camera.focal_point[2]
        assert plotter.camera.up == pytest.approx((0.0, 1.0, 0.0))
    finally:
        plotter.close()


def test_fit_restores_the_complete_skeleton_camera() -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        renderer = SkeletonRenderer(plotter)
        skeleton = default_sign_skeleton("ASL", "A")
        renderer.render(skeleton)
        plotter.camera_position = [(9.0, 8.0, 7.0), (0.0, 0.0, 0.0), (1.0, 0.0, 0.0)]

        renderer.fit(skeleton)

        assert plotter.camera.position[2] < plotter.camera.focal_point[2]
        assert plotter.camera.up == pytest.approx((0.0, 1.0, 0.0))
    finally:
        plotter.close()


def test_renderer_keeps_same_sign_1e308_geometry_finite() -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        renderer = SkeletonRenderer(plotter)

        stats = renderer.render(
            _with_large_same_sign_coordinates(default_sign_skeleton("ASL", "A"))
        )

        assert stats.point_count == 50
        assert all(
            np.isfinite(cast(pv.Actor, actor).mapper.dataset.points).all()
            for actor in plotter.actors.values()
        )
        assert all(
            math.isfinite(value)
            for value in (*plotter.camera.position, *plotter.camera.focal_point)
        )
    finally:
        plotter.close()


def test_renderer_maps_unrepresentable_geometry_before_vtk() -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        renderer = SkeletonRenderer(plotter)

        with pytest.raises(Schema3Error) as raised:
            renderer.render(_with_extreme_span(default_sign_skeleton("ASL", "A")))

        assert raised.value.phase is Schema3Phase.RENDER
        assert raised.value.code is Schema3ErrorCode.RENDERING_ERROR
        assert raised.value.actual is not None
        assert "representable as a finite positive float" in str(raised.value.actual)
        assert not plotter.actors
    finally:
        plotter.close()


def test_renderer_maps_fov_tangent_underflow_to_structured_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        monkeypatch.setattr(renderer_module, "_CAMERA_FOV_DEGREES", 1.0e-323)
        renderer = SkeletonRenderer(plotter)

        with pytest.raises(Schema3Error) as raised:
            renderer.render(default_sign_skeleton("ASL", "A"))

        assert raised.value.phase is Schema3Phase.RENDER
        assert raised.value.code is Schema3ErrorCode.RENDERING_ERROR
        assert raised.value.actual is not None
        assert "half-FOV radians must be finite and positive" in str(raised.value.actual)
        assert not plotter.actors
    finally:
        plotter.close()


def test_renderer_rejects_values_other_than_sign_skeleton() -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        renderer = SkeletonRenderer(plotter)

        with pytest.raises(TypeError, match="SignSkeleton"):
            renderer.render(object())  # type: ignore[arg-type]
    finally:
        plotter.close()


def test_clear_is_idempotent_after_plotter_is_closed() -> None:
    plotter = pv.Plotter(off_screen=True)
    renderer = SkeletonRenderer(plotter)
    renderer.render(default_sign_skeleton("ASL", "A"))
    plotter.close()

    assert renderer.clear() is True
    assert renderer.clear() is True
    assert renderer.cleanup_incomplete is False


def test_render_after_plotter_is_closed_maps_the_original_failure() -> None:
    plotter = pv.Plotter(off_screen=True)
    renderer = SkeletonRenderer(plotter)
    renderer.render(default_sign_skeleton("ASL", "A"))
    plotter.close()

    with pytest.raises(Schema3Error) as raised:
        renderer.render(default_sign_skeleton("ASL", "B"))

    assert raised.value.phase is Schema3Phase.RENDER
    assert raised.value.code is Schema3ErrorCode.RENDERING_ERROR
    assert raised.value.actual is not None


def test_save_png_rejects_other_extensions(tmp_path: Path) -> None:
    plotter = pv.Plotter(off_screen=True)
    try:
        renderer = SkeletonRenderer(plotter)
        renderer.render(default_sign_skeleton("ASL", "A"))

        with pytest.raises(Schema3Error) as raised:
            renderer.save_png(tmp_path / "preview.jpg")

        assert raised.value.phase is Schema3Phase.RENDER
        assert raised.value.code is Schema3ErrorCode.RENDERING_ERROR
        assert raised.value.field_path == "output"
    finally:
        plotter.close()


class _FailingScreenshotPlotter:
    def screenshot(self, _path: Path) -> None:
        raise OSError("disk full")


class _EmptyScreenshotPlotter:
    def screenshot(self, _path: Path) -> None:
        return None


@pytest.mark.parametrize("plotter", [_FailingScreenshotPlotter(), _EmptyScreenshotPlotter()])
def test_save_png_wraps_io_and_empty_output_failures(
    plotter: _FailingScreenshotPlotter | _EmptyScreenshotPlotter, tmp_path: Path
) -> None:
    renderer = SkeletonRenderer(cast(pv.Plotter, plotter))
    output = tmp_path / "preview.png"

    with pytest.raises(Schema3Error) as raised:
        renderer.save_png(output)

    assert raised.value.phase is Schema3Phase.RENDER
    assert raised.value.code is Schema3ErrorCode.RENDERING_ERROR
    assert raised.value.file == str(output)


class _FakeCamera:
    view_angle = 30.0


class _RegistryRenderer:
    def __init__(self, plotter: _RegistryPlotter) -> None:
        self._plotter = plotter
        self.fail_actor: object | None = None

    def remove_actor(self, actor: object, **_kwargs: object) -> bool:
        if actor is self.fail_actor:
            raise OSError("transient VTK removal failure")
        for name, registered in tuple(self._plotter.actors.items()):
            if registered is actor:
                del self._plotter.actors[name]
                return True
        return False


class _RegistryPlotter:
    def __init__(
        self, *, fail_after_add: bool = False, foreign_during_add: object | None = None
    ) -> None:
        self.actors: dict[str, object] = {}
        self.renderer = _RegistryRenderer(self)
        self.camera = _FakeCamera()
        self.camera_position: object = None
        self.fail_after_add = fail_after_add
        self.foreign_during_add = foreign_during_add
        self._closed = False

    def add_mesh(self, _mesh: object, **kwargs: Any) -> object:
        actor = object()
        self.actors[str(kwargs["name"])] = actor
        if self.foreign_during_add is not None:
            self.actors["foreign-during-add"] = self.foreign_during_add
        if self.fail_after_add:
            raise OSError("add_mesh raised after registering its actor")
        return actor

    def render(self) -> None:
        pass


def test_clear_retains_failed_actor_ownership_for_retry() -> None:
    plotter = _RegistryPlotter()
    foreign = object()
    plotter.actors["foreign"] = foreign
    renderer = SkeletonRenderer(cast(pv.Plotter, plotter))
    renderer.render(default_sign_skeleton("ASL", "A"))
    failed_actor = next(actor for actor in plotter.actors.values() if actor is not foreign)
    plotter.renderer.fail_actor = failed_actor

    assert renderer.clear() is False

    assert renderer.cleanup_incomplete is True
    assert failed_actor in plotter.actors.values()
    assert plotter.actors["foreign"] is foreign

    plotter.renderer.fail_actor = None
    assert renderer.clear() is True
    assert renderer.cleanup_incomplete is False
    assert plotter.actors == {"foreign": foreign}


@pytest.mark.parametrize("failure", ["add", "render"])
@pytest.mark.parametrize("removal_fails", [False, True])
def test_selection_failure_rolls_back_and_retains_failed_removal_for_retry(
    monkeypatch: pytest.MonkeyPatch, failure: str, removal_fails: bool
) -> None:
    plotter = _RegistryPlotter()
    renderer = SkeletonRenderer(cast(pv.Plotter, plotter))
    skeleton = default_sign_skeleton("ASL", "A")
    renderer.render(skeleton)
    previous_actors = dict(plotter.actors)
    add_mesh = plotter.add_mesh

    def add_selection(mesh: object, **kwargs: Any) -> object:
        try:
            return add_mesh(mesh, **kwargs)
        finally:
            if removal_fails:
                plotter.renderer.fail_actor = plotter.actors[str(kwargs["name"])]

    def fail_render() -> None:
        raise OSError("selection render failed")

    monkeypatch.setattr(plotter, "add_mesh", add_selection)
    if failure == "add":
        plotter.fail_after_add = True
    else:
        monkeypatch.setattr(plotter, "render", fail_render)

    with pytest.raises(Schema3Error) as raised:
        renderer.show_selection(skeleton.body.left_elbow)

    assert raised.value.phase is Schema3Phase.RENDER
    assert all(plotter.actors[name] is actor for name, actor in previous_actors.items())
    assert len(plotter.actors) == len(previous_actors) + int(removal_fails)
    assert renderer.cleanup_incomplete is removal_fails

    plotter.renderer.fail_actor = None
    monkeypatch.setattr(plotter, "render", lambda: None)
    renderer.show_selection(None)
    assert plotter.actors == previous_actors
    assert renderer.cleanup_incomplete is False


def test_clearing_selection_preserves_pending_skeleton_cleanup_failure() -> None:
    plotter = _RegistryPlotter()
    renderer = SkeletonRenderer(cast(pv.Plotter, plotter))
    skeleton = default_sign_skeleton("ASL", "A")
    renderer.render(skeleton)
    failed_actor = next(iter(plotter.actors.values()))
    renderer.show_selection(skeleton.body.left_elbow)
    plotter.renderer.fail_actor = failed_actor
    assert renderer.clear() is False
    assert renderer.cleanup_incomplete is True

    renderer.show_selection(None)

    assert set(plotter.actors.values()) == {failed_actor}
    assert renderer.cleanup_incomplete is True
    plotter.renderer.fail_actor = None
    assert renderer.clear() is True
    assert renderer.cleanup_incomplete is False


def test_render_adopts_actor_registered_by_failing_add_mesh_then_rolls_it_back() -> None:
    concurrent_foreign = object()
    plotter = _RegistryPlotter(
        fail_after_add=True,
        foreign_during_add=concurrent_foreign,
    )
    foreign = object()
    plotter.actors["foreign"] = foreign
    renderer = SkeletonRenderer(cast(pv.Plotter, plotter))

    with pytest.raises(Schema3Error) as raised:
        renderer.render(default_sign_skeleton("ASL", "A"))

    assert raised.value.phase is Schema3Phase.RENDER
    assert renderer.cleanup_incomplete is False
    assert plotter.actors == {
        "foreign": foreign,
        "foreign-during-add": concurrent_foreign,
    }


class _PartialFailingScreenshotPlotter:
    def screenshot(self, path: Path) -> None:
        path.write_bytes(b"partial")
        raise OSError("screenshot failed after writing")


class _InvalidPngScreenshotPlotter:
    def screenshot(self, path: Path) -> None:
        path.write_bytes(b"not a png")


class _ValidPngScreenshotPlotter:
    def screenshot(self, path: Path) -> None:
        path.write_bytes(b"\x89PNG\r\n\x1a\nvalid")


@pytest.mark.parametrize(
    "plotter", [_PartialFailingScreenshotPlotter(), _InvalidPngScreenshotPlotter()]
)
def test_save_png_failure_preserves_existing_output_and_removes_temporary_file(
    plotter: _PartialFailingScreenshotPlotter | _InvalidPngScreenshotPlotter,
    tmp_path: Path,
) -> None:
    output = tmp_path / "preview.png"
    output.write_bytes(b"existing PNG")
    renderer = SkeletonRenderer(cast(pv.Plotter, plotter))

    with pytest.raises(Schema3Error) as raised:
        renderer.save_png(output)

    assert raised.value.phase is Schema3Phase.RENDER
    assert output.read_bytes() == b"existing PNG"
    assert list(tmp_path.iterdir()) == [output]


def test_save_png_replace_failure_preserves_existing_output_and_removes_temporary_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    output = tmp_path / "preview.png"
    output.write_bytes(b"existing PNG")
    renderer = SkeletonRenderer(cast(pv.Plotter, _ValidPngScreenshotPlotter()))

    def fail_replace(_source: Path, _destination: Path) -> None:
        raise OSError("replace denied")

    monkeypatch.setattr(os, "replace", fail_replace)

    with pytest.raises(Schema3Error) as raised:
        renderer.save_png(output)

    assert raised.value.phase is Schema3Phase.RENDER
    assert output.read_bytes() == b"existing PNG"
    assert list(tmp_path.iterdir()) == [output]
