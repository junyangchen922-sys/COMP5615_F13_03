from __future__ import annotations

from pathlib import Path
from threading import Event
from typing import cast

import pytest
from cv_experiment.pipeline import write_schema3_sample
from cv_experiment.processing import (
    ComponentStatus,
    ProcessImageResult,
    ProcessingError,
    ProcessingErrorCode,
    ProcessingPhase,
)
from cv_experiment.schema3 import (
    Schema3Error,
    Schema3ErrorCode,
    SignSkeleton,
    Vec3,
    default_sign_skeleton,
    documents_from_skeleton,
    load_sign_skeleton,
)
from PySide6.QtCore import QEvent, QPointF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPalette
from PySide6.QtWidgets import QApplication, QDialog, QWidget
from pytestqt.qtbot import QtBot

from fingerspelling_asset_generator import main_window
from fingerspelling_asset_generator.asset_manifest import AssetExportOptions
from fingerspelling_asset_generator.controller import AppState
from fingerspelling_asset_generator.joint_editor import (
    JointComponent,
    JointEditSession,
    JointRef,
    joint_position,
)
from fingerspelling_asset_generator.joint_interaction import DisplayProjector
from fingerspelling_asset_generator.main_window import MainWindow, SkeletonViewProtocol
from fingerspelling_asset_generator.resources import ApplicationResources
from fingerspelling_asset_generator.reviewed_output import (
    ReviewedOutputError,
    ReviewedSaveRequest,
    save_reviewed_version,
)
from fingerspelling_asset_generator.svg_asset import CameraSnapshot
from fingerspelling_asset_generator.widgets import SkeletonView


class FakeView(QWidget):
    joint_selected = Signal(object)
    gesture_started = Signal(object)
    gesture_previewed = Signal(object)
    gesture_finished = Signal()
    gesture_cancelled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.skeleton: SignSkeleton | None = None
        self.error: Exception | None = None
        self.resets = 0
        self.edit_mode = False
        self.selected_joint: JointRef | None = None
        self.rendered: list[SignSkeleton] = []
        self.camera_fits = 0
        self.refresh_error: Exception | None = None
        self.selection_error: Exception | None = None

    def show_skeleton(self, skeleton: SignSkeleton) -> None:
        if self.error is not None:
            raise self.error
        self.skeleton = skeleton
        self.rendered.append(skeleton)
        self.camera_fits += 1

    def refresh_skeleton(self, skeleton: SignSkeleton) -> None:
        if self.refresh_error is not None:
            error, self.refresh_error = self.refresh_error, None
            raise error
        self.skeleton = skeleton
        self.rendered.append(skeleton)

    def set_edit_mode(self, enabled: bool) -> None:
        self.edit_mode = enabled

    def select_joint(self, ref: JointRef | None) -> None:
        if ref is not None and self.selection_error is not None:
            error, self.selection_error = self.selection_error, None
            raise error
        self.selected_joint = ref

    def camera_direction(self) -> Vec3:
        return Vec3(0.6, 0.0, -0.8)

    def camera_snapshot(self) -> CameraSnapshot:
        return CameraSnapshot(
            position=(0.0, 0.0, -3.0),
            focal_point=(0.0, 0.0, 0.0),
            view_up=(0.0, 1.0, 0.0),
            direction=(0.0, 0.0, 1.0),
        )

    def reset_camera(self) -> None:
        self.resets += 1

    def save_png(self, path: Path) -> None:
        path.write_bytes(b"fake-png")


def photo(tmp_path: Path) -> Path:
    path = tmp_path / "实拍 image.png"
    image = QImage(160, 80, QImage.Format.Format_RGB32)
    image.fill(QColor("#235a80"))
    assert image.save(str(path))
    return path


def result(tmp_path: Path, fallback: bool = False) -> ProcessImageResult:
    return ProcessImageResult(
        "BSL_B_20260904_010203", tmp_path / "sample",
        default_sign_skeleton("BSL", "B"),
        ComponentStatus("default" if fallback else "detected", "detected", "detected"),
        "mediapipe", {"hand": "a", "pose": "b"}, 120.0, fallback,
    )


def window(qtbot: QtBot, tmp_path: Path, processor, **kwargs) -> MainWindow:
    resources = ApplicationResources(
        tmp_path, tmp_path / "hand.task", tmp_path / "pose.task", tmp_path / "schemas"
    )
    view = kwargs.pop("view", None)
    if view is None:
        view = FakeView()
    kwargs.setdefault("unsaved_prompt", lambda: main_window.UnsavedChoice.DISCARD)
    app_window = MainWindow(
        resources=resources, output_root=tmp_path / "outputs", processor=processor,
        view=cast(SkeletonViewProtocol, view), **kwargs,
    )
    qtbot.addWidget(app_window)
    app_window.show()
    return app_window


def ready(app_window: MainWindow, image: Path) -> None:
    app_window.select_image(image)
    app_window.language_input.setText("BSL")
    app_window.symbol_input.setText("B")


def editing_session(app_window: MainWindow) -> JointEditSession:
    assert app_window.editor_session is not None
    return app_window.editor_session


def test_selection_preview_and_cancel_do_not_start_inference(qtbot, tmp_path):
    calls = []
    app_window = window(qtbot, tmp_path, lambda *args, **kwargs: calls.append(args))
    assert app_window.windowTitle() == "Fingerspelling Asset Generator"
    assert app_window.language_input.text() == ""
    assert app_window.symbol_input.text() == ""
    assert not app_window.generate_button.isEnabled()
    assert not app_window.output_button.isEnabled()
    assert app_window.workflow_steps[0][1].property("stage") == "current"
    assert app_window.workflow_steps[1][1].property("stage") == "upcoming"
    ready(app_window, photo(tmp_path))
    assert app_window.generate_button.isEnabled()
    assert app_window.choose_button.text() == "Replace image"
    assert app_window.workflow_steps[0][1].property("stage") == "complete"
    assert app_window.workflow_steps[1][1].property("stage") == "current"
    assert not app_window.preview.pixmap().isNull()
    original = app_window.controller.state
    app_window.select_image(None)
    assert app_window.controller.state == original
    assert calls == []


