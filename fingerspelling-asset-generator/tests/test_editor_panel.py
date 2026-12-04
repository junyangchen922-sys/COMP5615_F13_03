import pytest
from cv_experiment.schema3 import Vec3, default_sign_skeleton
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QStyle, QStyleOptionSlider

from fingerspelling_asset_generator.editor_panel import JointEditorPanel
from fingerspelling_asset_generator.joint_editor import (
    ALL_JOINTS,
    JointComponent,
    JointEditSession,
    JointRef,
)

WRIST = JointRef(JointComponent.BODY, 15)


def selected_panel(qtbot):
    panel = JointEditorPanel()
    qtbot.addWidget(panel)
    session = JointEditSession(default_sign_skeleton("BSL", "B"))
    session.select(WRIST)
    panel.show_session(session, None)
    return panel, session


def test_panel_is_disabled_without_session_and_exposes_all_fifty_joints(qtbot):
    panel = JointEditorPanel()
    qtbot.addWidget(panel)
    panel.show_session(None, None)
    assert not panel.edit_toggle.isEnabled()
    assert not panel.save_button.isEnabled()
    panel.show_session(JointEditSession(default_sign_skeleton("BSL", "B")), None)
    assert panel.edit_toggle.isEnabled()
    assert tuple(panel.joint_combo.itemData(i) for i in range(50)) == ALL_JOINTS
    assert panel.joint_combo.count() == 50
    assert not panel.x_input.isEnabled()


def test_modes_switch_by_mouse_and_keyboard_without_editing_the_skeleton(qtbot):
    panel, session = selected_panel(qtbot)
    panel.show()
    modes = []
    panel.edit_mode_changed.connect(modes.append)
    qtbot.mouseClick(panel.edit_toggle, Qt.MouseButton.LeftButton)
    assert panel.edit_toggle.isChecked() and not panel.browse_toggle.isChecked()
    assert "Right-drag" in panel.mode_hint.text()
    qtbot.mouseClick(panel.edit_toggle, Qt.MouseButton.LeftButton)
    assert modes == [True]  # An already selected segment stays selected.
    panel.browse_toggle.setFocus()
    qtbot.keyClick(panel.browse_toggle, Qt.Key.Key_Space)
    assert panel.browse_toggle.isChecked() and not panel.edit_toggle.isChecked()
    assert modes == [True, False]
    assert session.current == session.original
    panel.edit_toggle.click()
    modes.clear()
    panel.show_session(None, None)
    assert modes == []  # Session clearing is synchronization, not an editing intent.
    assert panel.browse_toggle.isChecked()
    assert not panel.edit_toggle.isEnabled() and not panel.browse_toggle.isEnabled()


def test_coordinate_commit_emits_one_world_target_and_does_not_mutate_session(qtbot):
    panel, session = selected_panel(qtbot)
    targets = []
    panel.target_changed.connect(lambda *args: targets.append(args))
    point = session.current.body.left_wrist
    panel.x_input.setValue(0.125)
    assert targets == []
    panel.x_input.editingFinished.emit()
    assert targets == [(WRIST, Vec3(0.125, round(point.y, 4), round(point.z, 4)))]
    assert session.current is session.original
    for control in (panel.x_input, panel.y_input, panel.z_input):
        assert (control.minimum(), control.maximum(), control.decimals()) == (-5.0, 5.0, 4)
        assert control.singleStep() == 0.001


def test_session_refresh_blocks_edit_signals_and_shows_full_validation(qtbot):
    panel, session = selected_panel(qtbot)
    emitted = []
    panel.joint_selected.connect(emitted.append)
    panel.target_changed.connect(lambda *args: emitted.append(args))
    panel.depth_changed.connect(lambda *args: emitted.append(args))
    session.move_to(WRIST, Vec3(0.125, 0.25, -0.5))
    panel.show_session(session, "[geometry] body.left_wrist: edge must be nonzero")
    assert emitted == []
    assert (panel.x_input.value(), panel.y_input.value(), panel.z_input.value()) == (
        0.125, 0.25, -0.5
    )
    assert panel.validation_label.text() == "[geometry] body.left_wrist: edge must be nonzero"
    assert not panel.save_button.isEnabled()
    assert panel.undo_button.isEnabled()
    panel.show_session(session, None)
    assert panel.validation_label.text() == "Valid Schema 3.0"
    assert panel.save_button.isEnabled()


