"""Image preview and the embedded Schema 3.0 skeleton view."""

from __future__ import annotations

import os
from collections.abc import Callable
from math import hypot
from pathlib import Path
from typing import Protocol, cast

from cv_experiment.schema3 import SignSkeleton, Vec3
from PySide6.QtCore import QEvent, QObject, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QKeyEvent, QMouseEvent, QPixmap, QResizeEvent
from PySide6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget

from .joint_editor import ALL_JOINTS, JointRef, joint_position
from .joint_interaction import DisplayPoint, DisplayProjector, nearest_joint
from .scene_guide import SceneGuide
from .svg_asset import CameraSnapshot
from .theme import COLORS


class ProjectorProtocol(Protocol):
    def world_to_display(self, point: Vec3) -> DisplayPoint: ...

    def display_to_world(self, x: float, y: float, depth: float) -> Vec3: ...


class SkeletonRendererProtocol(Protocol):
    @property
    def scene_preserved_after_failure(self) -> bool: ...

    def render(
        self, skeleton: SignSkeleton, *, reset_camera: bool = True, preview: bool = False
    ) -> object: ...

    def show_selection(self, point: Vec3 | None) -> None: ...

    def fit(self, skeleton: SignSkeleton) -> None: ...

    def save_png(self, path: Path) -> None: ...


class ImagePreview(QLabel):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Choose a photo to preview", parent)
        self._original = QPixmap()
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(240, 200)
        # A scaled pixmap must not become the layout's preferred height. Otherwise
        # QScrollArea and QLabel feed resize -> setPixmap -> sizeHint back into
        # layout and can overflow Qt's stack in a narrow window with a tall photo.
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setObjectName("imagePreview")

    def show_image(self, pixmap: QPixmap) -> None:
        self._original = pixmap
        self._scale_image()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._scale_image()

    def _scale_image(self) -> None:
        if not self._original.isNull():
            self.setPixmap(self._original.scaled(
                self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))