def test_background_generation_disables_duplicates_and_commits_complete_result(qtbot, tmp_path):
    started, release = Event(), Event()
    expected = result(tmp_path, fallback=True)
    requests = []

    def processor(request, *, progress):
        requests.append(request)
        started.set()
        assert release.wait(5)
        return expected

    opened = []
    app_window = window(qtbot, tmp_path, processor, folder_opener=lambda p: opened.append(p))
    ready(app_window, photo(tmp_path))
    qtbot.mouseClick(app_window.generate_button, Qt.MouseButton.LeftButton)
    try:
        qtbot.waitUntil(started.is_set)
        assert app_window.controller.state.state is AppState.RUNNING
        assert not app_window.generate_button.isEnabled()
        assert not app_window.choose_button.isEnabled()
        app_window.generate()
        assert len(requests) == 1
    finally:
        release.set()
    qtbot.waitUntil(lambda: not app_window.is_processing)
    assert app_window.controller.state.state is AppState.SUCCEEDED
    assert app_window.view.skeleton is expected.skeleton
    assert "fallback" in app_window.status_label.text().lower()
    assert "Body: default" in app_window.provenance_label.text()
    assert app_window.status_panel.property("tone") == "warning"
    assert "Fallback estimate" in app_window.component_status_labels["body"].text()
    assert app_window.component_status_labels["body"].property("tone") == "warning"
    assert app_window.component_status_labels["left_hand"].property("tone") == "success"
    assert app_window.workflow_steps[2][1].property("stage") == "current"
    assert app_window.output_button.isEnabled()
    qtbot.mouseClick(app_window.output_button, Qt.MouseButton.LeftButton)
    assert opened == [expected.output_dir]
    qtbot.mouseClick(app_window.reset_button, Qt.MouseButton.LeftButton)
    assert cast(FakeView, app_window.view).resets == 1


def test_failed_run_can_retry_and_old_output_is_not_current(qtbot, tmp_path):
    outcomes = [result(tmp_path), ProcessingError(
        ProcessingErrorCode.NO_HAND_DETECTED, ProcessingPhase.RUNNING_INFERENCE, "no hand"
    ), result(tmp_path)]

    def processor(request, *, progress):
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    app_window = window(qtbot, tmp_path, processor)
    ready(app_window, photo(tmp_path))
    for expected_state in (AppState.SUCCEEDED, AppState.FAILED, AppState.SUCCEEDED):
        app_window.generate()
        assert not app_window.output_button.isEnabled()
        qtbot.waitUntil(lambda: not app_window.is_processing)
        assert app_window.controller.state.state is expected_state
        if expected_state is AppState.FAILED:
            assert not app_window.output_button.isEnabled()
            assert "NO_HAND_DETECTED" in app_window.status_label.text()


def test_corrupt_image_does_not_enable_generate(qtbot, tmp_path):
    app_window = window(qtbot, tmp_path, lambda *args, **kwargs: result(tmp_path))
    broken = tmp_path / "broken.png"
    broken.write_bytes(b"not an image")
    app_window.symbol_input.setText("B")
    app_window.select_image(broken)
    assert not app_window.generate_button.isEnabled()
    assert "image" in app_window.error_label.text().lower()
    assert app_window.error_label.isVisible()


def test_render_failure_reports_saved_path_and_never_succeeds(qtbot, tmp_path):
    expected = result(tmp_path)
    app_window = window(qtbot, tmp_path, lambda *args, **kwargs: expected)
    cast(FakeView, app_window.view).error = RuntimeError("renderer unavailable")
    ready(app_window, photo(tmp_path))
    app_window.generate()
    qtbot.waitUntil(lambda: not app_window.is_processing)
    assert app_window.controller.state.state is AppState.FAILED
    assert app_window.controller.state.error is not None
    assert app_window.controller.state.error.code is ProcessingErrorCode.RENDERING_FAILED
    assert app_window.controller.state.error.phase is ProcessingPhase.RENDERING_RESULT
    assert str(expected.output_dir) in app_window.error_label.text()
    assert not app_window.output_button.isEnabled()


def test_close_waits_for_worker_then_releases_thread(qtbot, tmp_path):
    started, release = Event(), Event()

    def processor(request, *, progress):
        started.set()
        assert release.wait(5)
        return result(tmp_path)

    app_window = window(qtbot, tmp_path, processor)
    ready(app_window, photo(tmp_path))
    app_window.generate()
    try:
        qtbot.waitUntil(started.is_set)
        app_window.close()
        assert app_window.is_processing
        assert app_window.isVisible()
    finally:
        release.set()
    qtbot.waitUntil(lambda: not app_window.is_processing)
    qtbot.waitUntil(lambda: not app_window.isVisible())
    assert app_window.view.skeleton is None


def test_output_folder_failure_keeps_saved_result(qtbot, tmp_path):
    expected = result(tmp_path)
    app_window = window(
        qtbot, tmp_path, lambda *args, **kwargs: expected,
        folder_opener=lambda path: False,
    )
    ready(app_window, photo(tmp_path))
    app_window.generate()
    qtbot.waitUntil(lambda: not app_window.is_processing)
    app_window.open_output()
    assert "Could not open" in app_window.error_label.text()
    assert app_window.error_label.isVisible()
    assert app_window.controller.state.result is expected


def generated_window(qtbot, tmp_path, **kwargs):
    expected = result(tmp_path)
    write_schema3_sample(documents_from_skeleton(expected.skeleton), expected.output_dir)
    app_window = window(qtbot, tmp_path, lambda request, progress: expected, **kwargs)
    assert not app_window.editor_panel.edit_toggle.isEnabled()
    ready(app_window, photo(tmp_path))
    app_window.generate()
    qtbot.waitUntil(lambda: not app_window.is_processing)
    return app_window


