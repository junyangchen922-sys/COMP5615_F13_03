"""Video selection and MANO key capture around the existing photo/Studio workflow."""

import shutil
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..common import config, new_job, read, sha, write
from ..jobs import Jobs
from .config import KEY_PRESETS, MAX_KEYS, Settings, load_package
from .motion import save_key
from .pipeline import reference_identity
from .versions import VersionStore


class VideoDialog(QDialog):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.root = Path(config()["output_root"]) / "video-assets"
        self.library = None
        self.library_error = ""
        try:
            self.library = VersionStore(self.root)
        except (OSError, ValueError, KeyError) as exc:
            self.library_error = str(exc)
        self.jobs = Jobs(self, worker_module="scripts.demo_d01.video_pipeline")
        self.jobs.finished.connect(self.job_finished)
        self.jobs.busy_changed.connect(self.refresh)
        self.session = self.frame = self.package = self.result = None
        self.reuse_package = None
        self.guided = False
        self.generation_error_message = ""
        self.result_packages = {}
        self.package_frames = MAX_KEYS
        self.session_frames = MAX_KEYS
        self.setWindowTitle("Video → MANO → static / dynamic assets")
        self.resize(1180, 850)
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        self.advanced = scroll
        scroll.setWidgetResizable(True)
        content = QWidget()
        scroll.setWidget(content)
        outer.addWidget(scroll)
        layout = QVBoxLayout(content)
        help_text = QLabel(
            "1. Start with 5 MANO frames. 2. Confirm AI allowance, generate and preview.\n"
            "3. Not satisfied? Upgrade to 10 or 15 keys; review extra usage before generating.\n"
            "Old images/results stay saved. More keys add pose detail, not output FPS. "
            "Static mode uses one frame."
        )
        help_text.setWordWrap(True)
        layout.addWidget(help_text)
        grid = QGridLayout()
        layout.addLayout(grid)
        self.mode = QComboBox()
        self.mode.addItem("Static — JPEG and SVG", "static")
        self.mode.addItem("Dynamic — animated SVG and MP4", "dynamic")
        self.mode.setCurrentIndex(self.mode.findData("dynamic"))
        self.import_button = QPushButton("Import video / new session…")
        self.reset_button = QPushButton("Start another session")
        self.time = QDoubleSpinBox()
        self.time.setDecimals(3)
        self.time.setSuffix(" s")
        self.extract = QPushButton("Load selected frame into Photo Editor")
        self.save = QPushButton("Save current MANO key")
        self.target_keys = QComboBox()
        for count in KEY_PRESETS:
            self.target_keys.addItem(
                f"{count} AI keyframes" + (" — default" if count == 5 else ""), count
            )
        self.target_keys.setToolTip(
            "Total AI keys, not extra keys or output FPS. Existing drawings are retained."
        )
        self.suggest = QPushButton("Suggest keys including motion turns")
        self.suggestions = QComboBox()
        self.label = QLineEdit("asset")
        self.fps = QComboBox()
        self.fps.addItem("Original video timestamps", 24)
        self.fps.setEnabled(False)
        self.interpolation = QComboBox()
        self.interpolation.addItem("RIFE v4.6 — smooth intermediate frames", "rife")
        self.interpolation.addItem("Hold original keys — comparison", "hold")
        self.size = QComboBox()
        for value in (512, 1080):
            self.size.addItem(f"{value} × {value}", value)
        self.prepare = QPushButton("Prepare frozen MANO references")
        self.open_package = QPushButton("Open prepared package…")
        self.open_session = QPushButton("Open source session…")
        self.keys = QComboBox()
        self.attach = QPushButton("Import PNG for selected key…")
        self.generate = QPushButton("Generate one selected image (advanced)…")
        self.generate_missing = QPushButton(
            "Review AI allowance → generate missing images → preview…"
        )
        self.generate_missing.setObjectName("generateMissingImages")
        self.usage_summary = QLabel()
        self.usage_summary.setObjectName("aiUsageSummary")
        self.usage_summary.setWordWrap(True)
        self.recover = QPushButton("Recover selected AI download…")
        self.render = QPushButton("Export / preview (no AI requests)")
        self.open_result = QPushButton("Open result folder")
        self.preview_result = QPushButton("Preview animation / improve detail…")
        self.result_history = QComboBox()
        self.result_history.setObjectName("animationVersions")
        for row, widgets in enumerate(
            (
                (self.mode, self.import_button),
                (self.reset_button,),
                (self.time, self.extract),
                (self.target_keys, self.suggest),
                (self.suggestions,),
                (self.save,),
                (self.label, self.fps),
                (self.size, self.prepare),
                (self.interpolation,),
                (self.open_package, self.open_session),
                (self.keys, self.attach),
                (self.usage_summary,),
                (self.generate_missing,),
                (self.generate, self.recover),
                (self.render, self.preview_result),
                (self.result_history, self.open_result),
            )
        ):
            for column, widget in enumerate(widgets):
                grid.addWidget(widget, row, column)
        self.preview = QLabel("No video frame selected")
        self.preview.setMinimumHeight(120)
        layout.addWidget(self.preview)
        self.note = QLabel(
            "Choose a video to generate five AI keyframes and a video preview."
        )
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.import_button.clicked.connect(self.choose_video)
        self.reset_button.clicked.connect(self.reset)
        self.extract.clicked.connect(
            lambda: self.start("extract", session=str(self.session), time_s=self.time.value())
        )
        self.save.clicked.connect(self.save_current)
        self.suggest.clicked.connect(lambda: self.start(
            "suggest", session=str(self.session), key_count=self.target_keys.currentData()
        ))
        self.target_keys.currentIndexChanged.connect(self.preset_changed)
        self.suggestions.currentIndexChanged.connect(self.select_suggestion)
        self.prepare.clicked.connect(self.prepare_current)
        self.open_package.clicked.connect(self.choose_package)
        self.open_session.clicked.connect(self.choose_session)
        self.attach.clicked.connect(self.attach_image)
        self.generate.clicked.connect(self.generate_key)
        self.generate_missing.clicked.connect(self.confirm_missing_images)
        self.preview_result.clicked.connect(self.show_result_preview)
        self.result_history.currentIndexChanged.connect(self.select_result_version)
        self.recover.clicked.connect(self.recover_key)
        self.render.clicked.connect(lambda: self.start(
            "render", package=str(self.package), interpolation=self.interpolation.currentData()
        ))
        self.open_result.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.result)))
        )
        self.keys.currentIndexChanged.connect(self.refresh)
        self.mode.currentIndexChanged.connect(self.refresh)
        from .visual import VisualWorkflow

        self.visual = VisualWorkflow(self)
        self.visual_scroll = QScrollArea()
        self.visual_scroll.setWidgetResizable(True)
        self.visual_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.visual_scroll.setWidget(self.visual)
        outer.insertWidget(0, self.visual_scroll, 1)
        self.advanced_button = QPushButton("Advanced / model tools")
        self.advanced_button.setCheckable(True)
        self.advanced_button.toggled.connect(scroll.setVisible)
        self.advanced_button.toggled.connect(lambda enabled: self.visual_scroll.setVisible(not enabled))
        self.advanced_button.toggled.connect(lambda enabled: self.advanced_button.setText(
            "Back to visual preview" if enabled else "Advanced / model tools"
        ))
        outer.insertWidget(1, self.advanced_button)
        scroll.hide()
        self.refresh()
        self.restore_saved_versions()

    def refresh(self, *_):
        busy = self.jobs.busy
        self.mode.setEnabled(not busy and self.session is None)
        for widget in (self.import_button, self.reset_button, self.open_package):
            widget.setEnabled(not busy)
        self.extract.setEnabled(not busy and self.session is not None)
        self.suggest.setEnabled(
            not busy and self.session is not None
            and self.mode.currentData() == "dynamic"
        )
        self.target_keys.setEnabled(not busy and self.mode.currentData() == "dynamic")
        self.interpolation.setEnabled(not busy and self.mode.currentData() == "dynamic")
        self.save.setEnabled(not busy and self.frame is not None)
        self.prepare.setEnabled(not busy and self.session is not None)
        try:
            data = load_package(self.package) if self.package else None
        except (OSError, ValueError, KeyError) as exc:
            data = None
            self.note.setText("Package is unavailable or changed: " + str(exc))
        key = (
            next((k for k in data["keys"] if k["frame"] == self.keys.currentData()), None)
            if data
            else None
        )
        missing = bool(key and not key.get("ai"))
        for widget in (self.attach, self.generate, self.recover):
            widget.setEnabled(not busy and missing)
        required = min(self.target_keys.currentData(), self.package_frames)
        enough = data and (data["settings"]["mode"] == "static" or len(data["keys"]) >= required)
        self.render.setEnabled(not busy and bool(enough and all(k.get("ai") for k in data["keys"])))
        self.generate_missing.setEnabled(
            not busy and bool(enough and any(not k.get("ai") for k in data["keys"]))
        )
        ready = sum(bool(k.get("ai")) for k in data["keys"]) if data else 0
        if not data and self.reuse_package:
            try:
                ready = sum(bool(k.get("ai")) for k in load_package(self.reuse_package)["keys"])
            except (OSError, ValueError, KeyError):
                pass
        if enough:
            needed = len(data["keys"]) - ready
            self.usage_summary.setText(
                f"Verified: {len(data['keys'])} key images; reuse {ready}, generate {needed}. "
                f"Extra AI allowance: up to {needed} one-image requests. "
                "No requests until confirmed. Token/money estimates are unavailable."
            )
        else:
            available = self.package_frames if data else self.session_frames
            target = min(self.target_keys.currentData(), available)
            if self.mode.currentData() == "static":
                target = 1
            ready = min(ready, target)
            self.usage_summary.setText(
                f"Upgrade estimate: reuse up to {ready}; "
                f"new {target - ready} images / extra AI requests. "
                "Rechecked after MANO references are prepared; changed references can need more. "
                "Selecting a tier makes no AI request."
            )
        self.open_result.setEnabled(self.result is not None)
        self.preview_result.setEnabled(not busy and self.result is not None)
        self.open_session.setEnabled(not busy)
        self.result_history.setEnabled(not busy)
        if hasattr(self, "visual"):
            self.visual.sync()

    def reset(self):
        if self.library:
            self.library.activate(None)
        self.guided = False
        self.generation_error_message = ""
        self.result = None
        self.result_history.clear()
        self.result_packages.clear()
        if hasattr(self, "visual"):
            self.visual.player.clear()
            self.visual.source.setText("Choose a video to start")
        self.session = self.frame = self.package = None
        self.reuse_package = None
        self.package_frames = MAX_KEYS
        self.session_frames = MAX_KEYS
        self.target_keys.setCurrentIndex(0)
        self.keys.clear()
        self.suggestions.clear()
        self.note.setText("Choose mode and import another video. Previous files remain saved.")
        self.refresh()

    def preset_changed(self, *_):
        self.suggestions.clear()
        self.note.setText(
            f"Target: {self.target_keys.currentData()} total AI keys. "
            "Extra generated images use extra AI allowance. Suggest missing frames, "
            "view MANO, then prepare to see verified reuse/new counts before confirming. "
            "Selecting a lower preset does not delete existing keys or images."
        )
        self.refresh()

    def start(self, action, **payload):
        if self.jobs.busy:
            return
        self.generation_error_message = ""
        previous_alert = self.findChild(QMessageBox, "videoGenerationError")
        if previous_alert:
            previous_alert.close()
        folder = new_job(self.root, "video", {"action": action, **payload})
        self.note.setText(
            (
                f"Generating up to {payload['approval']['plan']['new_images']} approved images; "
                "preview follows export. Previous images/results are retained. No automatic retry."
            ) if action == "generate-missing" else
            "Working… Inputs and earlier results are retained. No automatic AI retry."
        )
        if action == "generate-missing":
            write(folder / "status.json", {"status": "queued", "phase": "ai_preparing",
                  "target_keys": payload["approval"]["plan"]["total"]})
        self.jobs.start(folder)
        self.refresh()

    def show_generation_error(self, message):
        self.generation_error_message = message
        self.note.setText(message)
        self.refresh()
        alert = QMessageBox(QMessageBox.Icon.Critical, "Generation stopped", message,
                            QMessageBox.StandardButton.Ok, self)
        alert.setObjectName("videoGenerationError")
        alert.setInformativeText("Completed frames are kept. No automatic retry. "
                                 "Check this error before confirming another request.")
        alert.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        alert.open()

    def select_suggestion(self, index):
        time_s = self.suggestions.itemData(index)
        if time_s is not None:
            self.time.setValue(time_s)

    def choose_video(self):
        if self.jobs.busy or self.editor.is_processing or (
            self.editor.studio and self.editor.studio.jobs.busy
        ):
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose source video", "", "Video (*.mp4 *.mov *.mkv *.avi *.webm)"
        )
        if path:
            key_editor = self.editor.key_editor
            if key_editor and key_editor.active:
                if not key_editor.resolve_unsaved():
                    return
                key_editor.detach()
            cached = (
                self.library.video_package(
                    self.library.remember_source(path), self.mode.currentData()
                )
                if self.library else None
            )
            self.reset()
            workspace = getattr(self.editor, "panel_workspace", None)
            if workspace:
                workspace.clear_static_photo(self.editor)
                workspace.open_video()
            if cached:
                self.load_package(cached)
                self.request_count(5)
                return
            self.guided = True
            self.start("import", video=path, mode=self.mode.currentData())

    def request_tier(self, count):
        """Confirm extra usage before a gallery button changes the target or starts work."""
        from .usage import confirm_upgrade

        if self.jobs.busy:
            self.visual.sync()
            return
        if count in (10, 15) and self.library and (self.session or self.package):
            try:
                total = min(count, self.session_frames if self.session else self.package_frames)
                seed = self.package or self.reuse_package
                reusable = 0
                if seed:
                    data = load_package(seed)
                    cached = self.library.package_for(seed, total)
                    if cached:
                        data = load_package(cached)
                    elif len(data["keys"]) < total:
                        data = load_package(self.library.best_package(seed, total))
                    reusable = min(total, sum(bool(k.get("ai")) for k in data["keys"]))
                if reusable < total and not confirm_upgrade(self, total, reusable):
                    self.visual.sync()
                    return
            except (OSError, ValueError, KeyError, TypeError) as exc:
                self.note.setText("Cannot check extra AI usage: " + str(exc) + ". No job started.")
                self.visual.sync()
                return
        self.request_count(count)

    def request_count(self, count):
        if self.jobs.busy:
            return
        self.target_keys.setCurrentIndex(self.target_keys.findData(count))
        if not self.library:
            self.note.setText("Saved versions are unavailable: " + self.library_error)
            return
        if self.package:
            data = None
            try:
                data = load_package(self.package)
                required = (
                    1 if data["settings"]["mode"] == "static" else min(count, self.package_frames)
                )
                cached = self.library.package_for(self.package, required)
                if cached is None and len(data["keys"]) > required:
                    cached = self.library.subset(self.package, required)
                if cached:
                    self.load_package(cached, restore=False)
                    self.target_keys.setCurrentIndex(self.target_keys.findData(count))
                    self.rebuild_history()
                    self.continue_generation()
                    return
                # Reuse ten available drawings even after switching back to five.
                best = self.library.best_package(self.package, required)
                if best != self.package:
                    self.load_package(best, restore=False)
                    self.target_keys.setCurrentIndex(self.target_keys.findData(count))
            except (OSError, ValueError, KeyError, TypeError) as exc:
                if data:
                    index = self.target_keys.findData(data["settings"]["key_count"])
                    if index >= 0:
                        self.target_keys.setCurrentIndex(index)
                self.note.setText(
                    "Cannot restore this version: " + str(exc) + ". No generation started."
                )
                self.refresh()
                return
        if not self.session:
            self.note.setText("Open the matching source session in Advanced to add keyframes.")
            self.refresh()
            return
        self.guided = True
        self.start(
            "automatic-prepare", session=str(self.session), key_count=count,
            time_s=self.time.value(),
            language=self.editor.language_input.text(), symbol=self.editor.symbol_input.text(),
            settings=Settings(mode=self.mode.currentData(), key_count=(
                1 if self.mode.currentData() == "static" else count
            ), label=self.label.text(), size=self.size.currentData(),
                interpolation=self.interpolation.currentData()).to_dict(),
            reuse_package=str(self.package or self.reuse_package)
            if self.package or self.reuse_package else None,
        )

    def resume_generation(self):
        """Continue the selected tier, reusing models/images and preserving AI confirmation."""
        if self.jobs.busy:
            return
        count = self.target_keys.currentData()
        try:
            if self.package:
                data = load_package(self.package)
                required = 1 if data["settings"]["mode"] == "static" else min(count, self.package_frames)
                if len(data["keys"]) >= required:
                    self.continue_generation()
                    return
            self.request_count(count)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.note.setText("Cannot continue: " + str(exc) + ". No AI request sent.")
            self.refresh()

    def continue_generation(self):
        if self.library and self.package:
            cached = self.library.result_for(self.package, self.interpolation.currentData())
            if cached:
                self.select_cached_result(cached)
                return
        self.refresh()
        if self.render.isEnabled():
            self.start("render", package=str(self.package),
                       interpolation=self.interpolation.currentData())
        elif self.generate_missing.isEnabled():
            self.confirm_missing_images()

    def choose_session(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open saved video session", "", "Session (session.json)"
        )
        if path:
            try:
                self.restore_session(Path(path).parent)
            except (OSError, ValueError, KeyError) as exc:
                self.note.setText(str(exc))
                self.refresh()

    def restore_session(self, path):
        data = read(Path(path) / "session.json")
        if data["schema"] != "mano-video-session/1":
            raise ValueError("Choose a saved video source session")
        if sha(Path(data["video"]["path"])) != data["video"]["sha256"]:
            raise ValueError("The original video changed; choose the matching source")
        if self.package and data["video"]["sha256"] != load_package(
            self.package
        )["source_video_sha256"]:
            raise ValueError("Source session belongs to another video")
        self.session = Path(path)
        self.session_frames = len(data["video"]["frame_times"])
        self.mode.setCurrentIndex(self.mode.findData(data["mode"]))
        self.time.setRange(0, data["video"]["frame_times"][-1])
        self.note.setText("Source session restored. Choose 5, 10 or 15 to continue.")
        self.refresh()

    def save_output(self, field):
        if not self.result:
            return
        from .config import local_file

        manifest = read(self.result / "manifest.json")
        if field == "video" and not manifest.get("video"):
            field = "jpeg"
        source = local_file(self.result, manifest[field])
        target, _ = QFileDialog.getSaveFileName(self, "Save output", source.name)
        if target and Path(target).resolve() != source.resolve():
            shutil.copyfile(source, target)

    def save_current(self):
        try:
            studio = self.editor.studio
            if (
                self.editor.is_processing
                or studio is None
                or studio.jobs.busy
                or not studio.preview_directory
                or studio.preview_target != studio.target()
            ):
                raise ValueError("Generate/update the current frame's MANO preview first")
            data = save_key(self.session, self.frame, studio.preview_directory)
            self.reuse_package = self.package or self.reuse_package
            self.package = None
            self.keys.clear()
            self.note.setText(
                "Saved MANO keys at " + ", ".join(f"{k['time_s']:.3f}s" for k in data["keys"])
                + ". Prepare again to reuse unchanged illustrations and add missing keys."
            )
        except (OSError, ValueError, TypeError, KeyError) as exc:
            self.note.setText(str(exc))
        self.refresh()

    def prepare_current(self):
        try:
            data = read(self.session / "session.json")
            required = min(self.target_keys.currentData(), len(data["video"]["frame_times"]))
            if data["mode"] == "dynamic" and len(data["keys"]) < required:
                raise ValueError(f"Save at least {required} MANO keys before preparing")
            studio = self.editor.studio
            if studio is None or studio.jobs.busy:
                raise ValueError("Open the MANO Studio and set its output view first")
            settings = Settings(
                mode=data["mode"],
                key_count=len(data["keys"]),
                diagnostic=True,
                label=self.label.text(),
                fps=self.fps.currentData(),
                size=self.size.currentData(),
                interpolation=self.interpolation.currentData(),
            )
            self.start(
                "prepare",
                session=str(self.session),
                camera=studio.camera(),
                settings=settings.to_dict(),
                reuse_package=str(self.reuse_package) if self.reuse_package else None,
            )
        except (OSError, ValueError, TypeError) as exc:
            self.note.setText(str(exc))

    def load_package(self, path, *, restore=True):
        data = load_package(path)
        self.package = Path(path)
        self.reuse_package = self.package
        self.package_frames = (
            len(read(self.package / "timeline.json")["frame_times_s"])
            if "timeline.json" in data["files"] else MAX_KEYS
        )
        if self.session is None:
            self.mode.setCurrentIndex(self.mode.findData(data["settings"]["mode"]))
        self.interpolation.setCurrentIndex(self.interpolation.findData(
            data["settings"].get("interpolation", "rife")
        ))
        self.keys.blockSignals(True)
        self.keys.clear()
        for key in data["keys"]:
            self.keys.addItem(
                f"{key['source_time_s']:.3f}s — " + ("PNG ready" if key.get("ai") else "needs PNG"),
                key["frame"],
            )
        self.keys.blockSignals(False)
        count = self.target_keys.findData(data["settings"]["key_count"])
        if count >= 0:
            self.target_keys.setCurrentIndex(count)
        resume = data.get("source_session")
        if self.session is None and resume and (Path(resume) / "session.json").is_file():
            try:
                self.restore_session(resume)
            except (OSError, ValueError, KeyError):
                self.note.setText("Saved source is unavailable; images can still be exported.")
        ready = sum(bool(key.get("ai")) for key in data["keys"])
        self.note.setText(
            f"{ready} of {len(data['keys'])} AI keyframes ready. "
            "Choose a higher tier to add detail; existing images are retained."
        )
        self.refresh()
        if self.library:
            self.library.remember(self.package)
            if restore:
                self.library.discover(self.package)
                self.rebuild_history()
                cached = self.library.result_for(self.package, self.interpolation.currentData())
                if cached:
                    self.select_cached_result(cached)
                    return
            self.library.activate(self.package)

    def restore_saved_versions(self):
        if not self.library:
            self.note.setText("Saved versions are unavailable: " + self.library_error)
            return
        try:
            active = self.library.resume()
            selected = self.library.data.get("active_result")
            if active:
                self.load_package(active)
                if selected and any(
                    entry["result"] == selected for entry in self.library.history(active)
                ):
                    self.select_cached_result(Path(selected))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.note.setText(
                "Saved version needs attention: " + str(exc) + ". No generation started."
            )

    def rebuild_history(self):
        if not self.library or not self.package:
            return
        self.result_history.blockSignals(True)
        self.result_history.clear()
        self.result_packages.clear()
        for entry in self.library.history(self.package):
            result = Path(entry["result"])
            count = read(result / "manifest.json")["settings"]["key_count"]
            self.result_packages[str(result)] = Path(entry["package"])
            self.result_history.addItem(
                f"Version {self.result_history.count() + 1} — {count} AI keys", str(result),
            )
        selected = self.result_history.findData(str(self.result)) if self.result else -1
        self.result_history.setCurrentIndex(selected)
        self.result_history.blockSignals(False)

    def select_cached_result(self, result):
        self.result = Path(result)
        self.result_history.blockSignals(True)
        self.result_history.setCurrentIndex(self.result_history.findData(str(self.result)))
        self.result_history.blockSignals(False)
        self.visual.player.load_result(self.result)
        if self.library:
            self.library.activate(self.package, self.result)
        self.note.setText("Saved preview restored. Reused images and video; 0 AI requests.")
        self.refresh()

    def choose_package(self):
        path = QFileDialog.getExistingDirectory(self, "Open frozen MANO package")
        if path:
            try:
                self.load_package(path)
            except (OSError, ValueError, KeyError) as exc:
                self.note.setText(str(exc))

    def attach_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import existing illustration", "", "PNG (*.png)"
        )
        if path:
            self.start("attach", package=str(self.package), frame=self.keys.currentData(), png=path)

    def generate_key(self):
        from ..generation import preflight
        from ..upload_consent import confirm_upload
        from .provider import key_prompt

        try:
            preflight("1024*1024", None)
            data = load_package(self.package)
            key = next(k for k in data["keys"] if k["frame"] == self.keys.currentData())
            consent = confirm_upload(
                self,
                self.package / key["directory"],
                reference_identity(data, key),
                "1024*1024",
                full_prompt=key_prompt(data, key),
            )
            if consent:
                self.start(
                    "generate",
                    package=str(self.package),
                    frame=key["frame"],
                    consent=consent,
                    ledger=str(self.root / "requests"),
                )
        except (OSError, ValueError, RuntimeError) as exc:
            self.show_generation_error("No request sent: " + str(exc))

    def confirm_missing_images(self):
        from ..generation import preflight
        from .usage import approve_plan, confirm_generation, generation_plan

        try:
            if not self.generate_missing.isEnabled():
                return
            preflight("1024*1024", None)
            self.generation_error_message = ""
            self.refresh()
            plan = generation_plan(self.package)
            if not confirm_generation(self, plan):
                self.note.setText("Cancelled. No AI request sent; existing images/results kept.")
                return
            approval = approve_plan(self.package, plan)
            self.start(
                "generate-missing", package=str(self.package), approval=approval,
                ledger=str(self.root / "requests"),
            )
        except (OSError, ValueError, RuntimeError) as exc:
            self.show_generation_error("No request sent: " + str(exc))

    def select_result_version(self, *_):
        selected = self.result_history.currentData()
        if selected:
            self.result = Path(selected)
            package = self.result_packages.get(str(self.result))
            if package:
                self.load_package(package, restore=False)
            interpolation = read(self.result / "manifest.json")["settings"].get(
                "interpolation", "rife"
            )
            self.interpolation.setCurrentIndex(self.interpolation.findData(interpolation))
            self.select_cached_result(self.result)

    def edit_key(self, frame, *, revision="latest"):
        from .key_editor import KeyEditor

        if self.package and not self.jobs.busy:
            if self.editor.key_editor is None:
                self.editor.key_editor = KeyEditor(self.editor, self)
            self.editor.key_editor.open_key(self.package, frame, revision)

    def show_result_preview(self):
        if self.result:
            try:
                self.visual.player.load_result(self.result)
            except (OSError, ValueError, KeyError) as exc:
                self.note.setText("Preview unavailable: " + str(exc))

    def upgrade_from_preview(self, count):
        if self.target_keys.currentData() == count:
            self.preset_changed()
        else:
            self.target_keys.setCurrentIndex(self.target_keys.findData(count))

    def recover_key(self):
        path = QFileDialog.getExistingDirectory(self, "Select persisted AI request directory")
        if path:
            self.start(
                "recover",
                package=str(self.package),
                frame=self.keys.currentData(),
                request_directory=path,
                ledger=str(self.root / "requests"),
            )

    def show_generated_model(self, preview, frame):
        if not hasattr(self.editor, "key_editor") or self.editor.key_editor is None:
            from .key_editor import KeyEditor

            self.editor.key_editor = KeyEditor(self.editor, self)
        return self.editor.key_editor.open_preview(preview, frame)

    def job_finished(self, folder, status):
        if status.get("batch_generation"):
            self.load_package(status["package"])
            if status["status"] == "complete" and self.render.isEnabled():
                self.start(
                    "render", package=str(self.package),
                    interpolation=self.interpolation.currentData(),
                )
            else:
                self.show_generation_error(status.get(
                    "message", "Images retained. Complete the selected tier before exporting."
                ))
        elif status.get("revision_prepared"):
            self.session = None
            self.result = None
            self.visual.player.clear()
            self.load_package(status["package"])
            QTimer.singleShot(0, self.continue_generation)
        elif status.get("automatic_prepared"):
            self.session = Path(status["session"])
            self.load_package(status["package"])
            first = load_package(self.package)["keys"][0]
            self.edit_key(first["frame"])
            QTimer.singleShot(0, self.continue_generation)
        elif status.get("status") == "review_required" and status.get("blocked_preview"):
            # Old stopped sessions already contain a real model. Display it without refitting or AI.
            self.guided = False
            self.frame = status["blocked_frame"]
            if self.session:
                try:
                    save_key(self.session, self.frame, status["blocked_preview"])
                except (OSError, ValueError, KeyError) as exc:
                    self.note.setText("Could not restore generated model: " + str(exc))
                    self.refresh()
                    return
            self.note.setText("Skeleton and MANO ready. Surface findings recorded; 0 AI requests.")
            self.show_generated_model(status["blocked_preview"], self.frame)
        elif status.get("status") != "complete":
            self.guided = False
            if status.get("blocked_frame"):
                self.frame = status["blocked_frame"]
                self.time.setValue(self.frame["time_s"])
            self.show_generation_error(status.get(
                "message", "Job did not complete; inspect " + str(folder)
            ))
        elif "session" in status:
            self.session, self.frame, self.package = Path(status["session"]), None, None
            self.reuse_package = None
            self.package_frames = MAX_KEYS
            self.session_frames = len(status["video"]["frame_times"])
            self.keys.clear()
            self.suggestions.clear()
            self.time.setRange(0, status["video"]["frame_times"][-1])
            self.note.setText(
                "Step 1: Suggest the default 5 keys. Load each frame, view skeleton/MANO "
                "and save it, then prepare references. No AI allowance is used in this step."
            )
            if self.guided:
                QTimer.singleShot(0, lambda: self.request_count(5))
        elif "suggestions" in status:
            self.suggestions.clear()
            for frame in status["suggestions"]:
                self.suggestions.addItem(f"Key at {frame['time_s']:.3f}s", frame["time_s"])
            self.note.setText(
                f"Target {status.get('requested_key_count', self.target_keys.currentData())}; "
                f"{len(status['suggestions'])} missing source frames suggested. "
                "Short clips use available frames; saved keys are kept. "
                "View skeleton/MANO and generate only missing illustrations. "
                "The first saved key is held before its timestamp; capture the opening frame too."
            )
        elif "frame" in status and isinstance(status["frame"], dict):
            candidate = status["frame"]
            if self.editor.is_processing or (self.editor.studio and self.editor.studio.jobs.busy):
                self.note.setText("Photo Editor is busy; load this frame again when it finishes.")
            else:
                self.editor.select_image(Path(candidate["path"]))
                if self.editor.controller.state.image_path == Path(candidate["path"]):
                    self.frame = candidate
                    self.preview.setPixmap(QPixmap(candidate["path"]).scaledToHeight(140))
                    self.note.setText(
                        f"Loaded {candidate['time_s']:.3f}s. "
                        "Detect skeleton and generate MANO, then save key."
                    )
        elif "result" in status:
            self.result = Path(status["result"])
            if self.library:
                self.library.remember_result(self.package, self.result)
                self.library.activate(self.package, self.result)
            self.rebuild_history()
            self.result_history.setCurrentIndex(self.result_history.findData(str(self.result)))
            self.note.setText(
                "Preview this result. Not satisfied? Add keys; old versions stay saved."
            )
            self.show_result_preview()
        elif "package" in status:
            self.load_package(status["package"])
            self.note.setText(
                f"Frozen package ready; reused {status.get('reused_ai_keys', 0)} illustrations. "
                "Step 2: Review AI allowance and confirm missing images; "
                "preview opens after export."
            )
        self.refresh()

    def closeEvent(self, event):
        self.visual.player.media.pause()
        if self.jobs.busy:
            event.ignore()
            self.hide()
        else:
            super().closeEvent(event)
