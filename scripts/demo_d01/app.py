# ruff: noqa: E402
"""Independent D01 entry point; old module/EXE continue to start the old demo."""

import sys
from pathlib import Path

from .common import config, setup_imports

setup_imports()
from fingerspelling_asset_generator.main_window import MainWindow
from fingerspelling_asset_generator.resources import locate_resources
from fingerspelling_asset_generator.theme import STYLE
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QPushButton

from .photo_drop import PhotoDropTarget
from .skeleton_view import DemoSkeletonView
from .studio import DARK, Studio


class DemoWindow(MainWindow):
    def __init__(self, *, workspace=False, **kwargs):
        from .inference import isolated_process

        app = QApplication.instance()
        if app is not None:
            palette = app.palette()
            for role, color in (
                (QPalette.ColorRole.Window, "#f3f6fa"),
                (QPalette.ColorRole.WindowText, "#172033"),
                (QPalette.ColorRole.Base, "#ffffff"),
                (QPalette.ColorRole.Text, "#172033"),
                (QPalette.ColorRole.Button, "#e8f0f8"),
                (QPalette.ColorRole.ButtonText, "#172033"),
                (QPalette.ColorRole.Highlight, "#285d8f"),
                (QPalette.ColorRole.HighlightedText, "#ffffff"),
            ):
                palette.setColor(role, QColor(color))
            app.setPalette(palette)

        kwargs.setdefault("processor", isolated_process)
        if kwargs.get("view") is None:
            kwargs["view"] = DemoSkeletonView()
        super().__init__(**kwargs)
        self.studio = None
        self.video_dialog = None
        self.key_editor = None
        self.result_summary.hide()
        self.scene_label.hide()
        self.photo_drop = PhotoDropTarget(self)
        self.video_button = QPushButton("Generate from video…")
        self.choose_button.parentWidget().layout().insertWidget(2, self.video_button)
        self.video_button.clicked.connect(self.open_video)
        self.generate_button.setText("Detect 3D Skeleton")
        self.editor_panel.save_button.setText("Save point targets (JSON)")
        # The old button must not re-target the new MANO points onto FPS Arms.
        self.preview_svg_button.clicked.disconnect()
        self.preview_svg_button.hide()
        self.export_svg_button.hide()
        self.output_button.hide()
        self.editor_panel.save_button.hide()
        self.dark = False
        self.close_when_idle = False
        self.setWindowTitle("Fingerspelling Photo Editor")
        file_menu = self.menuBar().addMenu("File")
        file_menu.addAction("Open illustration result...").triggered.connect(
            self.open_illustration_result
        )
        self.output_action = file_menu.addAction("Open output folder")
        self.output_action.triggered.connect(self.output_button.click)
        tools = self.menuBar().addMenu("Tools")
        tools.addAction("Video input — static / dynamic assets...").triggered.connect(
            self.open_video
        )
        tools.addAction("Convert PNG file to SVG...").triggered.connect(self.convert_png_file)
        advanced = self.menuBar().addMenu("Advanced")
        self.save_targets_action = advanced.addAction("Save point targets (JSON)...")
        self.save_targets_action.triggered.connect(self.editor_panel.save_button.click)
        available_width = self.screen().availableGeometry().width()
        self.resize(min(1600, max(1040, available_width - 48)), 920)
        self.setMinimumSize(1040, 820)
        self.confirm_preview_button = QPushButton("Generate MANO model")
        self.confirm_preview_button.setObjectName("primaryButton")
        self.confirm_preview_button.setMinimumWidth(220)
        self.confirm_preview_button.setMaximumWidth(300)
        self.confirm_preview_button.setMinimumHeight(44)
        self.confirm_preview_button.clicked.connect(self.confirm_preview)
        self.confirm_preview_button.setEnabled(False)
        self.editor_panel.layout().insertWidget(3, self.confirm_preview_button)
        self.confirm_preview_button.hide()
        self.final_action_panel.hide()
        # Read-only readiness polling. Never opens Studio or starts inference.
        self.import_timer = QTimer(self)
        self.import_timer.setInterval(500)
        self.import_timer.timeout.connect(self._refresh_confirmation)
        self.import_timer.start()
        self.workspace = None
        if workspace:
            from .workspace import AssetWorkspace

            self.workspace = AssetWorkspace(self)

    def _sync_editor(self):
        super()._sync_editor()
        self.editor_panel._update_mode_hint()
        self.status_label.setText(self.status_label.text().replace(
            "Review the highlighted components before continuing.",
            "You can inspect or adjust the skeleton in the tabs above.",
        ))
        if not isinstance(self.view, DemoSkeletonView):
            return
        editing = self.view._edit_mode
        self.help_label.setText(
            "Edit joints · Left-drag a joint · Right-drag to pan · Sliders to rotate"
            if editing else "Browse · Drag to pan · Sliders to rotate · Scroll to zoom"
        )
        self.editor_panel.mode_hint.setText(
            "Left-drag a joint to move it. Right-drag to pan. Esc cancels a drag."
            if editing else "Drag to pan. Use the sliders to rotate. Scroll to zoom."
        )
        self.editor_panel.browse_toggle.setAccessibleName("Browse — drag to pan")
        self.editor_panel.browse_toggle.setToolTip("Drag to pan; sliders rotate the view")
        self.editor_panel.edit_toggle.setToolTip("Left-drag a joint to edit; right-drag to pan")
        key_editor = getattr(self, "key_editor", None)
        if key_editor and key_editor.active:
            key_editor.sync_model_tab()
        workspace = getattr(self, "workspace", None)
        if workspace:
            workspace.sync_static_model()

    def reset_camera(self):
        key_editor = getattr(self, "key_editor", None)
        if key_editor and key_editor.active and key_editor.tabs.currentIndex() == 1:
            self.studio.reset_camera()
        elif (
            getattr(self, "workspace", None)
            and self.workspace.static_model_tabs.currentIndex() == 1
        ):
            if self.studio:
                self.studio.reset_camera()
        else:
            super().reset_camera()

    def select_image(self, path):
        key_editor = getattr(self, "key_editor", None)
        if not key_editor or not key_editor.active or key_editor.switching:
            previous = self.preview._original.cacheKey()
            result = super().select_image(path)
            workspace = getattr(self, "workspace", None)
            if workspace and self.preview._original.cacheKey() != previous:
                workspace.use_uploaded_photo()
            return result
        if path is None or self.is_processing or self.studio.jobs.busy:
            return
        if not key_editor.resolve_unsaved():
            return
        key_editor.switching = True
        try:
            super().select_image(path)
            if self.controller.state.image_path == Path(path):
                key_editor.detach()
        finally:
            key_editor.switching = False

    def _resolve_unsaved_changes(self):
        key_editor = getattr(self, "key_editor", None)
        if key_editor and key_editor.active:
            return key_editor.resolve_unsaved()
        return super()._resolve_unsaved_changes()

    def _refresh_confirmation(self):
        has_skeleton = (
            self.editor_session is not None
            and self.controller.state.result is not None
            and self.controller.state.image_path is not None
        )
        ready = (
            has_skeleton
            and not self._closing
            and not self.is_processing
            and self._validation_error is None
            and not (self.studio and self.studio.jobs.busy)
        )
        target = self.studio.target() if self.studio else None
        current = bool(
            self.studio and self.studio.preview_directory and target is not None
            and self.studio.preview_target == target
        )
        workspace = getattr(self, "workspace", None)
        if workspace:
            workspace.sync_static_model()
        skeleton_tab = not (
            self.key_editor and self.key_editor.active and self.key_editor.tabs.currentIndex() == 1
        ) and not (workspace and workspace.static_model_tabs.currentIndex() == 1)
        self.confirm_preview_button.setEnabled(bool(ready and not current))
        self.confirm_preview_button.setVisible(bool(has_skeleton and not current and skeleton_tab))
        self.confirm_preview_button.setText(
            "Update MANO model" if self.studio and self.studio.preview_directory
            else "Generate MANO model"
        )
        self.save_targets_action.setEnabled(self.editor_panel.save_button.isEnabled())
        self.output_action.setEnabled(self.output_button.isEnabled())
        if self.key_editor and self.key_editor.active:
            self.key_editor.refresh()

    def confirm_preview(self):
        self._refresh_confirmation()
        if not self.confirm_preview_button.isEnabled():
            return
        self.open_studio()
        if not (
            self.studio.preview_directory
            and self.studio.preview_target == self.studio.target()
        ):
            self.studio.update_preview()
        self._refresh_confirmation()

    def _choose_file(self):
        name, _ = QFileDialog.getOpenFileName(
            self,
            "Choose a photo",
            "",
            "Images (*.jpg *.jpeg *.png *.bmp *.webp)",
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        return Path(name) if name else None

    def open_studio(self):
        if self.workspace:
            self.workspace.open_static_model()
            return
        if self.key_editor and self.key_editor.active:
            self.key_editor.show_mano()
            return
        if self.studio is None:
            self.studio = Studio(self)
        self.studio.show()
        self.studio.raise_()
        self.studio.refresh()

    def open_illustration_result(self):
        if self.workspace:
            self.workspace.open_static_studio()
        else:
            self.open_studio()
        if not self.studio.jobs.busy:
            self.studio.open_saved()

    def convert_png_file(self):
        if self.workspace:
            self.workspace.open_static_studio()
        else:
            self.open_studio()
        if not self.studio.jobs.busy:
            self.studio.choose_png()

    def open_video(self):
        workspace = self.workspace or getattr(self, "panel_workspace", None)
        if workspace:
            workspace.open_video()
            return
        if self.key_editor and self.key_editor.active:
            self.key_editor.return_to_video()
            return
        from .video_pipeline.dialog import VideoDialog

        if self.video_dialog is None:
            self.video_dialog = VideoDialog(self)
        self.video_dialog.show()
        self.video_dialog.raise_()

    def toggle_theme(self):
        self.dark = not self.dark
        self.setStyleSheet(DARK if self.dark else STYLE)

    def _resume_close(self, *_):
        self.close_when_idle = False
        self.close()

    def closeEvent(self, event):
        video_dialog = getattr(self, "video_dialog", None)
        if video_dialog and video_dialog.jobs.busy:
            event.ignore()
            self.status_label.setText("Saving the video job before closing. No automatic AI retry.")
            if not self.close_when_idle:
                self.close_when_idle = True
                self.video_dialog.jobs.finished.connect(self._resume_close)
            return
        if self.studio and self.studio.jobs.busy:
            self.studio.stop_waiting()
            self.status_label.setText(
                "Saving the background result before closing. A submitted AI "
                "request cannot be cancelled here."
            )
            if not self.close_when_idle:
                self.close_when_idle = True
                self.studio.jobs.finished.connect(lambda *_: self.close())
            event.ignore()
            return
        if self.workspace and not self.workspace.can_close():
            event.ignore()
            return
        super().closeEvent(event)
        if event.isAccepted() and self.workspace:
            self.workspace.static_frame_panel.close_models()
        if event.isAccepted() and self.studio:
            self.studio.timer.stop()
            self.studio.plot.close()
            self.studio.hide()


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Fingerspelling Demo D01")
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs, True)
    c = config()
    try:
        w = DemoWindow(
            workspace=True,
            resources=locate_resources(Path(c["resource_root"])),
            output_root=Path(c["output_root"]) / "observations",
        )
    except Exception as e:
        QMessageBox.critical(
            None,
            "Demo resources unavailable",
            str(e)
            + (
                "\nConfigure resource_root and python in .d01.local.json. No "
                "placeholder model is used."
            ),
        )
        return 1
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