def test_successful_generation_enables_hierarchical_edit_and_validation(qtbot, tmp_path):
    app_window = generated_window(qtbot, tmp_path)
    view = cast(FakeView, app_window.view)
    assert app_window.editor_panel.edit_toggle.isEnabled()
    assert not view.edit_mode
    assert not app_window.editor_panel.edit_controls.isVisible()
    assert not app_window.editor_panel.x_input.isEnabled()
    app_window.editor_panel.edit_toggle.setChecked(True)
    assert app_window.editor_panel.edit_controls.isVisible()
    app_window._move_selected_to(Vec3(-0.4, 1.2, 0.1))
    session = app_window.editor_session
    assert session is not None and session.is_dirty
    assert session.current.body.left_shoulder == Vec3(-0.4, 1.2, 0.1)
    assert session.current.right_hand == session.original.right_hand
    assert session.current.left_hand != session.original.left_hand
    assert view.skeleton == session.current
    assert view.selected_joint == session.selected
    assert view.camera_fits == 1
    assert app_window.editor_panel.x_input.value() == -0.4
    assert app_window.editor_panel.undo_button.isEnabled()
    assert "Valid Schema 3.0" in app_window.editor_panel.validation_label.text()
    session.mark_saved()  # Avoid an interactive close prompt in test cleanup.


def test_label_change_keeps_previous_scene_but_disables_stale_editing(qtbot, tmp_path):
    app_window = generated_window(qtbot, tmp_path)
    previous_scene = app_window.view.skeleton

    app_window.symbol_input.setText("C")

    assert app_window.view.skeleton is previous_scene
    assert app_window.editor_session is not None
    assert not app_window.editor_panel.edit_toggle.isEnabled()
    assert not app_window.preview_svg_button.isEnabled()
    assert app_window.workflow_steps[1][1].property("stage") == "current"
    assert app_window.workflow_steps[2][1].property("stage") == "upcoming"


class AutoSvgDialog:
    def __init__(self, skeleton, camera, *, allow_export, parent):
        self.allow_export = allow_export
        self.export_options = AssetExportOptions(
            hand='both',
            variant=None,
            licence='CC-BY-4.0',
            consultant_status='pending',
            consultant_id=None,
            pipeline_version='0.1.0',
            pose_dataset_version='test-v1',
        ) if allow_export else None

    def exec(self):
        return (
            QDialog.DialogCode.Accepted
            if self.allow_export
            else QDialog.DialogCode.Rejected
        )


def test_svg_preview_and_export_require_a_saved_reviewed_source(qtbot, tmp_path):
    app_window = generated_window(
        qtbot,
        tmp_path,
        svg_dialog_factory=AutoSvgDialog,
    )

    assert app_window.preview_svg_button.isEnabled()
    assert not app_window.export_svg_button.isEnabled()
    assert app_window.preview_svg()
    assert app_window.save_reviewed()
    assert app_window.export_svg_button.isEnabled()
    assert app_window.export_svg()

    source = app_window._asset_source_dir
    assert source is not None
    assert (source / 'assets' / 'bsl-b-static-both.svg').is_file()
    assert (source / 'assets' / 'manifest.json').is_file()
    assert 'SVG saved to:' in app_window.status_label.text()
    assert 'Manifest:' in app_window.output_label.text()


