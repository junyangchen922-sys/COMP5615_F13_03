"""Reusable joint controls that emit editing intents without mutating a session."""

from __future__ import annotations

from contextlib import ExitStack
from functools import partial

from cv_experiment.schema3 import Vec3
from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QButtonGroup,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .joint_editor import (
    ALL_JOINTS,
    EDITOR_COORDINATE_LIMIT_M,
    JointEditSession,
    JointRef,
    joint_name,
    joint_position,
)


class _DepthSlider(QSlider):
    press_finished = Signal()

    def __init__(self) -> None:
        super().__init__(Qt.Orientation.Horizontal)
        self.press_in_progress = False

    def mousePressEvent(self, event: QMouseEvent) -> None:
        # Native Windows styles can change the value before marking the handle
        # down. Defer that decision until Qt has finished processing the press.
        self.press_in_progress = True
        try:
            super().mousePressEvent(event)
        finally:
            self.press_in_progress = False
        self.press_finished.emit()


class JointEditorPanel(QWidget):
    edit_mode_changed = Signal(bool)
    joint_selected = Signal(object)
    target_changed = Signal(object, object)
    depth_changed = Signal(object, float)
    undo_requested = Signal()
    reset_requested = Signal()
    swap_requested = Signal()
    save_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._selected: JointRef | None = None
        self._coordinate_baseline = Vec3(0, 0, 0)
        self.setObjectName("editorPanel")
        self.browse_toggle = QPushButton("Browse")
        self.edit_toggle = QPushButton("Edit joints")
        self.mode_group = QButtonGroup(self)
        for button in (self.browse_toggle, self.edit_toggle):
            button.setCheckable(True)
            button.setObjectName("modeButton")
            self.mode_group.addButton(button)
        self.browse_toggle.setChecked(True)
        self.browse_toggle.setAccessibleName("Browse — drag to rotate")
        self.edit_toggle.setAccessibleName("Edit joints — drag to move a joint")
        self.browse_toggle.setToolTip("Left-drag to rotate the view")
        self.edit_toggle.setToolTip("Left-drag a joint to edit; right-drag to rotate")
        self.mode_hint = QLabel()
        self.mode_hint.setObjectName("muted")
        self.mode_hint.setWordWrap(True)
        self.joint_combo = QComboBox()
        self.joint_combo.setAccessibleName("Selected joint")
        self.joint_combo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        for ref in ALL_JOINTS:
            self.joint_combo.addItem(
                f"{joint_name(ref)} ({ref.component.value}, {ref.landmark_id})", ref
            )
        self.x_input, self.y_input, self.z_input = (
            QDoubleSpinBox() for _ in range(3)
        )
        self.depth_slider = _DepthSlider()
        self.depth_slider.setRange(-500, 500)
        self.depth_slider.setToolTip("Move along the camera direction, in millimetres")
        self.depth_slider.setAccessibleName("Move along camera depth in millimetres")
        self.undo_button = QPushButton("Undo")
        self.reset_button = QPushButton("Reset Joints")
        self.swap_button = QPushButton("Swap Hands")
        self.save_button = QPushButton("Save Reviewed Version")
        self.validation_label = QLabel()
        self.validation_label.setWordWrap(True)
        self.validation_label.setTextFormat(Qt.TextFormat.PlainText)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        heading = QLabel("Workspace controls")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        modes = QFrame()
        modes.setObjectName("modeSwitch")
        mode_layout = QHBoxLayout(modes)
        mode_layout.setContentsMargins(3, 3, 3, 3)
        mode_layout.setSpacing(2)
        mode_layout.addWidget(self.browse_toggle, 1)
        mode_layout.addWidget(self.edit_toggle, 1)
        layout.addWidget(modes)
        layout.addWidget(self.mode_hint)
        self.empty_hint = QLabel("Run detection to enable skeleton controls.")
        self.empty_hint.setObjectName("muted")
        self.empty_hint.setWordWrap(True)
        layout.addWidget(self.empty_hint)

        self.edit_controls = QWidget()
        self.edit_controls.setObjectName("editControls")
        controls_layout = QVBoxLayout(self.edit_controls)
        controls_layout.setContentsMargins(0, 4, 0, 0)
        controls_layout.setSpacing(9)
        joint_label = QLabel("Selected joint")
        joint_label.setBuddy(self.joint_combo)
        controls_layout.addWidget(joint_label)
        controls_layout.addWidget(self.joint_combo)
        form = QFormLayout()
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(7)
        self.coordinate_buttons: list[QPushButton] = []
        for axis, control in zip("XYZ", self._coordinates, strict=True):
            control.setRange(-EDITOR_COORDINATE_LIMIT_M, EDITOR_COORDINATE_LIMIT_M)
            control.setDecimals(4)
            control.setSingleStep(0.001)
            control.setAccessibleName(f"{axis} coordinate in metres")
            control.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
            control.setMinimumWidth(74)
            control.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            control.editingFinished.connect(self._commit_target)
            row = QHBoxLayout()
            row.setSpacing(4)
            row.addWidget(control, 1)
            for direction, arrow, action in ((1, "▴", "Increase"), (-1, "▾", "Decrease")):
                button = QPushButton(arrow)
                button.setObjectName("coordinateStep")
                button.setFixedSize(28, 34)
                # Clicking must not trigger focus-out submission before the step.
                # Tab/Space remains available for keyboard users.
                button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
                button.setAccessibleName(f"{action} {axis} by 0.001 metres")
                button.setToolTip(f"{action} {axis} by 0.001 m · updates immediately")
                button.setAutoRepeat(True)
                button.clicked.connect(partial(self._step_coordinate, control, direction))
                self.coordinate_buttons.append(button)
                row.addWidget(button)
            label = QLabel(f"{axis} (m)")
            label.setBuddy(control)
            form.addRow(label, row)
        form.addRow("Depth (mm)", self.depth_slider)
        controls_layout.addLayout(form)
        axis_hint = QLabel("+X  Signer’s right\n+Y  Up\n+Z  Away from the front viewer")
        axis_hint.setObjectName("muted")
        axis_hint.setWordWrap(True)
        controls_layout.addWidget(axis_hint)
        history = QHBoxLayout()
        history.setSpacing(8)
        history.addWidget(self.undo_button)
        history.addWidget(self.reset_button)
        controls_layout.addLayout(history)
        for button, signal in (
            (self.undo_button, self.undo_requested),
            (self.reset_button, self.reset_requested),
            (self.swap_button, self.swap_requested),
            (self.save_button, self.save_requested),
        ):
            button.clicked.connect(signal.emit)
            if button not in (self.undo_button, self.reset_button):
                controls_layout.addWidget(button)
        layout.addWidget(self.edit_controls)
        layout.addWidget(self.validation_label)
        layout.addStretch()
        self.edit_toggle.toggled.connect(self._update_mode_hint)
        self.edit_toggle.toggled.connect(self.edit_mode_changed.emit)
        self.joint_combo.currentIndexChanged.connect(self._select_joint)
        self.depth_slider.sliderReleased.connect(self._commit_depth)
        self.depth_slider.valueChanged.connect(self._commit_depth_step)
        self.depth_slider.press_finished.connect(self._commit_depth_step)
        self.show_session(None, None)

    @property
    def _coordinates(self) -> tuple[QDoubleSpinBox, QDoubleSpinBox, QDoubleSpinBox]:
        return self.x_input, self.y_input, self.z_input

    def show_session(
        self, session: JointEditSession | None, validation_error: str | None
    ) -> None:
        """Refresh values and availability without emitting editing intents."""
        selected = session.selected if session is not None else None
        with ExitStack() as stack:
            for control in (
                self.edit_toggle, self.joint_combo, *self._coordinates, self.depth_slider
            ):
                stack.enter_context(QSignalBlocker(control))
            if selected != self._selected:
                self.depth_slider.setValue(0)
            self._selected = selected
            self.edit_toggle.setEnabled(session is not None)
            self.browse_toggle.setEnabled(session is not None)
            if session is None:
                self.browse_toggle.setChecked(True)
            self.joint_combo.setEnabled(session is not None)
            self.joint_combo.setCurrentIndex(
                ALL_JOINTS.index(selected) if selected is not None else -1
            )
            point = joint_position(session.current, selected) if (
                session is not None and selected is not None
            ) else Vec3(0, 0, 0)
            for control, value in zip(self._coordinates, (point.x, point.y, point.z), strict=True):
                control.setEnabled(selected is not None)
                control.setValue(value)
            # Compare later commits with the values Qt actually displays, not
            # the higher-precision model that was rounded for these controls.
            self._coordinate_baseline = Vec3(*(control.value() for control in self._coordinates))
            self.depth_slider.setEnabled(selected is not None)
            for button in self.coordinate_buttons:
                button.setEnabled(selected is not None)
            self.undo_button.setEnabled(session is not None and session.can_undo)
            self.reset_button.setEnabled(session is not None)
            self.swap_button.setEnabled(session is not None)
            self.save_button.setEnabled(session is not None and validation_error is None)
            self.validation_label.setText(
                validation_error if validation_error is not None else (
                    "Valid Schema 3.0" if session is not None else "No skeleton loaded"
                )
            )
        self._update_mode_hint()

    def _update_mode_hint(self) -> None:
        has_session = self.edit_toggle.isEnabled()
        editing = has_session and self.edit_toggle.isChecked()
        self.mode_hint.setText(
            "Left-drag a joint to move it. Right-drag to rotate. Esc cancels a drag."
            if editing else
            "Drag to rotate the view. Scroll to zoom. Switch to Edit joints to adjust."
        )
        self.mode_hint.setVisible(has_session)
        self.empty_hint.setVisible(not has_session)
        self.edit_controls.setVisible(editing)

    def _select_joint(self, index: int) -> None:
        self._selected = self.joint_combo.itemData(index)
        with QSignalBlocker(self.depth_slider):
            self.depth_slider.setValue(0)
        if self._selected is not None:
            self.joint_selected.emit(self._selected)

    def _commit_target(self) -> None:
        target = Vec3(*(control.value() for control in self._coordinates))
        if self._selected is not None and target != self._coordinate_baseline:
            self._coordinate_baseline = target
            self.target_changed.emit(self._selected, target)

    def _step_coordinate(self, control: QDoubleSpinBox, direction: int) -> None:
        if not control.isEnabled():
            return
        control.stepBy(direction)
        self._commit_target()

    def _commit_depth_step(self) -> None:
        # Keyboard and track/page actions change the value without releasing a
        # handle. Handle movement remains one edit, committed on sliderReleased.
        if not self.depth_slider.isSliderDown() and not self.depth_slider.press_in_progress:
            self._commit_depth()

    def _commit_depth(self) -> None:
        distance = self.depth_slider.value() / 1000.0
        with QSignalBlocker(self.depth_slider):
            self.depth_slider.setValue(0)
        if self._selected is not None and distance != 0.0:
            self.depth_changed.emit(self._selected, distance)
