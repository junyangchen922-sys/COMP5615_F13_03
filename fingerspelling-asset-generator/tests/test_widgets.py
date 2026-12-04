from pathlib import Path
from typing import cast

import pytest
from cv_experiment.schema3 import SignSkeleton, Vec3, default_sign_skeleton
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QApplication, QWidget
from pyvista import Camera
from pyvistaqt import QtInteractor

from fingerspelling_asset_generator.joint_editor import (
    JointComponent,
    JointEditSession,
    JointRef,
)
from fingerspelling_asset_generator.joint_interaction import DisplayPoint, DisplayProjector
from fingerspelling_asset_generator.widgets import SkeletonView


class FakeRenderer:
    def __init__(self, target: object) -> None:
        self.target = target
        self.rendered: list[SignSkeleton] = []
        self.fitted: list[SignSkeleton] = []
        self.failure: Exception | None = None
        self.scene_preserved_after_failure = False
        self.saved: list[object] = []
        self.highlight = None
        self.camera_resets = []

    def render(
        self, skeleton: SignSkeleton, *, reset_camera: bool = True, preview: bool = False
    ) -> None:
        if self.failure is not None:
            raise self.failure
        self.rendered.append(skeleton)
        self.camera_resets.append(reset_camera)

    def show_selection(self, point: Vec3 | None) -> None:
        self.highlight = point

    def fit(self, skeleton: SignSkeleton) -> None:
        self.fitted.append(skeleton)

    def save_png(self, path) -> None:
        self.saved.append(path)


def test_embedded_qt_interactor_constructs_and_closes_off_screen(qtbot):
    view = SkeletonView(off_screen=True)
    qtbot.addWidget(view)
    assert view.interactor is not None
    view.close()


def test_camera_direction_uses_current_camera_and_normalizes_distance(qtbot):
    view = SkeletonView(off_screen=True)
    qtbot.addWidget(view)
    camera = cast(QtInteractor, view.interactor).camera
    camera.position = (3, 0, 4)
    camera.focal_point = (0, 0, 0)
    direction = view.camera_direction()
    assert (direction.x, direction.y, direction.z) == pytest.approx((-0.6, 0, -0.8))
    camera.position = (0, -5, 0)
    assert view.camera_direction() == Vec3(0, 1, 0)


def test_camera_snapshot_preserves_free_view_and_captures_full_state(qtbot):
    view = SkeletonView(off_screen=True)
    qtbot.addWidget(view)
    camera = cast(QtInteractor, view.interactor).camera
    camera.position = (3.0, 2.0, -4.0)
    camera.focal_point = (0.1, 0.2, 0.3)
    camera.up = (0.0, 1.0, 0.2)
    camera.parallel_scale = 7.5
    before = camera.copy()

    snapshot = view.camera_snapshot()

    assert snapshot.position == pytest.approx(before.position)
    assert snapshot.focal_point == pytest.approx(before.focal_point)
    assert snapshot.view_up == pytest.approx(before.up)
    assert snapshot.direction == pytest.approx(before.direction)
    assert snapshot.parallel_scale == pytest.approx(7.5)
    assert camera.position == pytest.approx(before.position)
    assert camera.focal_point == pytest.approx(before.focal_point)
    assert camera.up == pytest.approx(before.up)
    assert camera.parallel_scale == pytest.approx(before.parallel_scale)


def test_preparation_failure_keeps_previous_skeleton_identity(qtbot):
    interactor = QWidget()
    renderer = FakeRenderer(interactor)
    view = SkeletonView(interactor=interactor, renderer_factory=lambda target: renderer)
    qtbot.addWidget(view)
    previous = default_sign_skeleton("BSL", "A")
    view.show_skeleton(previous)
    renderer.scene_preserved_after_failure = True
    renderer.failure = RuntimeError("mesh build failed")

    with pytest.raises(RuntimeError, match="mesh build"):
        view.show_skeleton(default_sign_skeleton("BSL", "B"))

    assert view.skeleton is previous