class SkeletonView(QWidget):
    joint_selected = Signal(object)
    gesture_started = Signal(object)
    gesture_previewed = Signal(object)
    gesture_finished = Signal()
    gesture_cancelled = Signal()

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        interactor: QWidget | None = None,
        renderer_factory: Callable[[object], SkeletonRendererProtocol] | None = None,
        projector: ProjectorProtocol | None = None,
        off_screen: bool | None = None,
    ) -> None:
        super().__init__(parent)
        self.skeleton: SignSkeleton | None = None
        self._edit_mode = False
        self._observation_style = None
        self._selected: JointRef | None = None
        self._left_pressed = False
        self._drag_origin: Vec3 | None = None
        self._drag_cursor_origin: tuple[float, float] | None = None
        self._drag_plane: tuple[Vec3, Vec3] | None = None
        self._drag_camera_orientation: tuple[Vec3, Vec3] | None = None
        self._pending_delta: Vec3 | None = None
        self._projector = projector
        self._scene_guide: SceneGuide | None = None
        self._preview_timer = QTimer(self)
        self._preview_timer.setInterval(33)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._flush_preview)
        if interactor is None:
            from pyvistaqt import QtInteractor

            if off_screen is None:
                off_screen = os.environ.get("QT_QPA_PLATFORM") == "offscreen"
            interactor = QtInteractor(off_screen=off_screen)
        self.interactor = interactor
        self.interactor.installEventFilter(self)
        self.interactor.setMouseTracking(True)
        if renderer_factory is None:
            from pyvistaqt import QtInteractor
            from schema3_viewer.renderer import SkeletonRenderer

            def make_renderer(target: object) -> SkeletonRendererProtocol:
                return SkeletonRenderer(
                    cast(QtInteractor, target),
                    palette=(COLORS["body"], COLORS["left_hand"], COLORS["right_hand"]),
                    selection_color=COLORS["selection"],
                )

            self.renderer = make_renderer(self.interactor)
            self._scene_guide = SceneGuide(cast(QtInteractor, self.interactor))
        else:
            self.renderer = renderer_factory(self.interactor)
        self.interactor.setAccessibleName("3D skeleton viewport")
        self.interactor.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.interactor)

    def show_skeleton(self, skeleton: SignSkeleton) -> None:
        previous = self.skeleton
        try:
            self.renderer.render(skeleton)
        except Exception:
            self.skeleton = (
                previous if self.renderer.scene_preserved_after_failure else None
            )
            raise
        self.skeleton = skeleton
        if self._scene_guide is not None:
            self._scene_guide.update(skeleton)

    def refresh_skeleton(self, skeleton: SignSkeleton) -> None:
        """Refresh an edited snapshot at the current camera and selected world point."""
        previous = self.skeleton
        try:
            self.renderer.render(skeleton, reset_camera=False, preview=True)
        except Exception:
            self.skeleton = (
                previous if self.renderer.scene_preserved_after_failure else None
            )
            raise
        self.skeleton = skeleton
        self.select_joint(self._selected)

    def set_edit_mode(self, enabled: bool) -> None:
        if enabled == self._edit_mode:
            return
        if not enabled:
            self._cancel_gesture()
        from pyvistaqt import QtInteractor

        if isinstance(self.interactor, QtInteractor) and self.interactor.iren is not None:
            if enabled:
                self._observation_style = self.interactor.iren.style
                self.interactor.enable_custom_trackball_style(right="rotate")
            else:
                self.interactor.iren.style = self._observation_style
                self._observation_style = None
        self._edit_mode = enabled

    def select_joint(self, ref: JointRef | None) -> None:
        point = joint_position(self.skeleton, ref) if (
            self.skeleton is not None and ref is not None
        ) else None
        self.renderer.show_selection(point)
        self._selected = ref

    def camera_direction(self) -> Vec3:
        """Return the active camera's unit direction from eye to focal point."""
        from pyvistaqt import QtInteractor

        return Vec3(*cast(QtInteractor, self.interactor).camera.GetDirectionOfProjection())

    def camera_snapshot(self) -> CameraSnapshot:
        # Capture the freely selected view without changing the live camera.
        self._cancel_gesture()
        from pyvistaqt import QtInteractor

        camera = cast(QtInteractor, self.interactor).camera
        return CameraSnapshot(
            position=tuple(camera.GetPosition()),
            focal_point=tuple(camera.GetFocalPoint()),
            view_up=tuple(camera.GetViewUp()),
            direction=tuple(camera.GetDirectionOfProjection()),
            parallel_scale=float(camera.GetParallelScale()),
        )

    def _camera_orientation(self) -> tuple[Vec3, Vec3]:
        from pyvistaqt import QtInteractor

        return (
            self.camera_direction(),
            Vec3(*cast(QtInteractor, self.interactor).camera.GetViewUp()),
        )

    def _cancel_if_camera_changed(self) -> None:
        # Pose changes invalidate cursor displacement, including camera roll.
        # Clipping-only updates during preview rendering remain valid.
        if self._drag_origin is not None and (
            self._drag_camera_orientation != self._camera_orientation()
        ):
            self._cancel_gesture()

    def _display_position(self, position: QPointF) -> tuple[float, float]:
        # Qt has logical pixels from the top left; VTK uses physical pixels
        # from the bottom left. Match QVTK's last-pixel convention.
        ratio = self.interactor.devicePixelRatioF()
        physical_height = self.interactor.height() * ratio
        return position.x() * ratio, physical_height - (position.y() + 1) * ratio

    def _get_projector(self) -> ProjectorProtocol:
        if self._projector is None:
            from pyvistaqt import QtInteractor

            self._projector = DisplayProjector(cast(QtInteractor, self.interactor).renderer)
        return self._projector

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is not self.interactor:
            return super().eventFilter(watched, event)
        kind = event.type()
        if kind in (QEvent.Type.UngrabMouse, QEvent.Type.WindowDeactivate, QEvent.Type.Hide):
            self._cancel_gesture()
        if not self._edit_mode:
            return super().eventFilter(watched, event)
        if kind == QEvent.Type.KeyPress and cast(QKeyEvent, event).key() == Qt.Key.Key_Escape:
            self._cancel_gesture()
            return True
        if kind == QEvent.Type.KeyRelease:
            self._cancel_if_camera_changed()
        if kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
            mouse = cast(QMouseEvent, event)
            if mouse.button() == Qt.MouseButton.LeftButton:
                self._left_pressed = True
                self._begin_gesture(mouse.position())
                return True
        if kind == QEvent.Type.MouseMove and self._left_pressed:
            self._queue_preview(cast(QMouseEvent, event).position())
            return True
        if kind == QEvent.Type.MouseButtonRelease:
            mouse = cast(QMouseEvent, event)
            if mouse.button() == Qt.MouseButton.LeftButton:
                self._queue_preview(mouse.position())
                self._flush_preview()
                active = self._drag_origin is not None
                self._drag_origin = None
                self._drag_cursor_origin = None
                self._drag_plane = None
                self._drag_camera_orientation = None
                self._left_pressed = False
                if active:
                    self.gesture_finished.emit()
                return True
        return super().eventFilter(watched, event)

    def _begin_gesture(self, position: QPointF) -> None:
        if self.skeleton is None:
            return
        projector = self._get_projector()
        projected = {
            ref: projector.world_to_display(joint_position(self.skeleton, ref))
            for ref in ALL_JOINTS
        }
        x, y = self._display_position(position)
        ref = nearest_joint(
            projected, x, y, threshold_px=12.0 * self.interactor.devicePixelRatioF()
        )
        if ref is None:
            return
        self.select_joint(ref)
        self.joint_selected.emit(ref)
        self._drag_camera_orientation = self._camera_orientation()
        self._drag_plane = (joint_position(self.skeleton, ref), self._drag_camera_orientation[0])
        self._drag_origin = self._project_onto_drag_plane(x, y)
        self._drag_cursor_origin = (x, y)
        if self._drag_origin is not None:
            self.gesture_started.emit(ref)

    def _project_onto_drag_plane(self, x: float, y: float) -> Vec3 | None:
        """Intersect the current screen ray with the fixed mouse-down world plane."""
        if self._drag_plane is None:
            return None
        point, normal = self._drag_plane
        projector = self._get_projector()
        near = projector.display_to_world(x, y, 0.0)
        far = projector.display_to_world(x, y, 1.0)
        ray = Vec3(far.x - near.x, far.y - near.y, far.z - near.z)
        ray_length = hypot(ray.x, ray.y, ray.z)
        normal_length = hypot(normal.x, normal.y, normal.z)
        if ray_length == 0.0 or normal_length == 0.0:
            return None
        # A cosine threshold is independent of world units and clipping span.
        cosine = (
            (ray.x / ray_length) * (normal.x / normal_length)
            + (ray.y / ray_length) * (normal.y / normal_length)
            + (ray.z / ray_length) * (normal.z / normal_length)
        )
        if abs(cosine) <= 1e-6:
            return None
        denominator = ray.x * normal.x + ray.y * normal.y + ray.z * normal.z
        distance = (
            (point.x - near.x) * normal.x
            + (point.y - near.y) * normal.y
            + (point.z - near.z) * normal.z
        ) / denominator
        return Vec3(
            near.x + distance * ray.x,
            near.y + distance * ray.y,
            near.z + distance * ray.z,
        )

    def _queue_preview(self, position: QPointF) -> None:
        self._cancel_if_camera_changed()
        if self._drag_origin is None:
            return
        x, y = self._display_position(position)
        start = self._drag_origin
        # Identical cursor input is an exact no-op, even if clipping changed
        # the ray intersection's last bits. Do not round real cursor movement.
        point = start if (x, y) == self._drag_cursor_origin else (
            self._project_onto_drag_plane(x, y)
        )
        if point is None:
            self._cancel_gesture()
            return
        self._pending_delta = Vec3(point.x - start.x, point.y - start.y, point.z - start.z)
        if not self._preview_timer.isActive():
            self._preview_timer.start()

    def _flush_preview(self) -> None:
        self._cancel_if_camera_changed()
        self._preview_timer.stop()
        delta = self._pending_delta
        self._pending_delta = None
        if delta is not None and self._drag_origin is not None:
            self.gesture_previewed.emit(delta)

    def _cancel_gesture(self) -> None:
        self._preview_timer.stop()
        self._pending_delta = None
        active = self._drag_origin is not None
        self._drag_origin = None
        self._drag_cursor_origin = None
        self._drag_plane = None
        self._drag_camera_orientation = None
        self._left_pressed = False
        if active:
            self.gesture_cancelled.emit()

    def reset_camera(self) -> None:
        if self.skeleton is not None:
            self.renderer.fit(self.skeleton)

    def save_png(self, path: Path) -> None:
        self.renderer.save_png(path)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._cancel_gesture()
        self.interactor.close()
        super().closeEvent(event)