def visible_depth_panel(qtbot):
    panel, session = selected_panel(qtbot)
    panel.resize(500, 600)
    panel.show()
    qtbot.waitExposed(panel)
    return panel, session


def slider_handle(slider):
    option = QStyleOptionSlider()
    slider.initStyleOption(option)
    return slider.style().subControlRect(
        QStyle.ComplexControl.CC_Slider, option, QStyle.SubControl.SC_SliderHandle, slider
    )


@pytest.mark.parametrize("key, metres", [(Qt.Key.Key_Right, 0.001), (Qt.Key.Key_PageDown, -0.01)])
def test_depth_keyboard_step_commits_metres_and_resets(qtbot, key, metres):
    panel, _ = visible_depth_panel(qtbot)
    emitted = []
    panel.depth_changed.connect(lambda *args: emitted.append(args))
    qtbot.keyClick(panel.depth_slider, key)
    assert emitted == [(WRIST, metres)]
    assert panel.depth_slider.value() == 0


def test_depth_track_click_commits_one_style_defined_step_and_resets(qtbot):
    panel, _ = visible_depth_panel(qtbot)
    emitted = []
    panel.depth_changed.connect(lambda *args: emitted.append(args))
    slider = panel.depth_slider
    handle = slider_handle(slider)
    track_point = QPoint((handle.right() + slider.width()) // 2, handle.center().y())
    qtbot.mousePress(slider, Qt.MouseButton.LeftButton, pos=track_point)
    if slider.isSliderDown():
        # Windows jumps directly to the track position and holds the handle;
        # Fusion performs a page step immediately without holding the handle.
        distance = slider.value() / 1000
        assert emitted == []
    else:
        distance = slider.pageStep() / 1000
    qtbot.mouseRelease(slider, Qt.MouseButton.LeftButton, pos=track_point)
    assert emitted == [(WRIST, distance)]
    assert slider.value() == 0


@pytest.mark.parametrize("endpoint, metres", [("right", 0.5), ("left", -0.5)])
def test_depth_handle_drag_commits_once_on_release_and_resets(qtbot, endpoint, metres):
    panel, _ = visible_depth_panel(qtbot)
    emitted = []
    panel.depth_changed.connect(lambda *args: emitted.append(args))
    slider = panel.depth_slider
    handle = slider_handle(slider)
    end = QPoint(slider.width() - 1 if endpoint == "right" else 0, handle.center().y())
    qtbot.mousePress(slider, Qt.MouseButton.LeftButton, pos=handle.center())
    qtbot.mouseMove(slider, end)
    assert slider.value() == int(metres * 1000)
    assert emitted == []
    qtbot.mouseRelease(slider, Qt.MouseButton.LeftButton, pos=end)
    assert emitted == [(WRIST, metres)]
    assert slider.value() == 0


def test_depth_selection_refresh_resets_without_committing(qtbot):
    panel, session = visible_depth_panel(qtbot)
    emitted = []
    selected = []
    panel.depth_changed.connect(lambda *args: emitted.append(args))
    panel.joint_selected.connect(selected.append)
    slider = panel.depth_slider
    assert slider.orientation() == Qt.Orientation.Horizontal
    handle = slider_handle(slider)
    end = QPoint(slider.width() - 1, handle.center().y())
    qtbot.mousePress(slider, Qt.MouseButton.LeftButton, pos=handle.center())
    qtbot.mouseMove(slider, end)
    assert slider.value() == 500
    assert emitted == []
    other = JointRef(JointComponent.RIGHT_HAND, 20)
    panel.joint_combo.setCurrentIndex(ALL_JOINTS.index(other))
    assert selected == [other]
    assert panel.depth_slider.value() == 0
    session.select(other)
    panel.show_session(session, None)
    qtbot.mouseRelease(slider, Qt.MouseButton.LeftButton, pos=end)
    assert emitted == []


def test_buttons_emit_intent_and_clear_session_disables_edits(qtbot):
    panel, session = selected_panel(qtbot)
    session.move_by(WRIST, Vec3(0.01, 0, 0))
    panel.show_session(session, None)
    for button, signal in (
        (panel.undo_button, panel.undo_requested),
        (panel.reset_button, panel.reset_requested),
        (panel.swap_button, panel.swap_requested),
        (panel.save_button, panel.save_requested),
    ):
        with qtbot.waitSignal(signal):
            button.click()
    with qtbot.waitSignal(panel.edit_mode_changed) as emitted:
        panel.edit_toggle.setChecked(True)
    assert emitted.args == [True]
    panel.show_session(None, None)
    assert not panel.edit_toggle.isChecked()
    for control in (panel.joint_combo, panel.x_input, panel.depth_slider, panel.undo_button):
        assert not control.isEnabled()


@pytest.mark.parametrize("edit", ["typed", "step"])
def test_coordinate_enter_then_natural_focus_loss_emits_one_intent(edit, qtbot):
    panel, session = visible_depth_panel(qtbot)
    panel.activateWindow()
    control = panel.x_input
    control.setFocus(Qt.FocusReason.OtherFocusReason)
    qtbot.waitUntil(control.hasFocus)
    targets = []
    panel.target_changed.connect(lambda *args: targets.append(args))
    if edit == "typed":
        control.selectAll()
        qtbot.keyClicks(control, "0.125")
        expected_x = 0.125
    else:
        expected_x = control.value() + 0.001
        qtbot.keyClick(control, Qt.Key.Key_Up)
    assert not targets
    qtbot.keyClick(control, Qt.Key.Key_Return)
    qtbot.mouseClick(panel.save_button, Qt.MouseButton.LeftButton)
    assert len(targets) == 1
    assert targets[0][0] == WRIST
    assert targets[0][1].x == pytest.approx(expected_x)
    assert not session.is_dirty


def test_external_step_commits_pending_text_once_and_keeps_keyboard_focus(qtbot):
    panel, _ = visible_depth_panel(qtbot)
    panel.activateWindow()
    control = panel.x_input
    control.setFocus()
    qtbot.waitUntil(control.hasFocus)
    targets = []
    panel.target_changed.connect(lambda *args: targets.append(args))
    control.selectAll()
    qtbot.keyClicks(control, "0.125")
    assert targets == []
    qtbot.mouseClick(panel.coordinate_buttons[0], Qt.MouseButton.LeftButton)
    assert control.hasFocus()
    assert len(targets) == 1
    assert targets[0][1].x == pytest.approx(0.126)
    qtbot.keyClick(control, Qt.Key.Key_Return)
    assert len(targets) == 1
    panel.coordinate_buttons[1].setFocus()
    qtbot.keyClick(panel.coordinate_buttons[1], Qt.Key.Key_Space)
    assert len(targets) == 2
    assert targets[-1][1].x == pytest.approx(0.125)


@pytest.mark.parametrize("button_index,limit", [(0, 5.0), (1, -5.0)])
def test_external_step_at_coordinate_limit_does_not_emit_another_edit(qtbot, button_index, limit):
    panel, _ = selected_panel(qtbot)
    panel.x_input.setValue(limit)
    panel.x_input.editingFinished.emit()
    targets = []
    panel.target_changed.connect(lambda *args: targets.append(args))
    panel.coordinate_buttons[button_index].click()
    assert panel.x_input.value() == limit
    assert targets == []