def test_embedded_view_delegates_render_and_camera_reset(qtbot):
    interactor = QWidget()
    renderer = FakeRenderer(interactor)
    view = SkeletonView(
        interactor=interactor,
        renderer_factory=lambda target: renderer,
    )
    qtbot.addWidget(view)
    skeleton = default_sign_skeleton("BSL", "B")
    view.show_skeleton(skeleton)
    view.reset_camera()
    view.save_png(Path("preview.png"))
    assert view.skeleton is skeleton
    assert renderer.target is interactor
    assert renderer.rendered == [skeleton]
    assert renderer.fitted == [skeleton]
    assert renderer.saved == [Path("preview.png")]
    view.close()


def test_replacement_failure_clears_previous_skeleton_identity(qtbot):
    interactor = QWidget()
    renderer = FakeRenderer(interactor)
    view = SkeletonView(interactor=interactor, renderer_factory=lambda target: renderer)
    qtbot.addWidget(view)
    view.show_skeleton(default_sign_skeleton("BSL", "A"))
    renderer.failure = RuntimeError("old actor cleanup failed")

    with pytest.raises(RuntimeError, match="cleanup"):
        view.show_skeleton(default_sign_skeleton("BSL", "B"))

    assert view.skeleton is None


WRIST = JointRef(JointComponent.BODY, 15)


class EventWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.camera = Camera()
        self.delivered = []
        self.setFixedSize(400, 300)

    def devicePixelRatioF(self):
        return 2.0

    def event(self, event):
        if event.type() in (
            QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease,
            QEvent.Type.MouseMove, QEvent.Type.Wheel,
        ):
            self.delivered.append(event.type())
        return super().event(event)


class LiteralProjector:
    """A wrist at physical (200, 398), with one metre per 1000 pixels."""

    def __init__(self, wrist):
        self.wrist = wrist

    def world_to_display(self, point):
        if point == self.wrist:
            return DisplayPoint(200, 398, 0.5)
        return DisplayPoint(10000, 10000, 0.75)

    def display_to_world(self, x, y, depth):
        return Vec3(x / 1000, y / 1000, depth)


def editable_view(qtbot):
    session = JointEditSession(default_sign_skeleton("BSL", "B"))
    interactor = EventWidget()
    renderer = FakeRenderer(interactor)
    view = SkeletonView(
        interactor=interactor,
        renderer_factory=lambda target: renderer,
        projector=LiteralProjector(session.original.body.left_wrist),
    )
    qtbot.addWidget(view)
    view.show_skeleton(session.current)
    view.set_edit_mode(True)
    view.joint_selected.connect(session.select)
    view.gesture_started.connect(session.begin_gesture)
    view.gesture_previewed.connect(session.preview_gesture)
    view.gesture_finished.connect(session.commit_gesture)
    view.gesture_cancelled.connect(session.cancel_gesture)
    return view, session, renderer


def test_left_drag_converts_top_left_logical_pixels_and_flushes_before_finish(qtbot):
    view, session, _ = editable_view(qtbot)
    previews, finishes = [], []
    view.gesture_previewed.connect(previews.append)
    view.gesture_finished.connect(lambda: finishes.append(session.edit_count))
    qtbot.mousePress(view.interactor, Qt.MouseButton.LeftButton, pos=QPoint(100, 100))
    assert session.selected == WRIST  # Coincident hand wrist resolves to body wrist.
    qtbot.mouseMove(view.interactor, QPoint(110, 105))
    qtbot.mouseMove(view.interactor, QPoint(120, 110))
    assert previews == []  # Coalesced until timer or release, never per raw move.
    qtbot.mouseRelease(view.interactor, Qt.MouseButton.LeftButton, pos=QPoint(120, 110))
    assert len(previews) == 1
    assert previews[0].x == pytest.approx(0.04)
    assert previews[0].y == pytest.approx(-0.02)
    assert previews[0].z == 0
    assert finishes == [1]
    assert session.current.body.left_wrist.x == pytest.approx(
        session.original.body.left_wrist.x + 0.04
    )
    assert session.current.body.left_wrist.y == pytest.approx(
        session.original.body.left_wrist.y - 0.02
    )
    session.undo()
    assert session.current == session.original


