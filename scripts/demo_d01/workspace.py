"""Static and dynamic panels sharing delivery, with independent editing sessions."""

import subprocess
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImageReader, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabBar,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .asset_bundle import bundle
from .common import export_result, read, sha, svg_raster, write


class AssetWorkspace:
    DYNAMIC = 0
    STATIC = 1
    MODELS = 0
    KEYFRAMES = 1

    def __init__(self, editor):
        self.editor = editor
        self.dynamic_editor = self.video = None
        self.static_studio = None
        self._video_photo = False
        self.photo_splitter = editor.centralWidget().findChild(QSplitter)
        self.photo_display = self.photo_splitter.widget(1)
        self.root = editor.centralWidget().layout()
        self.photo_widgets = [self.root.itemAt(i).widget() for i in range(self.root.count())]
        for widget in self.photo_widgets[:3]:
            widget.hide()
        self.header = QWidget()
        row = QHBoxLayout(self.header)
        row.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabBar()
        self.tabs.setObjectName("assetModeTabs")
        self.tabs.addTab("Dynamic video")
        self.tabs.addTab("Static image")
        row.addWidget(self.tabs, 1)
        self.export = QPushButton("Export asset ZIP…")
        self.export.setObjectName("exportAssetZip")
        self.export.clicked.connect(self.export_bundle)
        row.addWidget(self.export)
        self.root.insertWidget(0, self.header)
        self.subheader = QWidget()
        row = QHBoxLayout(self.subheader)
        row.setContentsMargins(0, 0, 0, 0)
        self.static_tabs = QTabBar()
        self.static_tabs.setObjectName("staticWorkflowTabs")
        self.static_tabs.addTab("Photo / 3D models")
        self.static_tabs.addTab("AI illustration / export")
        self.static_tabs.currentChanged.connect(self.show_static)
        row.addWidget(self.static_tabs)
        self.dynamic_tabs = QTabBar()
        self.dynamic_tabs.setObjectName("dynamicWorkflowTabs")
        self.dynamic_tabs.addTab("Video input / 3D models")
        self.dynamic_tabs.addTab("Video keyframes")
        self.dynamic_tabs.currentChanged.connect(self.show_dynamic)
        row.addWidget(self.dynamic_tabs)
        row.addStretch()
        self.hint = QLabel("Image → Skeleton → MANO → AI → SVG / JPEG / PNG")
        row.addWidget(self.hint)
        self.root.insertWidget(1, self.subheader)
        self.pending_static = QWidget()
        self.pending_static.setObjectName("pendingStaticFrame")
        pending_row = QHBoxLayout(self.pending_static)
        self.pending_static_note = QLabel()
        self.pending_static_note.setWordWrap(True)
        pending_row.addWidget(self.pending_static_note, 1)
        self.apply_pending_static = QPushButton()
        self.apply_pending_static.clicked.connect(self.confirm_pending_static)
        pending_row.addWidget(self.apply_pending_static)
        self.pending_static.setStyleSheet(
            "QWidget#pendingStaticFrame {background:#fff2d7; border:1px solid #e6b568;}"
        )
        self.root.insertWidget(2, self.pending_static)
        self.pending_static.hide()
        editor.video_button.hide()
        editor.setWindowTitle(f"Fingerspelling Asset Generator v{__version__}")
        self.header.setStyleSheet("""
            QTabBar::tab {font-size:18px; font-weight:600; padding:12px 30px;
                background:#e5ebf3; border:1px solid #c5d2e2; margin-right:8px;}
            QTabBar::tab:selected {background:#285d8f; color:white;}
        """)
        self.subheader.setStyleSheet("""
            QTabBar::tab {padding:9px 18px; border-bottom:3px solid transparent;}
            QTabBar::tab:selected {border-bottom:3px solid #285d8f; background:#e8f0f8;}
        """)
        self.scene = next(
            layout for layout in editor.centralWidget().findChildren(QLayout)
            if layout.indexOf(editor.view) >= 0
        )
        self.static_model_tabs = QTabBar()
        self.static_model_tabs.setObjectName("staticModelTabs")
        self.static_model_tabs.addTab("MediaPipe 3D Skeleton")
        self.static_model_tabs.addTab("MANO Hand Model")
        self.static_model_tabs.setExpanding(True)
        self.static_model_tabs.setMinimumHeight(48)
        self.static_model_tabs.setStyleSheet("""
            QTabBar::tab {font-size:16px; font-weight:600; padding:12px 18px;
                background:#e5ebf3; border:1px solid #c5d2e2; margin-right:4px;}
            QTabBar::tab:selected {background:#285d8f; color:white;}
        """)
        self.scene.parentWidget().layout().insertWidget(1, self.static_model_tabs)
        self.static_model_empty = QLabel()
        self.static_model_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.static_model_empty.setWordWrap(True)
        self.static_model_empty.hide()
        self.scene.insertWidget(self.scene.indexOf(editor.view), self.static_model_empty, 1)
        self.static_model_tabs.currentChanged.connect(self.switch_static_model)
        from .video_pipeline.static_frames import FrameStore, StaticFramePanel

        self.frame_store = FrameStore(editor._output_root.parent / "video-static-assets")
        self.static_result_bar = QWidget()
        source_row = QHBoxLayout(self.static_result_bar)
        source_row.setContentsMargins(0, 0, 0, 0)
        source_row.addWidget(QLabel("Static asset source"))
        self.static_sources = QComboBox()
        self.static_sources.setObjectName("staticAssetSource")
        source_row.addWidget(self.static_sources, 1)
        self.root.insertWidget(3, self.static_result_bar)
        self.static_frame_panel = StaticFramePanel(self)
        self.photo_splitter.addWidget(self.static_frame_panel)
        self.refresh_static_sources()
        self.static_sources.currentIndexChanged.connect(self.select_static_source)
        self.tabs.currentChanged.connect(self.change_mode)
        self.change_mode(self.DYNAMIC)

    def ensure_dynamic(self):
        if self.dynamic_editor is not None:
            return
        from .app import DemoWindow
        from .video_pipeline.dialog import VideoDialog
        from .video_pipeline.key_editor import KeyEditor

        child = DemoWindow(
            resources=self.editor._resources, output_root=self.editor._output_root / "video-editor"
        )
        child.setParent(self.editor.centralWidget(), Qt.WindowType.Widget)
        child.setMinimumSize(0, 0)
        child.menuBar().hide()
        child.centralWidget().layout().setContentsMargins(0, 0, 0, 0)
        child.findChild(QFrame, "workflowBar").hide()
        child.choose_button.hide()
        child.preview.setAcceptDrops(False)
        child.preview.setText("Choose a video\nthen select a keyframe\nto view its source image.")
        child.panel_workspace = self
        self.dynamic_editor = child
        self.root.addWidget(child, 1)
        video = VideoDialog(child)
        video.setParent(self.editor.centralWidget(), Qt.WindowType.Widget)
        video.setMinimumSize(0, 0)
        child.video_dialog = self.video = video
        self.editor.video_dialog = video
        self.upload_video = child.video_button
        self.upload_video.setText("Choose video…")
        self.upload_video.setObjectName("chooseSourceVideo")
        self.upload_video.setMinimumHeight(40)
        self.upload_video.clicked.disconnect()
        self.upload_video.clicked.connect(video.choose_video)
        self.upload_video.show()
        child.key_editor = KeyEditor(child, video)
        child.key_editor.tabs.show()
        left_panel = child.choose_button.parentWidget()
        for label in left_panel.findChildren(QLabel):
            if label.objectName() == "sectionTitle":
                label.setText("Video input")
            elif label.text() == "Choose one photo and describe its sign.":
                label.setText("Choose a video, then select a keyframe to inspect.")
        video.jobs.busy_changed.connect(lambda busy: self.upload_video.setEnabled(not busy))
        self.root.addWidget(video, 1)
        # Dynamic video has its own permanent panel; mode switching belongs above.
        video.mode.setCurrentIndex(video.mode.findData("dynamic"))
        video.visual.output_mode.hide()
        video.mode.hide()
        for widget in list(child.centralWidget().findChildren(QLabel)):
            if widget.objectName() in ("eyebrow", "heading", "subtitle"):
                widget.hide()
        child.hide()
        video.hide()

    def _photo_visible(self, visible):
        for widget in self.photo_widgets[3:]:
            if widget:
                widget.setVisible(visible)
        if not self.editor.is_processing:
            self.editor.progress_bar.hide()

    def change_mode(self, index):
        self.static_tabs.setVisible(index == self.STATIC)
        self.dynamic_tabs.setVisible(index == self.DYNAMIC)
        if index == self.STATIC:
            if self.video:
                self.video.visual.player.media.pause()
                self.video.hide()
                self.dynamic_editor.hide()
            self.hint.setText("Image → Skeleton → MANO → AI → SVG / JPEG / PNG")
            self.show_static(self.static_tabs.currentIndex())
        else:
            self._photo_visible(False)
            self.static_result_bar.hide()
            self.static_frame_panel.hide()
            if self.static_studio:
                self.static_studio.hide()
            self.ensure_dynamic()
            self.hint.setText("Video → 5 / 10 / 15 keys → SVG animation / MP4")
            self.show_dynamic(self.dynamic_tabs.currentIndex())
        self.update_pending_static()

    def update_pending_static(self):
        picker = self.video.visual.static_picker if self.video else None
        pending = bool(
            picker and picker.player.static_selection and picker.result == self.video.result
        )
        self.pending_static.setVisible(self.tabs.currentIndex() == self.STATIC and pending)
        if pending:
            time_s = picker.player.svg_times[picker.index]
            self.pending_static_note.setText(
                f"Video frame {time_s:.3f}s is not applied yet. "
                "Static preview and export still use the saved selection."
            )
            self.apply_pending_static.setText(f"Use {time_s:.3f}s and view static")
            self.apply_pending_static.setEnabled(not self.video.jobs.busy)

    def confirm_pending_static(self):
        if self.video and self.video.visual.player.static_selection:
            self.video.visual.static_picker.confirm()

    def show_static(self, index):
        if self.tabs.currentIndex() != self.STATIC:
            return
        selected = self.static_sources.currentData()
        self._photo_visible(True)
        self.photo_display.setVisible(index == 0 and not selected)
        self.static_result_bar.show()
        self.static_frame_panel.hide()
        if selected:
            self.hint.setText("Video frame → saved / interpolated 3D → static outputs")
            if self.static_studio:
                self.static_studio.hide()
            try:
                self.static_frame_panel.load(Path(selected))
                self.show_static_source_photo()
                self.editor.choose_button.setText("Upload / replace image…")
                self.editor.generate_button.setEnabled(False)
                self.editor.language_input.setEnabled(False)
                self.editor.symbol_input.setEnabled(False)
                if index == 0:
                    self.static_frame_panel.show_models()
                self.static_frame_panel.show()
            except (OSError, ValueError, KeyError) as exc:
                QMessageBox.warning(self.editor, "Static asset unavailable", str(exc))
        else:
            if self._video_photo:
                self.set_source_image(self.editor.controller.state.image_path)
                self.editor.image_path_label.setText(
                    self.editor.controller.state.image_path.name
                    if self.editor.controller.state.image_path else "No image selected"
                )
                self.editor.image_path_label.setToolTip("")
                self._video_photo = False
            self.editor._sync()
            self.hint.setText("Image → Skeleton → MANO → AI → SVG / JPEG / PNG")
            if index == 1:
                self.open_static_studio()
            else:
                if self.static_studio:
                    self.static_studio.hide()
                self.switch_static_model(self.static_model_tabs.currentIndex())

        self.photo_splitter.setSizes([400] + [850] * (self.photo_splitter.count() - 1))

    def set_source_image(self, path):
        pixmap = QPixmap()
        if path:
            reader = QImageReader(str(path))
            reader.setAutoTransform(True)
            pixmap = QPixmap.fromImage(reader.read())
            if pixmap.isNull():
                raise ValueError("Original image could not be decoded")
        self.editor.preview.show_image(pixmap)
        if pixmap.isNull():
            self.editor.preview.clear()
            self.editor.preview.setText("Drag an image here\nor click Choose Image")

    def show_static_source_photo(self):
        from .video_pipeline.static_models import source_photo

        self._video_photo = True
        try:
            data = self.frame_store.load(self.static_frame_panel.folder)
            photo, label = source_photo(
                data, self.static_frame_panel.model_info,
                self.video.library if self.video else None,
                self.frame_store.root / "source-previews",
            )
            self.set_source_image(photo)
            self.editor.image_path_label.setText(label)
            self.editor.image_path_label.setToolTip(str(photo))
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            self.set_source_image(None)
            self.editor.preview.setText(
                "Original source image unavailable.\nYou can upload a new image."
            )
            self.editor.image_path_label.setText("Original source image unavailable")
            self.editor.image_path_label.setToolTip(str(exc))

    def use_uploaded_photo(self):
        # The original chooser/drop handler has already decoded the image and resolved edits.
        self.frame_store.activate(None)
        self.static_sources.blockSignals(True)
        self.static_sources.setCurrentIndex(0)
        self.static_sources.blockSignals(False)
        self.static_tabs.blockSignals(True)
        self.static_tabs.setCurrentIndex(0)
        self.static_tabs.blockSignals(False)
        self.static_model_tabs.setCurrentIndex(0)
        self.show_static(0)

    def can_use_video_static(self):
        editor = self.editor
        if editor.is_processing or (editor.studio and editor.studio.jobs.busy):
            QMessageBox.information(editor, "Photo is busy", "Wait for the photo job to finish.")
            return False
        return editor._resolve_unsaved_changes()

    def clear_static_photo(self, editor=None):
        editor = editor or self.editor
        if editor.controller.state.image_path is None:
            return
        previous = editor.controller.state
        editor._clear_editor()
        editor.controller = type(editor.controller)()
        editor.controller.set_sign_language(previous.sign_language)
        editor.controller.set_symbol(previous.symbol)
        editor.preview.show_image(QPixmap())
        editor.preview.clear()
        editor.preview.setText("Drag an image here\nor click Choose Image")
        editor.image_path_label.setText("No image selected")
        editor.image_path_label.setToolTip("")
        editor.view.renderer.clear()
        editor.view.skeleton = None
        editor.view.home_center = None
        editor.view.rotation.setEnabled(False)
        editor.view.pitch.setEnabled(False)
        if editor.studio:
            editor.studio.preview_directory = editor.studio.preview_target = None
            editor.studio.reset_results_for_photo()
            editor.studio.view_pane.hide()
        editor._sync()
        editor._refresh_confirmation()

    def switch_static_model(self, index):
        self.editor._sync_editor()
        self.editor._refresh_confirmation()

    def sync_static_model(self):
        mano = self.static_model_tabs.currentIndex() == 1
        studio = self.editor.studio
        current = bool(
            studio and studio.preview_directory and studio.target() is not None
            and studio.preview_target == studio.target()
        )
        busy = bool(
            studio and studio.jobs.busy
            and read(studio.jobs.directory / "job.json").get("kind") == "preview"
        )
        self.editor.view.setVisible(not mano)
        self.static_model_empty.setVisible(mano and not (current or busy))
        self.static_model_empty.setText(
            "The MANO model needs to be updated for this photo or skeleton.\n"
            "Switch to MediaPipe 3D Skeleton and click Update MANO model."
            if studio and studio.preview_directory else
            "No MANO model yet.\nSwitch to MediaPipe 3D Skeleton, detect the skeleton, "
            "then click Generate MANO model."
        )
        if studio:
            studio.view_pane.setVisible(mano and (current or busy))
        if mano:
            self.editor.editor_panel.setEnabled(False)
            self.editor.view.set_edit_mode(False)
            self.editor.help_label.setText(
                "MANO preview · Rotate / zoom here; switch to 3D Skeleton to edit joints."
            )

    def open_static_model(self):
        self.ensure_static_studio()
        self.tabs.setCurrentIndex(self.STATIC)
        self.static_tabs.setCurrentIndex(0)
        self.static_model_tabs.setCurrentIndex(1)
        self.show_static(0)

    def ensure_static_studio(self):
        from .studio import Studio

        if self.editor.studio is None:
            self.editor.studio = Studio(self.editor)
        studio = self.editor.studio
        if self.static_studio is None:
            studio.setParent(self.editor.centralWidget(), Qt.WindowType.Widget)
            studio.setMinimumSize(0, 0)
            studio.menuBar().hide()
            self.photo_splitter.addWidget(studio)
            self.static_studio = studio
            # Keep the native skeleton viewport in place; move only MANO, as in video editing.
            self.scene.insertWidget(self.scene.indexOf(self.editor.view), studio.view_pane, 1)
            studio.view_pane.hide()
            studio.centralWidget().layout().itemAt(0).widget().setText(
                "AI illustration / static exports"
            )
            studio.reset_view.hide()
            studio.jobs.finished.connect(self.static_model_finished)
            studio.hide()
            outputs = QWidget()
            output_row = QHBoxLayout(outputs)
            output_row.setContentsMargins(0, 0, 0, 0)
            output_row.addWidget(QLabel("Static outputs"))
            for suffix in ("svg", "png", "jpeg"):
                button = QPushButton("Save " + suffix.upper())
                button.setObjectName("saveStatic" + suffix.upper())
                button.clicked.connect(lambda _, kind=suffix: self.save_static(kind))
                output_row.addWidget(button)
            output_row.addStretch()
            studio.centralWidget().layout().addWidget(outputs)
            # The right panel scrolls instead of squeezing/cropping the image.
            content = studio.takeCentralWidget()
            content.layout().setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
            studio.stack.setMinimumHeight(300)
            scroll = QScrollArea()
            scroll.setObjectName("staticIllustrationScroll")
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidget(content)
            studio.setCentralWidget(scroll)

    def static_model_finished(self, folder, status):
        if read(folder / "job.json").get("kind") == "preview":
            self.editor.status_label.setText(self.editor.studio.task_note.text())
        self.editor._refresh_confirmation()

    def open_static_studio(self):
        self.static_sources.setCurrentIndex(0)
        self.static_frame_panel.hide()
        self.static_result_bar.setVisible(self.tabs.currentIndex() == self.STATIC)
        self.ensure_static_studio()
        studio = self.editor.studio
        self.tabs.setCurrentIndex(self.STATIC)
        self.static_tabs.setCurrentIndex(1)
        self._photo_visible(True)
        self.photo_display.hide()
        studio.show()
        studio.refresh()
        self.static_result_bar.show()

    def refresh_static_sources(self, active=None):
        from .video_pipeline.static_frames import selection_label

        self.static_sources.blockSignals(True)
        self.static_sources.clear()
        self.static_sources.addItem("Photo upload / illustration", None)
        for number, folder in enumerate(self.frame_store.history(), 1):
            self.static_sources.addItem(
                f"Video static {number} · " + selection_label(self.frame_store.load(folder)),
                str(folder),
            )
        try:
            active = active or self.frame_store.active()
            index = self.static_sources.findData(str(active)) if active else 0
            self.static_sources.setCurrentIndex(max(0, index))
        except (OSError, ValueError, KeyError) as exc:
            self.editor.status_label.setText("Saved static selection unavailable: " + str(exc))
        finally:
            self.static_sources.blockSignals(False)
        if self.tabs.currentIndex() == self.STATIC:
            self.show_static(self.static_tabs.currentIndex())

    def select_static_source(self, *_):
        folder = self.static_sources.currentData()
        try:
            if folder:
                self.frame_store.load(Path(folder))
                if not self.can_use_video_static():
                    previous = self.frame_store.active()
                    self.static_sources.blockSignals(True)
                    self.static_sources.setCurrentIndex(
                        self.static_sources.findData(str(previous)) if previous else 0
                    )
                    self.static_sources.blockSignals(False)
                    return
            self.frame_store.activate(Path(folder) if folder else None)
            if folder:
                self.clear_static_photo()
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self.editor, "Static selection not changed", str(exc))
            return
        if self.tabs.currentIndex() == self.STATIC:
            self.show_static(self.static_tabs.currentIndex())

    def open_video_static(self):
        self.tabs.setCurrentIndex(self.STATIC)
        self.static_tabs.setCurrentIndex(1)
        self.show_static(1)

    def edit_static_frame_model(self):
        folder = self.static_sources.currentData()
        if not folder:
            return
        from .video_pipeline.static_models import load_model_preview

        try:
            info = load_model_preview(self.frame_store.load(Path(folder)))
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            QMessageBox.warning(self.editor, "Model editing unavailable", str(exc))
            return
        if info["can_edit"]:
            self.open_video()
            self.video.load_package(info["package"])
            self.video.edit_key(info["frame"], revision=None)

    def show_dynamic(self, index):
        if self.tabs.currentIndex() != self.DYNAMIC:
            return
        self.ensure_dynamic()
        model_page = index == self.MODELS
        self.video.setVisible(not model_page)
        self.dynamic_editor.setVisible(model_page)
        if model_page:
            self.dynamic_editor.key_editor.tabs.show()
            self.dynamic_editor.key_editor.switch_model(
                self.dynamic_editor.key_editor.tabs.currentIndex()
            )
            self.video.visual.player.media.pause()

    def open_video(self):
        self.tabs.setCurrentIndex(self.DYNAMIC)
        self.ensure_dynamic()
        self.dynamic_tabs.setCurrentIndex(self.KEYFRAMES)
        self.show_dynamic(self.KEYFRAMES)

    def open_dynamic_model(self):
        self.tabs.setCurrentIndex(self.DYNAMIC)
        self.dynamic_tabs.setCurrentIndex(self.MODELS)
        self.show_dynamic(self.MODELS)

    def selected_static(self):
        selected = self.static_sources.currentData()
        if selected:
            return self.frame_store.pair(Path(selected))
        studio = self.editor.studio
        if not studio:
            return None
        studio.reset_results_for_photo()
        if not 0 <= studio.result_index < len(studio.records):
            return None
        current = studio.records[studio.result_index]
        pair = {
            Path(r["path"]).suffix: Path(r["path"])
            for r in studio.records
            if r["directory"] == current["directory"]
        }
        if ".svg" not in pair or ".png" not in pair:
            return None
        return {"svg": pair[".svg"], "png": pair[".png"]}

    def save_static(self, kind):
        from PIL import Image

        pair = self.selected_static()
        if not pair:
            QMessageBox.information(
                self.editor,
                "No complete static result",
                "Generate or open the matching SVG and PNG first.",
            )
            return
        target, _ = QFileDialog.getSaveFileName(
            self.editor,
            "Save " + kind.upper(),
            "static." + kind,
            kind.upper() + " (*." + kind + ")",
        )
        if not target:
            return
        target = Path(target).with_suffix("." + kind)
        try:
            if target.exists():
                raise ValueError("Choose a new filename to retain existing results")
            if kind in ("png", "jpeg"):
                with Image.open(pair["png"]) as image:
                    rgba = svg_raster(pair["svg"], image.size)
                if kind == "png":
                    rgba.save(target, "PNG")
                else:
                    background = Image.new("RGBA", rgba.size, "white")
                    background.alpha_composite(rgba)
                    background.convert("RGB").save(target, "JPEG", quality=95)
                write(target.with_suffix(target.suffix + ".manifest.json"), {
                    "source": "selected static SVG", "source_svg_sha256": sha(pair["svg"]),
                    "file": target.name, "sha256": sha(target), "publication_ready": False,
                    "background_color": None if kind == "png" else "#ffffff",
                })
            else:
                export_result(pair[kind], target, {"source": "selected static result"})
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self.editor, "Image not saved", str(exc))
            return
        note = (self.static_frame_panel.note if self.static_sources.currentData()
                else self.editor.studio.task_note)
        note.setText("Saved " + str(target) + "; 0 AI requests.")

    def export_bundle(self):
        try:
            static = self.selected_static()
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self.editor, "Static selection unavailable", str(exc))
            return
        dynamic = self.video.result if self.video else None
        if not static and not dynamic:
            QMessageBox.information(
                self.editor,
                "No complete result",
                "Generate or open a complete SVG / PNG pair or video result first.",
            )
            return
        dialog = QDialog(self.editor)
        dialog.setWindowTitle("Export selected assets")
        dialog.setMinimumWidth(600)
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        layout.addLayout(form)
        language = QLineEdit(self.editor.language_input.text())
        language.setPlaceholderText("ISO code, e.g. ase / bfi; leave blank if unknown")
        letter = QLineEdit(self.editor.symbol_input.text())
        hand = QComboBox()
        hand.addItem("Unspecified", None)
        for value in ("left", "right", "both"):
            hand.addItem(value, value)
        version = QLineEdit("v001")
        for label, widget in (
            ("Language", language),
            ("Letter / symbol", letter),
            ("Hand", hand),
            ("Asset version", version),
        ):
            form.addRow(label, widget)
        include_static = QCheckBox("Static result — SVG / PNG / JPEG")
        include_static.setChecked(bool(static))
        include_static.setEnabled(bool(static))
        include_dynamic = QCheckBox("Selected animation version — SVG / MP4")
        include_dynamic.setChecked(bool(dynamic))
        include_dynamic.setEnabled(bool(dynamic))
        layout.addWidget(include_static)
        layout.addWidget(include_dynamic)
        selection = (
            self.static_sources.currentText() if static else "Animation last frame (default)"
        )
        layout.addWidget(QLabel("Static source: " + selection))
        note = QLabel(
            "Packages the selected versions only. 0 AI requests. Unknown licensing and "
            "review fields remain pending. A video-only package includes its last SVG "
            "and poster as the static fallback. Static and animation may use different "
            "frames or versions. PNG exports are transparent; JPEG and MP4 use white."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        target, _ = QFileDialog.getSaveFileName(
            self.editor, "Export asset ZIP", "fingerspelling-assets.zip", "ZIP (*.zip)"
        )
        if not target:
            return
        target = Path(target).with_suffix(".zip")
        try:
            bundle(
                target,
                metadata={
                    "language": language.text().strip(),
                    "letter": letter.text().strip(),
                    "hand_dominance": hand.currentData(),
                    "asset_version": version.text().strip(),
                    "static_selected": include_static.isChecked(),
                },
                static=static if include_static.isChecked() else None,
                dynamic=dynamic if include_dynamic.isChecked() else None,
            )
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self.editor, "ZIP not exported", str(exc))
            return
        QMessageBox.information(self.editor, "Asset ZIP saved", str(target))

    def can_close(self):
        child = self.dynamic_editor
        if child is None:
            return True
        if child.is_processing or (child.studio and child.studio.jobs.busy):
            QMessageBox.information(
                self.editor, "Model is running", "Wait for the model job before closing."
            )
            return False
        if not child._resolve_unsaved_changes():
            return False
        if child.editor_session:
            child.editor_session.mark_saved()
        child.close()
        return True