@pytest.mark.parametrize("button_index", range(6))
def test_external_coordinate_buttons_immediately_refresh_scene_and_support_undo(
    qtbot, tmp_path, button_index,
):
    app_window = generated_window(qtbot, tmp_path)
    panel = app_window.editor_panel
    assert all(not button.isEnabled() for button in panel.coordinate_buttons)
    panel.edit_toggle.click()
    before = editing_session(app_window).current
    ref = editing_session(app_window).selected
    start = joint_position(before, ref)
    qtbot.mouseClick(panel.coordinate_buttons[button_index], Qt.MouseButton.LeftButton)
    current = editing_session(app_window).current
    position = joint_position(current, ref)
    axis = "xyz"[button_index // 2]
    direction = 1 if button_index % 2 == 0 else -1
    expected = round(getattr(start, axis), 4) + direction * 0.001
    assert getattr(position, axis) == pytest.approx(expected)
    assert app_window.view.skeleton == current
    assert editing_session(app_window).edit_count == 1
    panel.undo_button.click()
    assert app_window.view.skeleton == before
    panel.browse_toggle.click()
    assert all(not button.isEnabled() for button in panel.coordinate_buttons)


def test_selection_coordinates_depth_and_undo_keep_scene_in_sync(qtbot, tmp_path):
    app_window = generated_window(qtbot, tmp_path)
    panel, view = app_window.editor_panel, cast(FakeView, app_window.view)
    panel.edit_toggle.setChecked(True)
    ref = JointRef(JointComponent.LEFT_HAND, 8)
    view.joint_selected.emit(ref)
    assert editing_session(app_window).selected == ref
    assert panel.joint_combo.currentData() == ref
    start = joint_position(editing_session(app_window).current, ref)
    panel.x_input.setValue(start.x + 0.1)
    panel.x_input.editingFinished.emit()
    assert joint_position(editing_session(app_window).current, ref).x == panel.x_input.value()
    panel.depth_slider.setValue(100)
    point = joint_position(editing_session(app_window).current, ref)
    assert abs(point.x - (panel.x_input.value())) < 1e-4
    assert abs(point.z - (start.z - 0.08)) < 1e-9
    assert editing_session(app_window).edit_count == 2
    assert panel.depth_slider.value() == 0
    qtbot.mouseClick(panel.undo_button, Qt.MouseButton.LeftButton)
    assert editing_session(app_window).edit_count == 1
    assert joint_position(editing_session(app_window).current, ref).z == start.z
    assert view.skeleton == editing_session(app_window).current
    qtbot.mouseClick(panel.reset_button, Qt.MouseButton.LeftButton)
    assert editing_session(app_window).current == editing_session(app_window).original
    assert not editing_session(app_window).is_dirty
    assert view.camera_fits == 1


def test_drag_is_one_undo_and_failed_preview_restores_gesture_start(qtbot, tmp_path):
    app_window = generated_window(qtbot, tmp_path)
    view = cast(FakeView, app_window.view)
    app_window.editor_panel.edit_toggle.setChecked(True)
    original = editing_session(app_window).current
    ref = JointRef(JointComponent.BODY, 15)
    view.gesture_started.emit(ref)
    view.gesture_previewed.emit(Vec3(0.1, 0, 0))
    view.gesture_previewed.emit(Vec3(0.2, 0, 0))
    assert editing_session(app_window).edit_count == 0
    view.gesture_finished.emit()
    assert editing_session(app_window).edit_count == 1
    app_window.editor_panel.undo_button.click()
    assert editing_session(app_window).current == original
    view.gesture_started.emit(ref)
    view.gesture_previewed.emit(Vec3(0.1, 0, 0))
    view.refresh_error = RuntimeError("preview unavailable")
    view.gesture_previewed.emit(Vec3(0.3, 0, 0))
    assert editing_session(app_window).current == original
    assert view.skeleton == original
    assert not editing_session(app_window).is_dirty
    assert not editing_session(app_window).can_undo
    assert "preview unavailable" in app_window.error_label.text()
    view.gesture_finished.emit()
    assert editing_session(app_window).edit_count == 0


@pytest.mark.parametrize("cursor_delta", [0.0, 1e-8], ids=["stationary-click", "tiny-move"])
def test_real_mouse_gesture_preserves_noop_history_without_losing_tiny_movement(
    qtbot, tmp_path, cursor_delta,
):
    from pyvistaqt import QtInteractor

    view = SkeletonView(off_screen=False)
    app_window = generated_window(qtbot, tmp_path, view=view)
    app_window.editor_panel.edit_toggle.setChecked(True)
    plotter = cast(QtInteractor, view.interactor)
    plotter.camera_position = [(1.5, 1.2, -3), (0, 0.3, 0), (0, 1, 0)]
    plotter.render()
    original = editing_session(app_window).current
    wrist = original.body.left_wrist
    display = DisplayProjector(plotter.renderer).world_to_display(wrist)
    ratio = view.interactor.devicePixelRatioF()
    press = QPointF(display.x / ratio, view.interactor.height() - display.y / ratio - 1)
    release = press + QPointF(cursor_delta, 0)
    clipping = plotter.camera.clipping_range
    QApplication.sendEvent(view.interactor, QMouseEvent(
        QEvent.Type.MouseButtonPress, press, press, Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
    ))
    # Use MainWindow's actual begin_gesture + immediate refresh callback.
    assert editing_session(app_window).selected == JointRef(JointComponent.BODY, 15)
    assert editing_session(app_window).current == original
    assert plotter.camera.clipping_range != clipping
    QApplication.sendEvent(view.interactor, QMouseEvent(
        QEvent.Type.MouseButtonRelease, release, release, Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
    ))

    session = editing_session(app_window)
    if cursor_delta == 0:
        assert (session.edit_count, session.can_undo, session.is_dirty) == (0, False, False)
        assert session.current == original
    else:
        assert (session.edit_count, session.can_undo, session.is_dirty) == (1, True, True)
        changed = session.current.body.left_wrist
        assert 0 < max(abs(value - start) for value, start in zip(
            (changed.x, changed.y, changed.z), (wrist.x, wrist.y, wrist.z), strict=True,
        )) < 1e-9
        app_window.editor_panel.undo_button.click()
        assert editing_session(app_window).current == original
        assert not editing_session(app_window).can_undo
    assert view.skeleton == original
    app_window.close()


@pytest.mark.parametrize("camera_change,phase", [
    ("shortcut", "before-move"),
    ("shortcut", "before-release"),
    ("azimuth", "before-flush"),
    ("roll", "before-release"),
])
def test_real_camera_change_cancels_joint_drag_without_committing(
    qtbot, tmp_path, camera_change, phase,
):
    from pyvistaqt import QtInteractor

    view = SkeletonView(off_screen=False)
    app_window = generated_window(qtbot, tmp_path, view=view)
    app_window.editor_panel.edit_toggle.setChecked(True)
    plotter = cast(QtInteractor, view.interactor)
    if camera_change != "shortcut":
        plotter.camera_position = [(1.5, 1.2, -3), (0, 0.3, 0), (0, 1, 0)]
    plotter.render()
    original = editing_session(app_window).current
    display = DisplayProjector(plotter.renderer).world_to_display(original.body.left_wrist)
    ratio = view.interactor.devicePixelRatioF()
    press = QPointF(display.x / ratio, view.interactor.height() - display.y / ratio - 1)
    previews, cancellations, finishes = [], [], []
    view.gesture_previewed.connect(previews.append)
    view.gesture_cancelled.connect(lambda: cancellations.append(True))
    view.gesture_finished.connect(lambda: finishes.append(True))

    def send(kind, position, button, buttons):
        QApplication.sendEvent(view.interactor, QMouseEvent(
            kind, position, position, button, buttons, Qt.KeyboardModifier.NoModifier,
        ))

    send(QEvent.Type.MouseButtonPress, press, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
    assert editing_session(app_window).selected == JointRef(JointComponent.BODY, 15)
    if phase == "before-release":
        send(QEvent.Type.MouseMove, press + QPointF(20, 0),
             Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
        qtbot.waitUntil(lambda: len(previews) == 1)
        assert editing_session(app_window).current != original
    if phase != "before-move":
        send(QEvent.Type.MouseMove, press + QPointF(25, 0),
             Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
    preview_count = len(previews)
    before = plotter.camera.copy()
    if camera_change == "shortcut":
        qtbot.keyClick(view.interactor, Qt.Key.Key_V)
    elif camera_change == "azimuth":
        plotter.camera.azimuth += 10
    else:
        plotter.camera.roll += 10
    assert (plotter.camera.direction, plotter.camera.up) != (before.direction, before.up)
    if phase == "before-flush":
        qtbot.wait(45)
    if phase == "before-move":
        send(QEvent.Type.MouseMove, press + QPointF(1, 0),
             Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
    # Returning to the exact press coordinate must still cancel a changed view.
    release = press if camera_change == "roll" else press + QPointF(1, 0)
    send(QEvent.Type.MouseButtonRelease, release,
         Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)
    qtbot.wait(45)

    session = editing_session(app_window)
    assert (session.edit_count, session.can_undo, session.is_dirty) == (0, False, False), (
        session.current.body.left_wrist, app_window.editor_panel.validation_label.text(),
        app_window.editor_panel.save_button.isEnabled(),
    )
    assert session.current == view.skeleton == original
    assert len(previews) == preview_count
    assert cancellations == [True] and finishes == []
    assert app_window.editor_panel.save_button.isEnabled()
    # The shortcut continues to work after cancellation, without creating edits.
    plotter.camera_position = [(1.5, 1.2, -3), (0, 0.3, 0), (0, 1, 0)]
    before = plotter.camera.direction
    qtbot.keyClick(view.interactor, Qt.Key.Key_V)
    assert plotter.camera.direction != before
    assert editing_session(app_window).current == original
    app_window.close()


def test_invalid_geometry_disables_save_until_undo(qtbot, tmp_path):
    app_window = generated_window(qtbot, tmp_path)
    panel = app_window.editor_panel
    panel.edit_toggle.setChecked(True)
    ref = JointRef(JointComponent.LEFT_HAND, 8)
    panel.joint_selected.emit(ref)
    target = editing_session(app_window).current.left_hand.landmarks[7]
    panel.target_changed.emit(ref, target)
    assert editing_session(app_window).current.left_hand.landmarks[8] == target
    assert not panel.save_button.isEnabled()
    assert "Valid Schema 3.0" not in panel.validation_label.text()
    panel.undo_button.click()
    assert panel.save_button.isEnabled()
    assert "Valid Schema 3.0" in panel.validation_label.text()


@pytest.mark.parametrize(
    "component,landmark_id", [(JointComponent.BODY, 13), (JointComponent.LEFT_HAND, 8)]
)
def test_real_renderer_keeps_invalid_preview_and_strict_save_rejects_it(
    qtbot, tmp_path, component, landmark_id,
):
    from pyvistaqt import QtInteractor

    view = SkeletonView(off_screen=False)
    app_window = generated_window(qtbot, tmp_path, view=view)
    panel = app_window.editor_panel
    panel.edit_toggle.setChecked(True)
    ref = JointRef(component, landmark_id)
    panel.joint_selected.emit(ref)
    original = editing_session(app_window).current
    plotter = cast(QtInteractor, view.interactor)
    before_camera = plotter.camera.copy()
    before_count = len(plotter.actors)
    target = original.body.left_shoulder if component is JointComponent.BODY else (
        original.left_hand.landmarks[7]
    )

    panel.target_changed.emit(ref, target)

    session = editing_session(app_window)
    assert joint_position(session.current, ref) == target
    assert view.skeleton == session.current
    assert session.is_dirty and session.edit_count == 1
    assert not panel.save_button.isEnabled()
    assert "DEGENERATE_GEOMETRY" in panel.validation_label.text()
    assert "Could not update joints" not in app_window.error_label.text()
    assert len(plotter.actors) == before_count - 1
    assert len([name for name in plotter.actors if name.endswith("-points")]) == 3
    before_camera.clipping_range = plotter.camera.clipping_range
    assert plotter.camera == before_camera
    source = app_window.controller.state.current_output_dir
    assert source is not None
    with pytest.raises(ReviewedOutputError) as caught:
        save_reviewed_version(ReviewedSaveRequest(source, session.current, session.edit_count))
    assert isinstance(caught.value.cause, Schema3Error)
    assert caught.value.cause.code is Schema3ErrorCode.DEGENERATE_GEOMETRY
    assert not list(source.parent.glob(f"{source.name}_reviewed_*"))
    panel.undo_button.click()
    assert panel.save_button.isEnabled()
    assert view.skeleton == original
    assert len(plotter.actors) == before_count
    app_window.close()


def test_real_renderer_failure_rolls_back_entire_gesture(qtbot, tmp_path, monkeypatch):
    import schema3_viewer.renderer as renderer_module

    view = SkeletonView(off_screen=False)
    app_window = generated_window(qtbot, tmp_path, view=view)
    app_window.editor_panel.edit_toggle.setChecked(True)
    original = editing_session(app_window).current
    ref = JointRef(JointComponent.BODY, 15)
    view.gesture_started.emit(ref)
    view.gesture_previewed.emit(Vec3(0.1, 0, 0))
    assert view.skeleton != original
    connection_mesh = renderer_module._connection_mesh

    def fail_once(*args, **kwargs):
        monkeypatch.setattr(renderer_module, "_connection_mesh", connection_mesh)
        raise RuntimeError("injected VTK geometry failure")

    monkeypatch.setattr(renderer_module, "_connection_mesh", fail_once)
    view.gesture_previewed.emit(Vec3(0.2, 0, 0))
    session = editing_session(app_window)
    assert session.current == original
    assert view.skeleton == original
    assert session.edit_count == 0 and not session.can_undo and not session.is_dirty
    assert "injected VTK geometry failure" in app_window.error_label.text()
    assert app_window.editor_panel.save_button.isEnabled()
    app_window.close()


@pytest.mark.parametrize("wrist_x", [-4.99, 4.99])
def test_descendant_coordinate_overflow_disables_reviewed_save(qtbot, tmp_path, wrist_x):
    app_window = generated_window(qtbot, tmp_path)
    panel = app_window.editor_panel
    panel.edit_toggle.setChecked(True)
    ref = JointRef(JointComponent.BODY, 15)
    panel.joint_selected.emit(ref)
    panel.x_input.setValue(wrist_x)
    panel.x_input.editingFinished.emit()
    session = editing_session(app_window)
    assert session.current.body.left_wrist.x == pytest.approx(wrist_x)
    assert any(abs(point.x) > 5 for point in session.current.left_hand.landmarks)
    assert app_window.view.skeleton == session.current
    assert not panel.save_button.isEnabled()
    assert "INVALID_COORDINATE" in panel.validation_label.text()
    assert app_window.save_reviewed() is False
    panel.undo_button.click()
    assert panel.save_button.isEnabled()
    assert editing_session(app_window).current == session.original


def generated_dirty_window(qtbot, tmp_path, **kwargs):
    app_window = generated_window(qtbot, tmp_path, **kwargs)
    app_window.editor_panel.edit_toggle.setChecked(True)
    app_window._move_selected_to(Vec3(-0.4, 1.2, 0.1))
    assert editing_session(app_window).is_dirty
    return app_window


def test_save_reviewed_reloads_scene_marks_clean_and_opens_reviewed_folder(qtbot, tmp_path):
    opened, reloaded = [], []

    def saver(request):
        saved = save_reviewed_version(request)
        reloaded.append(saved.skeleton)
        return saved

    app_window = generated_dirty_window(
        qtbot, tmp_path, folder_opener=opened.append, reviewed_saver=saver
    )
    inferred = app_window.controller.state.result
    assert inferred is not None
    provenance = app_window.provenance_label.text()
    source_before = {path.name: path.read_bytes() for path in inferred.output_dir.iterdir()}
    qtbot.mouseClick(app_window.editor_panel.save_button, Qt.MouseButton.LeftButton)
    assert not editing_session(app_window).is_dirty
    reviewed = Path(app_window.output_label.text().removeprefix("Saved to: "))
    assert reviewed.name.count("_reviewed_") == 1
    assert load_sign_skeleton(reviewed) == app_window.view.skeleton
    assert app_window.view.skeleton is reloaded[-1]
    assert editing_session(app_window).current == reloaded[-1]
    assert app_window.controller.state.result is inferred
    assert app_window.provenance_label.text() == provenance
    assert "Reviewed version saved to:" in app_window.status_label.text()
    assert cast(FakeView, app_window.view).camera_fits == 1
    qtbot.mouseClick(app_window.output_button, Qt.MouseButton.LeftButton)
    assert opened == [reviewed]
    assert {path.name: path.read_bytes() for path in inferred.output_dir.iterdir()} == source_before
    app_window.editor_panel.undo_button.click()
    assert editing_session(app_window).is_dirty
    app_window.editor_panel.save_button.click()
    current_output = app_window.controller.state.current_output_dir
    assert current_output is not None and current_output.name.count("_reviewed_") == 1


def transition(app_window, action, tmp_path):
    if action == "select_image":
        next_path = tmp_path / "next.png"
        next_path.write_bytes(photo(tmp_path).read_bytes())
        app_window.select_image(next_path)
    elif action == "generate":
        app_window.generate()
    else:
        app_window.close()


@pytest.mark.parametrize("action", ["select_image", "generate", "close"])
def test_cancel_preserves_dirty_session_and_stops_transition(action, qtbot, tmp_path):
    app_window = generated_dirty_window(
        qtbot, tmp_path, unsaved_prompt=lambda: main_window.UnsavedChoice.CANCEL
    )
    before, state = editing_session(app_window).current, app_window.controller.state
    transition(app_window, action, tmp_path)
    assert editing_session(app_window).current == before
    assert editing_session(app_window).is_dirty
    assert app_window.controller.state == state
    assert not app_window.is_processing
    assert app_window.isVisible()
    editing_session(app_window).mark_saved()


@pytest.mark.parametrize("action", ["select_image", "generate", "close"])
@pytest.mark.parametrize("choice", ["SAVE", "DISCARD"])
def test_save_or_discard_allows_transition(action, choice, qtbot, tmp_path):
    saves = []

    def saver(request):
        saved = save_reviewed_version(request)
        saves.append(saved)
        return saved

    app_window = generated_dirty_window(
        qtbot, tmp_path, unsaved_prompt=lambda: main_window.UnsavedChoice[choice],
        reviewed_saver=saver,
    )
    before = editing_session(app_window).current
    transition(app_window, action, tmp_path)
    if choice == "SAVE":
        assert len(saves) == 1
        assert load_sign_skeleton(saves[0].output_dir) == before
    else:
        assert not saves
    if action == "select_image":
        image_path = app_window.controller.state.image_path
        assert image_path is not None and image_path.name == "next.png"
        assert app_window.editor_session is None
        assert not app_window.editor_panel.edit_toggle.isEnabled()
    elif action == "generate":
        assert app_window.is_processing
        assert not app_window.editor_panel.save_button.isEnabled()
        qtbot.waitUntil(lambda: not app_window.is_processing)
        assert not editing_session(app_window).is_dirty
    else:
        assert not app_window.isVisible()


@pytest.mark.parametrize("action", ["select_image", "generate", "close"])
def test_failed_save_stops_transition_and_keeps_dirty_state(action, qtbot, tmp_path):
    def failed_saver(request):
        raise OSError("disk full")

    app_window = generated_dirty_window(
        qtbot, tmp_path, unsaved_prompt=lambda: main_window.UnsavedChoice.SAVE,
        reviewed_saver=failed_saver,
    )
    before, state = editing_session(app_window).current, app_window.controller.state
    transition(app_window, action, tmp_path)
    assert editing_session(app_window).current == before
    assert editing_session(app_window).is_dirty
    assert app_window.controller.state == state
    assert "disk full" in app_window.error_label.text()
    assert app_window.isVisible() and not app_window.is_processing
    editing_session(app_window).mark_saved()


def test_save_render_failure_keeps_dirty_and_original_output(qtbot, tmp_path):
    app_window = generated_dirty_window(qtbot, tmp_path)
    before = editing_session(app_window).current
    source = app_window.controller.state.current_output_dir
    cast(FakeView, app_window.view).refresh_error = RuntimeError("saved render unavailable")
    app_window.editor_panel.save_button.click()
    assert editing_session(app_window).is_dirty
    assert editing_session(app_window).current == before
    assert app_window.view.skeleton == before
    assert app_window.controller.state.current_output_dir == source
    assert "saved render unavailable" in app_window.error_label.text()


def test_invalid_or_cancelled_image_selection_does_not_prompt(qtbot, tmp_path):
    prompts = []
    app_window = generated_dirty_window(
        qtbot, tmp_path,
        unsaved_prompt=lambda: prompts.append(True) or main_window.UnsavedChoice.CANCEL,
    )
    before = app_window.controller.state
    corrupt = tmp_path / "broken.png"
    corrupt.write_bytes(b"invalid image")
    for path in (None, tmp_path / "missing.png", corrupt):
        app_window.select_image(path)
    assert not prompts
    assert app_window.controller.state == before
    assert editing_session(app_window).is_dirty
    editing_session(app_window).mark_saved()


def test_active_drag_cannot_save_until_committed(qtbot, tmp_path):
    app_window = generated_dirty_window(qtbot, tmp_path)
    view = cast(FakeView, app_window.view)
    view.gesture_started.emit(JointRef(JointComponent.BODY, 15))
    view.gesture_previewed.emit(Vec3(0.1, 0, 0))
    assert not app_window.editor_panel.save_button.isEnabled()
    assert not app_window.save_reviewed()
    assert not list(tmp_path.glob('*_reviewed_*'))
    view.gesture_finished.emit()
    assert app_window.editor_panel.save_button.isEnabled()
    assert app_window.save_reviewed()
    assert not editing_session(app_window).is_dirty


def test_failed_coordinate_render_preserves_undo_and_selection(qtbot, tmp_path):
    app_window = generated_dirty_window(qtbot, tmp_path)
    before = editing_session(app_window).current
    ref = editing_session(app_window).selected
    view = cast(FakeView, app_window.view)
    view.refresh_error = RuntimeError("coordinate render unavailable")
    app_window._move_selected_to(Vec3(-0.5, 1.3, 0.2))
    assert editing_session(app_window).current == before
    assert editing_session(app_window).edit_count == 1
    assert view.skeleton == before and view.selected_joint == ref
    assert app_window.editor_panel.x_input.value() == -0.4
    app_window.editor_panel.undo_button.click()
    assert editing_session(app_window).current == editing_session(app_window).original


def test_swap_reset_and_cancelled_drag_keep_controls_and_scene_consistent(qtbot, tmp_path):
    app_window = generated_dirty_window(qtbot, tmp_path)
    panel, view = app_window.editor_panel, cast(FakeView, app_window.view)
    before = editing_session(app_window).current
    panel.swap_button.click()
    assert editing_session(app_window).edit_count == 2
    assert view.skeleton == editing_session(app_window).current
    assert panel.validation_label.text() == "Valid Schema 3.0"
    panel.undo_button.click()
    assert editing_session(app_window).current == before
    view.gesture_started.emit(JointRef(JointComponent.BODY, 15))
    view.gesture_previewed.emit(Vec3(0.2, 0, 0))
    panel.browse_toggle.click()
    assert editing_session(app_window).current == before
    assert view.skeleton == before and not view.edit_mode
    panel.target_changed.emit(JointRef(JointComponent.BODY, 15), Vec3(1, 1, 1))
    assert editing_session(app_window).current == before
    panel.edit_toggle.setChecked(True)
    panel.reset_button.click()
    assert not editing_session(app_window).is_dirty
    assert view.camera_fits == 1


def test_worker_shutdown_does_not_prompt_again(qtbot, tmp_path):
    app_window = generated_dirty_window(qtbot, tmp_path)
    prompts = []
    started, release = Event(), Event()

    def processor(request, *, progress=None):
        started.set()
        assert release.wait(5)
        return result(tmp_path)

    app_window._processor = processor
    app_window._unsaved_prompt = lambda: prompts.append(True) or main_window.UnsavedChoice.DISCARD
    app_window.generate()
    try:
        qtbot.waitUntil(started.is_set)
        assert len(prompts) == 1
        app_window.close()
        assert app_window.isVisible() and app_window.is_processing
        assert len(prompts) == 1
    finally:
        release.set()
    qtbot.waitUntil(lambda: not app_window.is_processing)
    qtbot.waitUntil(lambda: not app_window.isVisible())
    assert len(prompts) == 1


def test_failed_selection_preserves_session_and_visible_joint(qtbot, tmp_path):
    app_window = generated_window(qtbot, tmp_path)
    view = cast(FakeView, app_window.view)
    before = editing_session(app_window).selected
    view.selection_error = RuntimeError("highlight unavailable")
    app_window.editor_panel.joint_combo.setCurrentIndex(4)
    assert editing_session(app_window).selected == before
    assert app_window.editor_panel.joint_combo.currentData() == before
    assert view.selected_joint == before
    assert "highlight unavailable" in app_window.error_label.text()


def test_generation_highlight_failure_does_not_create_an_edit_session(qtbot, tmp_path):
    expected = result(tmp_path)
    app_window = window(qtbot, tmp_path, lambda request, progress: expected)
    ready(app_window, photo(tmp_path))
    cast(FakeView, app_window.view).selection_error = RuntimeError("highlight unavailable")
    app_window.generate()
    qtbot.waitUntil(lambda: not app_window.is_processing)
    assert app_window.controller.state.state is AppState.FAILED
    assert app_window.editor_session is None
    assert not app_window.editor_panel.edit_toggle.isEnabled()
    assert "highlight unavailable" in app_window.error_label.text()


def focus_coordinate(qtbot, app_window):
    app_window.editor_panel.edit_toggle.setChecked(True)
    app_window.activateWindow()
    control = app_window.editor_panel.x_input
    control.setFocus(Qt.FocusReason.OtherFocusReason)
    qtbot.waitUntil(control.hasFocus)
    return control


@pytest.mark.parametrize("action", ["select_image", "generate", "close"])
@pytest.mark.parametrize("previously_saved", [False, True])
def test_pending_coordinate_is_committed_before_cancel_guard(
    action, previously_saved, qtbot, tmp_path
):
    prompts, targets = [], []
    app_window = generated_window(
        qtbot, tmp_path,
        unsaved_prompt=lambda: prompts.append(editing_session(app_window).current)
        or main_window.UnsavedChoice.CANCEL,
    )
    if previously_saved:
        assert app_window.save_reviewed()
    control = focus_coordinate(qtbot, app_window)
    before = app_window.controller.state
    app_window.editor_panel.target_changed.connect(lambda *args: targets.append(args))
    control.selectAll()
    qtbot.keyClicks(control, "-0.4")
    assert control.hasFocus()
    assert not editing_session(app_window).is_dirty
    assert targets == []
    transition(app_window, action, tmp_path)
    assert len(prompts) == 1
    assert prompts[0].body.left_shoulder.x == -0.4
    assert app_window.isVisible() and not app_window.is_processing
    assert app_window.controller.state == before
    assert editing_session(app_window).is_dirty
    assert app_window.view.skeleton == editing_session(app_window).current
    control.clearFocus()
    assert len(targets) == 1
    assert editing_session(app_window).edit_count == 1
    editing_session(app_window).mark_saved()


@pytest.mark.parametrize("action", ["select_image", "generate", "close"])
def test_pending_coordinate_failed_save_stops_transition(action, qtbot, tmp_path):
    requests = []

    def failed_saver(request):
        requests.append(request)
        raise OSError("disk full")

    app_window = generated_window(
        qtbot, tmp_path, reviewed_saver=failed_saver,
        unsaved_prompt=lambda: main_window.UnsavedChoice.SAVE,
    )
    control = focus_coordinate(qtbot, app_window)
    before = app_window.controller.state
    control.selectAll()
    qtbot.keyClicks(control, "-0.4")
    assert control.hasFocus() and not editing_session(app_window).is_dirty
    transition(app_window, action, tmp_path)
    assert len(requests) == 1
    assert requests[0].skeleton.body.left_shoulder.x == -0.4
    assert app_window.controller.state == before
    assert app_window.isVisible() and not app_window.is_processing
    assert editing_session(app_window).is_dirty
    assert editing_session(app_window).edit_count == 1
    assert "disk full" in app_window.error_label.text()
    control.clearFocus()
    editing_session(app_window).mark_saved()


@pytest.mark.parametrize("joint_index", [0, 16])
def test_unchanged_focused_coordinate_does_not_prompt_on_close(joint_index, qtbot, tmp_path):
    prompts = []
    app_window = generated_window(
        qtbot, tmp_path,
        unsaved_prompt=lambda: prompts.append(True) or main_window.UnsavedChoice.CANCEL,
    )
    app_window.editor_panel.joint_combo.setCurrentIndex(joint_index)
    focus_coordinate(qtbot, app_window)
    app_window.close()
    assert not prompts
    assert not app_window.isVisible()
    assert not editing_session(app_window).is_dirty
    assert editing_session(app_window).edit_count == 0


def test_mouse_generate_untouched_fingertip_does_not_prompt_or_edit(qtbot, tmp_path):
    prompts, targets = [], []
    app_window = generated_window(
        qtbot, tmp_path,
        unsaved_prompt=lambda: prompts.append(True) or main_window.UnsavedChoice.CANCEL,
    )
    app_window.editor_panel.joint_combo.setCurrentIndex(16)
    control = focus_coordinate(qtbot, app_window)
    app_window.editor_panel.target_changed.connect(lambda *args: targets.append(args))
    assert control.hasFocus() and not editing_session(app_window).is_dirty
    qtbot.mouseClick(app_window.generate_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: not app_window.is_processing)
    assert not prompts
    assert not targets
    assert app_window.controller.state.state is AppState.SUCCEEDED
    assert not editing_session(app_window).is_dirty
    assert editing_session(app_window).edit_count == 0


def test_missing_image_error_is_visible_after_empty_label_was_hidden(qtbot, tmp_path):
    app_window = window(qtbot, tmp_path, lambda *args, **kwargs: result(tmp_path))
    assert not app_window.error_label.isVisible()
    app_window.select_image(tmp_path / "missing.png")
    assert app_window.error_label.isVisible()
    assert "supported image" in app_window.error_label.text()


def test_reset_camera_error_is_visible_after_empty_label_was_hidden(
    qtbot, tmp_path, monkeypatch,
):
    app_window = generated_window(qtbot, tmp_path)
    assert not app_window.error_label.isVisible()

    def fail_reset():
        raise RuntimeError("camera unavailable")

    monkeypatch.setattr(app_window.view, "reset_camera", fail_reset)
    app_window.reset_button.click()
    assert app_window.error_label.isVisible()
    assert "camera unavailable" in app_window.error_label.text()


def test_svg_dialog_stays_readable_with_dark_system_palette(qtbot, tmp_path):
    from fingerspelling_asset_generator.svg_preview import SvgExportDialog

    app_window = generated_window(qtbot, tmp_path)
    dark = app_window.palette()
    dark.setColor(QPalette.ColorRole.Window, QColor("#202020"))
    app_window.setPalette(dark)
    dialog = SvgExportDialog(
        editing_session(app_window).current,
        app_window.view.camera_snapshot(),
        allow_export=False,
        parent=app_window,
    )
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    assert dialog.preview.renderer().isValid()
    assert dialog.grab().toImage().pixelColor(5, 5).lightness() > 200
