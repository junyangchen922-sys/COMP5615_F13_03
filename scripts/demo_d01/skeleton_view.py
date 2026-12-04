"""D01 skeleton camera controls; point editing remains owned by SkeletonView."""

from fingerspelling_asset_generator.widgets import SkeletonView
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSlider, QVBoxLayout

from .view_camera import orbit_camera


class DemoSkeletonView(SkeletonView):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.home_center = None
        layout = self.layout()
        layout.removeWidget(self.interactor)
        viewport = QHBoxLayout()
        viewport.setSpacing(6)
        viewport.addWidget(self.interactor, 1)
        tilt = QVBoxLayout()
        tilt.addWidget(QLabel("Tilt"))
        self.pitch = QSlider(Qt.Orientation.Vertical)
        self.pitch.setAccessibleName("Skeleton vertical rotation")
        self.pitch.setRange(0, 360)
        self.pitch.setEnabled(False)
        tilt.addWidget(self.pitch, 1)
        self.pitch_label = QLabel("0°")
        tilt.addWidget(self.pitch_label)
        viewport.addLayout(tilt)
        layout.addLayout(viewport, 1)
        yaw = QHBoxLayout()
        yaw.addWidget(QLabel("Rotate view"))
        self.rotation = QSlider(Qt.Orientation.Horizontal)
        self.rotation.setAccessibleName("Skeleton horizontal rotation")
        self.rotation.setRange(0, 360)
        self.rotation.setEnabled(False)
        yaw.addWidget(self.rotation, 1)
        self.rotation_label = QLabel("0°")
        self.rotation_label.setMinimumWidth(35)
        yaw.addWidget(self.rotation_label)
        layout.addLayout(yaw)
        self.rotation.valueChanged.connect(self.rotate_view)
        self.pitch.valueChanged.connect(self.rotate_view)
        self._pan_style()

    def _pan_style(self):
        self.interactor.enable_custom_trackball_style(
            **{
                button: "pan"
                for button in (
                    "left",
                    "shift_left",
                    "control_left",
                    "middle",
                    "shift_middle",
                    "control_middle",
                    "right",
                    "shift_right",
                    "control_right",
                )
            }
        )

    def set_edit_mode(self, enabled):
        changed = enabled != self._edit_mode
        super().set_edit_mode(enabled)
        if changed:
            # Edit-mode left-drag is consumed by SkeletonView's event filter.
            # All other drags pan; no hidden mouse rotation changes slider angles.
            self._pan_style()

    def _remember_front(self):
        self.home_center = tuple(self.interactor.camera.focal_point)
        for slider, label in ((self.rotation, self.rotation_label), (self.pitch, self.pitch_label)):
            with QSignalBlocker(slider):
                slider.setValue(0)
            slider.setEnabled(True)
            label.setText("0°")

    def show_skeleton(self, skeleton):
        super().show_skeleton(skeleton)
        self._remember_front()

    def reset_camera(self):
        self._cancel_gesture()
        super().reset_camera()
        if self.skeleton is not None:
            self._remember_front()

    def rotate_view(self, _value):
        self.rotation_label.setText(f"{self.rotation.value()}°")
        self.pitch_label.setText(f"{self.pitch.value()}°")
        if self.home_center is None:
            return
        self._cancel_gesture()
        camera = self.interactor.camera
        updated = orbit_camera(
            {
                "position": camera.position,
                "focal_point": camera.focal_point,
                "view_up": camera.up,
            },
            self.home_center,
            self.rotation.value(),
            self.pitch.value(),
        )
        camera.position = updated["position"]
        camera.focal_point = updated["focal_point"]
        camera.up = updated["view_up"]
        self.interactor.reset_camera_clipping_range()
        self.interactor.render()