def test_throttled_previews_are_total_displacements_with_one_undo_step(qtbot):
    view, session, _ = editable_view(qtbot)
    previews = []
    view.gesture_previewed.connect(previews.append)
    qtbot.mousePress(view.interactor, Qt.MouseButton.LeftButton, pos=QPoint(100, 100))
    qtbot.mouseMove(view.interactor, QPoint(110, 100))
    qtbot.waitUntil(lambda: len(previews) == 1)
    assert session.edit_count == 0
    qtbot.mouseMove(view.interactor, QPoint(120, 110))
    qtbot.mouseRelease(view.interactor, Qt.MouseButton.LeftButton, pos=QPoint(120, 110))
    assert session.current.body.left_wrist.x == pytest.approx(
        session.original.body.left_wrist.x + 0.04
    )
    assert session.edit_count == 1
    qtbot.wait(45)
    assert len(previews) == 2
    session.undo()
    assert session.current == session.original


@pytest.mark.parametrize(
    "oblique,parallel", [(False, False), (True, False), (True, True)],
    ids=["front-perspective", "oblique-perspective", "oblique-parallel"],
)
def test_real_drag_stays_on_start_plane_through_preview_clipping_and_release(
    qtbot, oblique, parallel,
):
    view = SkeletonView(off_screen=False)
    qtbot.addWidget(view)
    view.resize(640, 480)
    view.show()
    session = JointEditSession(default_sign_skeleton("BSL", "B"))
    view.show_skeleton(session.current)
    plotter = cast(QtInteractor, view.interactor)
    if oblique:
        plotter.camera_position = [(1.5, 1.2, -3), (0, 0.3, 0), (0, 1, 0)]
    plotter.camera.parallel_projection = parallel
    plotter.render()
    view.set_edit_mode(True)
    previews: list[Vec3] = []
    view.joint_selected.connect(session.select)

    def begin(ref):
        session.begin_gesture(ref)
        view.refresh_skeleton(session.current)

    view.gesture_started.connect(begin)

    def preview(delta):
        session.preview_gesture(delta)
        view.refresh_skeleton(session.current)
        previews.append(session.current.body.left_wrist)

    view.gesture_previewed.connect(preview)
    view.gesture_finished.connect(session.commit_gesture)
    view.gesture_cancelled.connect(session.cancel_gesture)
    projector = DisplayProjector(plotter.renderer)
    wrist = session.original.body.left_wrist
    projected = projector.world_to_display(wrist)
    ratio = view.interactor.devicePixelRatioF()
    press = QPointF(projected.x / ratio, view.interactor.height() - projected.y / ratio - 1)
    moved = press + QPointF(40, -20)

    def send(kind, position, button, buttons):
        QApplication.sendEvent(view.interactor, QMouseEvent(
            kind, position, position, button, buttons, Qt.KeyboardModifier.NoModifier,
        ))

    camera = plotter.camera.copy()
    send(QEvent.Type.MouseButtonPress, press, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
    assert session.selected == WRIST
    for count in range(1, 4):
        send(QEvent.Type.MouseMove, moved, Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
        qtbot.waitUntil(lambda expected=count: len(previews) == expected)
        assert session.edit_count == 0
    send(QEvent.Type.MouseButtonRelease, moved, Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)

    assert len(previews) == 4, "release must flush the final sample before committing"
    assert plotter.camera.clipping_range != camera.clipping_range
    camera.clipping_range = plotter.camera.clipping_range
    assert plotter.camera == camera, "drag refresh must preserve camera pose, projection and zoom"
    first = previews[0]
    assert abs(first.x - wrist.x) + abs(first.y - wrist.y) > 0.01
    for point in previews:
        assert (point.x, point.y, point.z) == pytest.approx(
            (first.x, first.y, first.z), abs=1e-10, rel=0,
        ), "an unchanged cursor must not drift after preview clipping changes or on release"
        assert sum((value - start) * normal for value, start, normal in zip(
            (point.x, point.y, point.z), (wrist.x, wrist.y, wrist.z), camera.direction,
            strict=True,
        )) == pytest.approx(0, abs=1e-10), "all samples must stay on the mouse-down world plane"
    assert view.skeleton == session.current
    assert session.edit_count == 1
    session.undo()
    assert session.current == session.original
    assert session.edit_count == 0
    view.close()


@pytest.mark.parametrize("cancel", ["escape", "ungrab", "disable"])
def test_cancel_discards_pending_preview_and_restores_session(qtbot, cancel):
    view, session, _ = editable_view(qtbot)
    qtbot.mousePress(view.interactor, Qt.MouseButton.LeftButton, pos=QPoint(100, 100))
    qtbot.mouseMove(view.interactor, QPoint(120, 110))
    with qtbot.waitSignal(view.gesture_cancelled):
        if cancel == "escape":
            qtbot.keyClick(view.interactor, Qt.Key.Key_Escape)
        elif cancel == "ungrab":
            QApplication.sendEvent(view.interactor, QEvent(QEvent.Type.UngrabMouse))
        else:
            view.set_edit_mode(False)
    qtbot.wait(45)
    assert session.current == session.original
    assert session.edit_count == 0


@pytest.mark.parametrize("ray_scale", [1e-6, 1.0, 1e12])
def test_near_parallel_drag_ray_cancels_without_preview_or_history(qtbot, ray_scale):
    view, session, _ = editable_view(qtbot)
    previews, cancellations, finishes = [], [], []
    view.gesture_previewed.connect(previews.append)
    view.gesture_cancelled.connect(lambda: cancellations.append(True))
    view.gesture_finished.connect(lambda: finishes.append(True))
    qtbot.mousePress(view.interactor, Qt.MouseButton.LeftButton, pos=QPoint(100, 100))
    # Leave a valid sample queued: an unstable next ray must discard it, too.
    qtbot.mouseMove(view.interactor, QPoint(110, 100))

    class NearParallelProjector(LiteralProjector):
        def display_to_world(self, x, y, depth):
            # The ray is 1e-10 radians from parallel at every clipping span.
            return Vec3(depth * ray_scale, 0, depth * ray_scale * 1e-10)

    view._projector = NearParallelProjector(session.original.body.left_wrist)
    qtbot.mouseMove(view.interactor, QPoint(120, 100))
    qtbot.mouseRelease(view.interactor, Qt.MouseButton.LeftButton, pos=QPoint(120, 100))
    qtbot.wait(45)

    assert previews == [], "near-parallel rays must never emit enormous targets"
    assert cancellations == [True] and finishes == []
    assert session.current == session.original
    assert (session.edit_count, session.can_undo, session.is_dirty) == (0, False, False)


def test_empty_left_drag_is_consumed_and_camera_events_are_handed_off(qtbot):
    view, session, _ = editable_view(qtbot)
    session.select(WRIST)
    view.select_joint(WRIST)
    cast(EventWidget, view.interactor).delivered.clear()
    qtbot.mousePress(view.interactor, Qt.MouseButton.LeftButton, pos=QPoint(250, 200))
    qtbot.mouseMove(view.interactor, QPoint(260, 210))
    qtbot.mouseRelease(view.interactor, Qt.MouseButton.LeftButton, pos=QPoint(260, 210))
    assert cast(EventWidget, view.interactor).delivered == []
    assert session.selected == WRIST
    assert session.current == session.original
    qtbot.mousePress(view.interactor, Qt.MouseButton.RightButton, pos=QPoint(250, 200))
    qtbot.mouseMove(view.interactor, QPoint(260, 210))
    qtbot.mouseRelease(view.interactor, Qt.MouseButton.RightButton, pos=QPoint(260, 210))
    wheel = QWheelEvent(
        QPointF(250, 200), QPointF(250, 200), QPoint(), QPoint(0, 120),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase, False,
    )
    QApplication.sendEvent(view.interactor, wheel)
    assert QEvent.Type.MouseButtonPress in cast(EventWidget, view.interactor).delivered
    assert QEvent.Type.MouseButtonRelease in cast(EventWidget, view.interactor).delivered
    assert QEvent.Type.Wheel in cast(EventWidget, view.interactor).delivered
    view.set_edit_mode(False)
    cast(EventWidget, view.interactor).delivered.clear()
    qtbot.mouseClick(view.interactor, Qt.MouseButton.LeftButton, pos=QPoint(100, 100))
    assert QEvent.Type.MouseButtonPress in cast(EventWidget, view.interactor).delivered


def test_refresh_preserves_camera_and_moves_selection_highlight(qtbot):
    view, session, renderer = editable_view(qtbot)
    view.select_joint(WRIST)
    session.move_to(WRIST, Vec3(0.125, 0.25, 0.5))
    view.refresh_skeleton(session.current)
    assert view.skeleton is session.current
    assert renderer.highlight == Vec3(0.125, 0.25, 0.5)
    assert renderer.camera_resets == [True, False]
    view.select_joint(None)
    assert renderer.highlight is None


def test_edit_right_drag_rotates_camera_and_exit_restores_observation_controls(qtbot):
    view = SkeletonView(off_screen=False)
    qtbot.addWidget(view)
    view.resize(640, 480)
    view.show()
    view.show_skeleton(default_sign_skeleton("BSL", "B"))
    plotter = cast(QtInteractor, view.interactor)
    camera = plotter.camera
    assert plotter.iren is not None
    original_style = plotter.iren.style

    def drag(button):
        for kind, position, changed_button, held in (
            (QEvent.Type.MouseButtonPress, QPointF(450, 320), button, button),
            (QEvent.Type.MouseMove, QPointF(510, 350), Qt.MouseButton.NoButton, button),
            (QEvent.Type.MouseButtonRelease, QPointF(510, 350), button, Qt.MouseButton.NoButton),
        ):
            QApplication.sendEvent(view.interactor, QMouseEvent(
                kind, position, position, changed_button, held, Qt.KeyboardModifier.NoModifier,
            ))

    view.set_edit_mode(True)
    before = camera.copy()
    drag(Qt.MouseButton.LeftButton)
    assert camera == before, "empty left drag must not move the editing camera"
    drag(Qt.MouseButton.RightButton)
    assert camera.direction != pytest.approx(before.direction)
    assert camera.distance == pytest.approx(before.distance)
    assert camera.focal_point == pytest.approx(before.focal_point)

    # Repeated UI synchronization must not replace a live interaction style.
    editing_style = plotter.iren.style
    view.set_edit_mode(True)
    assert plotter.iren.style is editing_style
    before = camera.copy()
    wheel = QWheelEvent(
        QPointF(450, 320), QPointF(450, 320), QPoint(), QPoint(0, 120),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase, False,
    )
    QApplication.sendEvent(view.interactor, wheel)
    assert camera.distance < before.distance
    assert camera.direction == pytest.approx(before.direction)

    view.set_edit_mode(False)
    assert plotter.iren.style is original_style
    before = camera.copy()
    drag(Qt.MouseButton.LeftButton)
    assert camera.direction != pytest.approx(before.direction)
    before = camera.copy()
    drag(Qt.MouseButton.RightButton)
    assert camera.direction == pytest.approx(before.direction)
    assert camera.distance != pytest.approx(before.distance)
    view.close()
