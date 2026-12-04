"""Isolated customer-demo studio, preserving the existing skeleton editor."""

from __future__ import annotations

import shutil
from dataclasses import asdict
from pathlib import Path

import numpy as np
from fingerspelling_asset_generator.widgets import ImagePreview
from PySide6.QtCore import QByteArray, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from cv_experiment.schema3 import documents_from_skeleton

from .common import (
    config,
    export_result,
    fingerprint,
    freeze_photo,
    new_job,
    read,
    sha,
    validate_svg,
    write,
)
from .jobs import Jobs
from .loading import LoadingView
from .view_camera import front_camera, orbit_camera

DARK = (
    "QWidget {background:#20252b;color:#eef2f5;} "
    "QPushButton,QComboBox,QLineEdit,QDoubleSpinBox "
    "{background:#343e48;color:#fff;border:1px solid "
    "#8294a5;padding:6px;} QPushButton:disabled {color:#9ba6af;} "
    "QLabel {background:transparent;}"
)


def status_message(status):
    """Show bounded operational guidance, never raw provider error text."""
    code = status.get("status")
    error = str(status.get("error_code") or "").lower()
    if code == "png_ready_vector_failed" and status.get("vector_error") == "structure_rejected":
        return (
            "PNG saved. SVG conversion did not pass structure checks; no SVG was exported. "
            "You can export the PNG. Repeating this conversion may fail again. "
            "No AI retry is needed."
        )
    if code == "complete" and status.get("svg") and status.get("png"):
        if status.get("vector_boundary_fallback"):
            return (
                "SVG ready. Some boundaries use conservative tracing to preserve structure; "
                "inspect the curves. Select SVG, then Export current result."
            )
        return "SVG ready. Select SVG above, then Export current result to save it."
    if status.get("http_status") in (401, 403):
        return (
            "AI authentication was rejected. Check the local account "
            "credentials; no automatic retry."
        )
    if "quota" in error or "balance" in error:
        return (
            "Free image allowance is unavailable. Check free-only protection; "
            "no paid fallback or retry."
        )
    return {
        "complete": "Completed",
        "rate_limited_no_auto_retry": "AI service is busy. This request was not retried.",
        "rejected_no_auto_retry": (
            "AI request was rejected. Check account access; no automatic retry."
        ),
        "outcome_unknown_no_auto_retry": (
            "AI response timed out or was unreadable. Outcome unknown; check "
            "the saved request before any new generation."
        ),
        "server_error_outcome_unknown_no_retry": (
            "AI service error. Outcome unknown; no automatic retry."
        ),
        "interrupted_unknown": (
            "Work was interrupted. Check the saved request before any new generation."
        ),
        "download_failed": (
            "Image was generated but download failed. Use Check last AI "
            "request to resume its download."
        ),
        "png_ready_vector_failed": (
            "PNG saved; automatic SVG conversion failed. Use Convert current PNG to SVG "
            "to retry conversion locally, without another AI request."
        ),
        "failed_to_start": "Background worker could not start. Check the local Python setup.",
    }.get(code, "This step could not complete. Previous results remain available.")


class Studio(QMainWindow):
    def __init__(self, editor):
        super().__init__(editor, Qt.WindowType.Window)
        self.editor = editor
        self.settings = config()
        self.root = Path(self.settings["output_root"])
        self.setWindowTitle("Hand Illustration Studio — D01")
        self.jobs = Jobs(self)
        self.jobs.finished.connect(self.finished)
        self.preview_directory = None
        self.preview_target = None
        self.scales = None
        self.import_photo = None
        self.mano_resume = None
        self.output_camera = None
        self.references = None
        self.records = []
        self.result_index = -1
        self.result_photo = self.photo_identity()
        self.want_ai = False
        self.dark = False
        self.preview_status = "Update preview after adjusting targets in the editor."
        self._build()
        # QtInteractor/layout construction can change the parent's initial size.
        # Size the finished window, bounded by the current screen's work area.
        available = self.screen().availableGeometry()
        width = min(1440, max(300, available.width() - 48))
        height = min(900, max(300, available.height() - 64))
        self.setMinimumSize(min(1120, width), min(680, height))
        self.resize(width, height)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(450)
        self.jobs.busy_changed.connect(self.refresh)

    def _build(self):
        root = QWidget()
        outer = QVBoxLayout(root)
        self.setCentralWidget(root)
        title = QLabel("3D preview → choose view → line preview or AI illustration")
        title.setStyleSheet("font-size:19px;font-weight:600")
        outer.addWidget(title)
        row = QHBoxLayout()
        outer.addLayout(row)
        self.update_button = QPushButton("Update 3D preview")
        self.update_button.setParent(self)
        self.update_button.hide()
        self.update_button.clicked.connect(self.update_preview)
        self.use_view = QPushButton("Use current view")
        self.use_view.setParent(self)
        self.use_view.hide()
        self.use_view.clicked.connect(self.freeze_camera)
        self.reset_view = QPushButton("Reset view")
        row.addWidget(self.reset_view)
        self.reset_view.clicked.connect(self.reset_camera)
        self.size = QComboBox()
        self.size.addItem("2048 × 2048", "2048*2048")
        self.size.addItem("1024 × 1024", "1024*1024")
        row.addWidget(self.size)
        self.theme_button = QPushButton("Dark background")
        self.theme_button.setToolTip("Change only the SVG preview background and ink color")
        self.theme_button.clicked.connect(self.toggle_theme)
        self.note = QLabel()
        self.note.setWordWrap(True)
        outer.addWidget(self.note)
        split = QSplitter()
        outer.addWidget(split, 1)
        from pyvistaqt import QtInteractor

        self.view_pane = QWidget()
        view_layout = QVBoxLayout(self.view_pane)
        view_layout.setContentsMargins(0, 0, 0, 0)
        self.plot = QtInteractor(self.view_pane)
        self.plot.set_background("#eef0f2")
        self.plot.enable_custom_trackball_style(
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
        viewport_row = QHBoxLayout()
        view_layout.addLayout(viewport_row, 1)
        self.view_stack = QStackedWidget()
        self.view_stack.addWidget(self.plot)
        self.loading_view = LoadingView()
        self.view_stack.addWidget(self.loading_view)
        viewport_row.addWidget(self.view_stack, 1)
        pitch_column = QVBoxLayout()
        viewport_row.addLayout(pitch_column)
        pitch_column.addWidget(QLabel("Tilt"))
        self.pitch = QSlider(Qt.Orientation.Vertical)
        self.pitch.setRange(0, 360)
        self.pitch.setEnabled(False)
        self.pitch.setAccessibleName("Vertical rotation 0 to 360 degrees")
        self.pitch.valueChanged.connect(lambda _: self.rotate_view(self.rotation.value()))
        pitch_column.addWidget(self.pitch, 1)
        self.pitch_angle = QLabel("0°")
        pitch_column.addWidget(self.pitch_angle)
        rotation_row = QHBoxLayout()
        view_layout.addLayout(rotation_row)
        rotation_row.addWidget(QLabel("Rotate model"))
        self.rotation = QSlider(Qt.Orientation.Horizontal)
        self.rotation.setRange(0, 360)
        self.rotation.setEnabled(False)
        self.rotation.setAccessibleName("Rotate model 0 to 360 degrees")
        self.rotation.setToolTip("Turn the view around the whole model. Hand pose is unchanged.")
        rotation_row.addWidget(self.rotation, 1)
        self.rotation_angle = QLabel("0°")
        self.rotation_angle.setMinimumWidth(42)
        rotation_row.addWidget(self.rotation_angle)
        view_layout.addWidget(QLabel("Drag to move • Scroll to zoom"))
        self.rotation.valueChanged.connect(self.rotate_view)
        split.addWidget(self.view_pane)
        pane = QWidget()
        layout = QVBoxLayout(pane)
        split.addWidget(pane)
        formats = QHBoxLayout()
        layout.addLayout(formats)
        formats.addWidget(self.theme_button)
        self.format_buttons = {}
        for suffix, label in ((".svg", "SVG"), (".png", "Original PNG")):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setEnabled(False)
            button.clicked.connect(lambda checked=False, suffix=suffix: self.show_format(suffix))
            self.format_buttons[suffix] = button
            formats.addWidget(button)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.empty_result = QLabel("Generate a line drawing or AI illustration for this photo.")
        self.empty_result.setWordWrap(True)
        self.empty_result.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stack.addWidget(self.empty_result)
        self.svg = QSvgWidget()
        self.svg.setMinimumSize(0, 0)
        # A large SVG's intrinsic pixel size must not resize the window.
        self.svg.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.svg.setStyleSheet("background:white;")
        self.stack.addWidget(self.svg)
        self.png = ImagePreview()
        self.png.setMinimumSize(0, 0)
        self.stack.addWidget(self.png)
        self.result_loading = LoadingView()
        self.stack.addWidget(self.result_loading)
        self.result_note = QLabel("No output for this photo yet.")
        self.result_note.setWordWrap(True)
        layout.addWidget(self.result_note)
        buttons = QHBoxLayout()
        outer.addLayout(buttons)
        self.line_button = QPushButton("Preview line drawing")
        buttons.addWidget(self.line_button)
        self.line_button.clicked.connect(self.start_references)
        self.ai_button = QPushButton("Generate AI illustration")
        buttons.addWidget(self.ai_button)
        self.ai_button.clicked.connect(self.generate_ai)
        self.refine_button = QPushButton("Refine AI illustration")
        self.refine_button.clicked.connect(self.refine_current)
        buttons.addWidget(self.refine_button)
        self.compare_button = QPushButton("Compare versions")
        self.compare_button.clicked.connect(self.compare_versions)
        buttons.addWidget(self.compare_button)
        self.trace_button = QPushButton("Vectorize saved PNG")
        self.trace_button.setParent(self)
        self.trace_button.hide()
        self.trace_button.clicked.connect(self.choose_png)
        self.stop_button = QPushButton("Stop waiting")
        buttons.addWidget(self.stop_button)
        self.stop_button.clicked.connect(self.stop_waiting)
        self.export_button = QPushButton("Export current result")
        buttons.addWidget(self.export_button)
        self.export_button.clicked.connect(self.export_selected)
        file_menu = self.menuBar().addMenu("File")
        self.open_result_action = file_menu.addAction("Open result...")
        self.open_result_action.triggered.connect(self.open_saved)
        self.resume_action = file_menu.addAction("Open editing session...")
        self.resume_action.triggered.connect(self.resume_mano)
        self.save_session_action = file_menu.addAction("Save editing session...")
        self.save_session_action.triggered.connect(self.save_mano)
        tools = self.menuBar().addMenu("Tools")
        self.trace_action = tools.addAction("Convert PNG file to SVG...")
        self.trace_action.triggered.connect(self.choose_png)
        self.recovery_action = tools.addAction("Check last AI request / resume download")
        self.recovery_action.triggered.connect(self.recover_request)
        if Path(self.settings.get("demo_png", "")).is_file():
            examples = self.menuBar().addMenu("Examples")
            examples.addAction("Open pregenerated sample").triggered.connect(self.open_sample)
        self.retry_button = QPushButton("Convert current PNG to SVG")
        buttons.insertWidget(2, self.retry_button)
        self.retry_button.clicked.connect(self.retry_png)
        self.recovery_button = QPushButton("Check last AI request / resume download")
        buttons.insertWidget(3, self.recovery_button)
        self.recovery_button.clicked.connect(lambda: self.recover_request(self.jobs.directory))
        self.task_note = QLabel("Offline preview and saved-PNG conversion do not call AI.")
        self.task_note.setWordWrap(True)
        outer.addWidget(self.task_note)
        disclaimer = QLabel(
            "Structural preview only • Check gesture and contact • AI is PNG "
            "generation followed by vectorization • Not approved for "
            "publication"
        )
        disclaimer.setWordWrap(True)
        outer.addWidget(disclaimer)
        split.setSizes([640, 580])

    def target(self):
        sk = self.editor.editor_session.current if self.editor.editor_session else None
        photo = self.editor.controller.state.image_path
        if sk is None or photo is None:
            return None
        try:
            return fingerprint({"skeleton": asdict(sk), "photo": sha(photo)})
        except OSError:
            return None

    def current_id(self):
        if (
            not self.preview_directory
            or self.preview_target != self.target()
            or not self.output_camera
        ):
            return None
        return fingerprint(
            {
                "targets": self.preview_target,
                "mesh": sha(self.preview_directory / "meshes.npz"),
                "camera": self.camera(),
                "size": self.size.currentData(),
            }
        )

    def refresh(self, *args):
        self.reset_results_for_photo()
        target = self.target()
        ready = target is not None and self.preview_target == target
        self.update_button.setEnabled(
            target is not None and not self.jobs.busy and not self.editor.is_processing
        )
        self.use_view.setEnabled(ready and not self.jobs.busy)
        self.reset_view.setEnabled(self.preview_directory is not None)
        self.line_button.setEnabled(
            ready and self.output_camera is not None and not self.jobs.busy
        )
        self.ai_button.setEnabled(self.line_button.isEnabled())
        self.trace_button.setEnabled(not self.jobs.busy)
        self.stop_button.setEnabled(self.jobs.busy)
        self.stop_button.setVisible(self.jobs.busy and not self.jobs.detached)
        self.trace_action.setEnabled(not self.jobs.busy)
        self.open_result_action.setEnabled(not self.jobs.busy)
        self.resume_action.setEnabled(target is not None and not self.jobs.busy)
        self.save_session_action.setEnabled(
            ready and bool(self.preview_directory) and not self.jobs.busy
        )
        self.recovery_action.setEnabled(not self.jobs.busy)
        suffixes = {Path(r["path"]).suffix.lower() for r in self.records}
        self.retry_button.setVisible(".png" in suffixes and ".svg" not in suffixes)
        self.retry_button.setEnabled(not self.jobs.busy)
        state = read(self.jobs.directory / "status.json") if self.jobs.directory else {}
        job = read(self.jobs.directory / "job.json") if self.jobs.directory else {}
        self.recovery_button.setVisible(
            not self.jobs.busy and job.get("kind") == "generate"
            and (
                job.get("input_id") == self.current_id()
                or (job.get("mode") == "refine"
                    and job.get("display_photo") == self.photo_identity())
            )
            and state.get("status") in (
                "download_failed", "outcome_unknown_no_auto_retry",
                "server_error_outcome_unknown_no_retry", "interrupted_unknown",
            )
        )
        self.theme_button.setEnabled(".svg" in suffixes and not self.jobs.busy)
        self.export_button.setEnabled(bool(self.records))
        self.note.setText(
            self.preview_status
            + (
                "\nTargets changed — return to the skeleton editor and Update 3D Preview."
                if self.preview_directory and not ready
                else ""
            )
            + (
                "\nLine preview and AI references use the current view when clicked. "
                "The source skeleton stays unchanged; fitting affects this preview only."
            )
        )
        preview_busy = (
            self.jobs.busy and read(self.jobs.directory / "job.json").get("kind") == "preview"
        )
        self.view_stack.setCurrentWidget(self.loading_view if preview_busy else self.plot)
        self.rotation.setEnabled(hasattr(self, "home_camera") and not preview_busy)
        self.pitch.setEnabled(hasattr(self, "home_camera") and not preview_busy)
        self.update_result_note()
        self.refresh_result_loading()
        from .refinement import refresh_actions

        refresh_actions(self)

    def refine_current(self):
        from .refinement import begin

        try:
            begin(self)
        except (OSError, ValueError) as exc:
            self.task_note.setText(
                "Could not prepare refinement. Previous results remain available. "
                + type(exc).__name__
            )

    def compare_versions(self):
        from .refinement import compare

        compare(self)

    def refresh_result_loading(self):
        busy = self.jobs.busy and not self.jobs.detached
        job = read(self.jobs.directory / "job.json") if busy else {}
        kind = job.get("kind")
        result_busy = busy and kind in ("generate", "recover", "trace", "references")
        if result_busy:
            state = read(self.jobs.directory / "status.json")
            if kind == "trace" or state.get("phase") == "vectorizing":
                title, detail = "Converting PNG to SVG…", "Local conversion — no new AI request."
            elif kind == "references":
                title = "Preparing reference images…"
                detail = "Preparing the current pose and view."
            elif kind == "recover":
                title, detail = "Retrieving saved AI result…", "No new generation request."
            else:
                title = (
                    "Refining AI illustration…" if job.get("mode") == "refine"
                    else "Generating AI illustration…"
                )
                detail = "SVG conversion will follow automatically."
            self.result_loading.set_message(title, detail)
            self.result_note.setText(title + "\n" + detail)
            self.stack.setCurrentWidget(self.result_loading)
            for button in self.format_buttons.values():
                button.setEnabled(False)
            self.export_button.setEnabled(False)
        elif self.stack.currentWidget() is self.result_loading:
            if 0 <= self.result_index < len(self.records):
                self.show_record(self.result_index)
            else:
                self.stack.setCurrentWidget(self.empty_result)
                self.update_format_buttons()

    def update_preview(self):
        if self.jobs.busy or not self.target():
            return
        photo = self.editor.controller.state.image_path
        photo_id = sha(photo)
        if self.import_photo != photo_id:
            self.scales = None
        previous = self.mano_resume or (
            self.preview_directory if self.import_photo == photo_id else None
        )
        if previous and (
            not (Path(previous) / "native-state.json").is_file()
            or read(Path(previous) / "job.json").get("photo", {}).get("original_sha256") != photo_id
        ):
            previous = None
        if previous and not (
            read(Path(previous) / "native-state.json").get("editor_targets")
            or (Path(previous) / "targets").is_dir()
        ):
            # Legacy exported sessions have no source skeleton snapshot. Rebuild
            # from the current editor instead of treating fitted joints as input.
            previous = None
        payload = {"input_id": self.target(), "scales": self.scales, "backend": "hamer_mano"}
        if previous:
            payload.update(
                mano_previous=str(previous),
                mano_previous_sha256=sha(Path(previous) / "native-state.json"),
            )
        job = new_job(self.root, "preview", payload)
        docs = documents_from_skeleton(self.editor.editor_session.current)
        for name in ("body", "left_hand", "right_hand"):
            write(job / "targets" / f"{name}.json", getattr(docs, name))
        if not previous:
            original = documents_from_skeleton(self.editor.editor_session.original)
            for name in ("body", "left_hand", "right_hand"):
                write(job / "original-targets" / f"{name}.json", getattr(original, name))
        photo_record = freeze_photo(photo, job)
        data = read(job / "job.json")
        data["photo"] = photo_record
        write(job / "job.json", data)
        self.import_photo = photo_id
        self.task_note.setText("Updating hand preview in the background… targets remain editable.")
        self.jobs.start(job)

    def set_camera(self, camera):
        c = self.plot.camera
        c.position = camera["position"]
        c.focal_point = camera["focal_point"]
        c.up = camera["view_up"]
        c.parallel_scale = camera["parallel_scale"]
        self.plot.reset_camera_clipping_range()
        self.plot.render()

    def show_mesh(self, path):
        import pyvista as pv

        # Validate and construct before touching the previous valid scene.
        with np.load(path, allow_pickle=False) as d:
            polys = []
            for i in range(sum(k.startswith("vertices_") for k in d.files)):
                v, f = d[f"vertices_{i}"], d[f"faces_{i}"]
                if not np.isfinite(v).all() or len(f) == 0:
                    raise ValueError("Invalid preview mesh")
                polys.append(pv.PolyData(v, np.column_stack([np.full(len(f), 3), f]).ravel()))
        points = np.concatenate([poly.points for poly in polys])
        home = front_camera(points, self.plot.width() / max(self.plot.height(), 1))
        old = getattr(self, "mesh_actors", [])
        added = []
        try:
            for poly in polys:
                added.append(
                    self.plot.add_mesh(
                        poly, color="#c5b8a3", smooth_shading=True, reset_camera=False, render=False
                    )
                )
        except Exception:
            for actor in added:
                self.plot.remove_actor(actor, reset_camera=False, render=False)
            self.plot.render()
            raise
        for actor in old:
            self.plot.remove_actor(actor, reset_camera=False, render=False)
        self.mesh_actors = added
        self.plot.enable_parallel_projection()
        # Each successful update gets a new front-facing home, including its true center.
        # Never reuse the previous mesh's pan, pivot or framing.
        self.view_points = points
        self.home_camera = home
        self.set_camera(home)
        with QSignalBlocker(self.rotation):
            self.rotation.setValue(0)
        self.rotation_angle.setText("0°")
        with QSignalBlocker(self.pitch):
            self.pitch.setValue(0)
        self.pitch_angle.setText("0°")
        self.rotation.setEnabled(True)
        self.pitch.setEnabled(True)

    def rotate_view(self, degrees):
        self.rotation_angle.setText(f"{degrees}°")
        if not hasattr(self, "home_camera"):
            return
        self.pitch_angle.setText(f"{self.pitch.value()}°")
        camera = orbit_camera(
            self.camera(), self.home_camera["focal_point"], degrees, self.pitch.value()
        )
        self.set_camera(camera)

    def camera(self):
        c = self.plot.camera
        return {
            "position": list(c.position),
            "focal_point": list(c.focal_point),
            "view_up": list(c.up),
            "parallel_scale": float(c.parallel_scale),
            "projection": "orthographic",
            "canvas": [512, 512],
        }

    def freeze_camera(self):
        if self.preview_target != self.target():
            return
        self.output_camera = self.camera()
        self.refresh()
        self.task_note.setText(
            "Current view selected. New previews capture the view when clicked."
        )

    def reset_camera(self):
        if hasattr(self, "view_points"):
            self.home_camera = front_camera(
                self.view_points, self.plot.width() / max(self.plot.height(), 1)
            )
            self.set_camera(self.home_camera)
            with QSignalBlocker(self.rotation):
                self.rotation.setValue(0)
            self.rotation_angle.setText("0°")
            with QSignalBlocker(self.pitch):
                self.pitch.setValue(0)
            self.pitch_angle.setText("0°")
        self.task_note.setText("View reset. The next line preview will use this view.")

    def start_references(self):
        if self.jobs.busy or not self.current_id():
            return
        self.output_camera = self.camera()
        source = self.preview_directory
        job = new_job(
            self.root,
            "references",
            {
                "input_id": self.current_id(),
                "target_id": self.preview_target,
                "preview_directory": str(source),
                "mesh_sha256": sha(source / "meshes.npz"),
                "pose_sha256": sha(source / "pose.json"),
                "camera": self.output_camera,
                "size": self.size.currentData(),
                "model": read(source / "pose.json")["asset_version"],
                "asset_manifest_sha256": read(source / "status.json")["asset_manifest_sha256"],
                "complete_pose": read(source / "pose.json"),
                "photo": read(source / "job.json")["photo"],
                "vectorizer": "M02 v04 + verified boundary recovery v1; 1024 raster normalization",
                "reference_order": ["photo.png", "shaded.png", "structure.png"],
            },
        )
        shutil.copyfile(source / "photo.png", job / "photo.png")
        self.task_note.setText("Rendering current frozen meshes and visible vector fragments…")
        self.jobs.start(job)

    def generate_ai(self):
        if self.jobs.busy or not self.current_id():
            return
        from .generation import preflight

        try:
            preflight(self.size.currentData(), self.settings.get("quota_confirmation"))
        except Exception:
            self.task_note.setText(
                "AI unavailable: configure the local API key and matching region. No request sent."
            )
            return
        # The explicit click is consumed only for this frozen version.
        if (
            not self.references
            or read(self.references / "job.json")["input_id"] != self.current_id()
        ):
            self.want_ai = True
            self.start_references()
            return
        self.submit_ai()

    def submit_ai(self):
        source = self.references
        if read(source / "job.json")["input_id"] != self.current_id():
            self.task_note.setText(
                "Settings changed during preparation. Review the references and "
                "click Generate again. No request sent."
            )
            return
        from .generation import preflight

        try:
            preflight(self.size.currentData(), self.settings.get("quota_confirmation"))
        except Exception:
            self.task_note.setText("API key or region configuration unavailable. No request sent.")
            return
        from .upload_consent import confirm_upload

        consent = confirm_upload(self, source, self.current_id(), self.size.currentData())
        if consent is None:
            self.task_note.setText("Generation cancelled. No request sent.")
            return
        if consent["input_id"] != self.current_id():
            self.task_note.setText("Settings changed. Click Generate again. No request sent.")
            return
        job = new_job(
            self.root,
            "generate",
            {
                "input_id": self.current_id(),
                "size": self.size.currentData(),
                "references_directory": str(source),
                "reference_hashes": {
                    n: sha(source / n) for n in ("photo.png", "shaded.png", "structure.png")
                },
                "upload_consent": consent,
                "prompt_text": consent["prompt_text"],
                "additional_prompt": consent["additional_prompt"],
                "ledger": str(self.root / "requests"),
            },
        )
        self.task_note.setText(
            "AI request in progress. Stopping local waiting does not cancel "
            "the server request or its usage."
        )
        self.jobs.start(job)

    def choose_png(self):
        name, _ = QFileDialog.getOpenFileName(
            self, "Open existing generated PNG", "", "PNG (*.png)"
        )
        if name:
            self.trace_file(
                Path(name),
                {"source": "user-selected existing PNG", "current_pose_association": False},
            )

    def trace_file(self, path, provenance):
        if self.jobs.busy:
            return
        job = new_job(
            self.root,
            "trace",
            {
                "input_id": provenance.get("input_id"),
                "png_sha256": sha(path),
                "display_photo": self.photo_identity(),
                "provenance": provenance,
                "vectorizer": "M02 v04 + verified boundary recovery v1",
            },
        )
        shutil.copyfile(path, job / "original.png")
        self.add_record(job / "original.png", "Saved PNG", job, provenance.get("input_id"))
        self.task_note.setText(
            "Converting saved PNG locally. No AI request; original PNG "
            "retained even if tracing fails."
        )
        self.jobs.start(job)

    def finished(self, dest, status):
        job = read(dest / "job.json")
        kind = job["kind"]
        late = bool(job.get("input_id")) and job["input_id"] != (
            self.target() if kind == "preview" else self.current_id()
        )
        if job.get("mode") == "refine":
            from .revisions import context

            late = context(self.records, self.photo_identity()) != job.get("refinement_context")
        late = late or ("display_photo" in job and job["display_photo"] != self.photo_identity())
        ok = status["status"] == "complete"
        detached = status.get("local_wait_detached", False)
        if kind == "preview" and ok and not late and not detached:
            try:
                self.show_mesh(dest / "meshes.npz")
            except Exception:
                self.task_note.setText(
                    "Could not display this adjustment. Previous preview remains available."
                )
                return
            self.preview_directory = dest
            self.preview_geometry_accepted = status.get("geometry_accepted", True)
            self.mano_resume = None
            self.preview_target = job["input_id"]
            self.scales = status["scales"]
            if self.output_camera is None:
                self.output_camera = self.camera()
            max_error = max(x["max_target_error_m"] for x in status["diagnostics"].values()) * 1000
            self.preview_status = (
                f"Preview updated • targets approximated, maximum offset {max_error:.1f} mm. "
                "Fixed hand shape; contact not validated."
            )
        if kind == "references" and ok:
            if not late and not detached:
                self.references = dest
            self.add_record(
                dest / "structure.svg",
                "Line preview",
                dest,
                job["input_id"],
                not late and not detached,
            )
            self.add_record(
                dest / "shaded.png", "Frozen 3D reference", dest, job["input_id"], False
            )
        elif kind in ("trace", "generate", "recover"):
            for field, label in (
                ("png", "AI PNG" if kind in ("generate", "recover") else "Saved PNG"),
                ("svg", "AI SVG" if kind in ("generate", "recover") else "Smoothed SVG"),
            ):
                if status.get(field):
                    self.add_record(
                        dest / status[field],
                        label.replace("AI", "Refined") if job.get("mode") == "refine" else label,
                        dest,
                        job.get("input_id"),
                        not late and not detached,
                    )
        if (
            kind == "preview"
            and ok
            and not late
            and not detached
            and status.get("backend") == "hamer_mano"
        ):
            crossings = sum(
                v.get("self_intersections", v.get("cross_region_intersections", 0))
                for v in status["diagnostics"].values()
            )
            crossings += status.get("interhand_intersections", 0)
            residual_mm = max(
                (v.get("max_target_error_m", 0.0) for v in status["diagnostics"].values()),
                default=0.0,
            ) * 1000
            self.preview_status = (
                "Hand pose ready for editing. Standard hand shape; contact requires review."
                + (
                    f" Skeleton fitting offset: up to {residual_mm:.1f} mm."
                    if residual_mm > 1.0
                    else ""
                )
                + (
                    " Surface intersections remain; inspect the generated line drawing "
                    "or AI result."
                    if crossings
                    else ""
                )
            )
        self.task_note.setText(
            (
                status.get("message", "Unable to complete this adjustment")
                if status["status"] == "adjustment_rejected"
                or (not ok and job.get("backend") == "hamer_mano")
                else status_message(status)
            )
            + (" — saved for earlier settings; current state was not replaced." if late else "")
            + (" — local waiting was stopped; files remain saved locally." if detached else "")
            + (
                " — unable to complete this adjustment; last valid preview retained."
                if kind == "preview" and not ok
                else ""
            )
        )
        self.refresh()
        if self.want_ai:
            self.want_ai = False
            if kind == "references" and ok and not late and not detached:
                QTimer.singleShot(0, self.submit_ai)

    def photo_identity(self):
        path = self.editor.controller.state.image_path
        return str(path) if path else None

    def reset_results_for_photo(self):
        photo = self.photo_identity()
        if photo != self.result_photo:
            self.result_photo = photo
            self.records.clear()
            self.result_index = -1
            self.stack.setCurrentWidget(self.empty_result)
            self.result_note.setText("No output for this photo yet.")
            self.update_format_buttons()

    def update_format_buttons(self):
        for suffix, button in self.format_buttons.items():
            button.setEnabled(any(Path(r["path"]).suffix.lower() == suffix for r in self.records))
            button.setChecked(
                0 <= self.result_index < len(self.records)
                and Path(self.records[self.result_index]["path"]).suffix.lower() == suffix
            )

    def show_format(self, suffix):
        for i, record in enumerate(self.records):
            if Path(record["path"]).suffix.lower() == suffix:
                self.show_record(i)
                return

    def add_record(self, path, label, dest, input_id, select=True):
        # Only the latest operation's SVG/PNG pair belongs in the current UI.
        # Non-current/late results and internal shaded references remain on disk.
        if not select:
            return
        self.reset_results_for_photo()
        record = {"path": str(path), "label": label, "directory": str(dest), "input_id": input_id}
        if self.records and self.records[0]["directory"] != str(dest):
            self.records.clear()
        suffix = Path(path).suffix.lower()
        self.records[:] = [r for r in self.records if Path(r["path"]).suffix.lower() != suffix]
        self.records.append(record)
        self.show_record(len(self.records) - 1)

    def show_record(self, index):
        if not 0 <= index < len(self.records):
            return
        self.result_index = index
        self.update_format_buttons()
        r = self.records[index]
        path = Path(r["path"])
        if not path.is_file():
            self.result_note.setText("Saved result is unavailable at its recorded path.")
            return
        if path.suffix.lower() == ".svg":
            try:
                text = validate_svg(path)
            except (ValueError, OSError):
                self.result_note.setText("Unsupported SVG; previous display retained.")
                return
            # Preview tint only; never write modified SVG back to the result.
            color = "#eef2f5" if self.dark else "#20252b"
            self.svg.load(QByteArray(text.replace("currentColor", color).encode()))
            self.svg.renderer().setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
            self.svg.setStyleSheet("background:" + ("#20252b" if self.dark else "#ffffff") + ";")
            self.stack.setCurrentWidget(self.svg)
        else:
            self.png.show_image(QPixmap(str(path)))
            self.stack.setCurrentWidget(self.png)
        self.update_result_note()

    def update_result_note(self):
        i = self.result_index
        if not 0 <= i < len(self.records):
            return
        r = self.records[i]
        ident = r.get("input_id")
        state = (
            "Corresponds to previous settings — regenerate to match current edits."
            if ident and ident != self.current_id()
            else (
                "Matches current pose and view."
                if ident
                else "Pregenerated / external result. Not associated with the current 3D pose."
            )
        )
        if r["label"].startswith("Refined"):
            state = (
                "Edited from the saved AI image; no new 3D fit. "
                + ("Original references belong to earlier settings." if ident != self.current_id()
                   else "Original reference settings retained.")
            )
        self.result_note.setText(
            r["label"] + "\n" + state + "\nGesture and anatomy review pending."
        )

    def export_selected(self):
        i = self.result_index
        if not 0 <= i < len(self.records):
            return
        r = self.records[i]
        source = Path(r["path"])
        name, _ = QFileDialog.getSaveFileName(
            self,
            "Export result",
            source.name,
            source.suffix[1:].upper() + " (*" + source.suffix + ")",
        )
        if not name:
            return
        target = Path(name)
        if target.suffix.lower() != source.suffix.lower():
            target = target.with_suffix(source.suffix)
        try:
            metadata = (
                read(Path(r["directory"]) / "job.json")
                if (Path(r["directory"]) / "job.json").is_file()
                else r
            )
            export_result(source, target, {"record": r, "input": metadata})
            self.task_note.setText(
                "Exported original result and provenance manifest. Local "
                "model/pose dependencies are not bundled."
            )
        except Exception:
            self.task_note.setText("Export failed. Original result was not changed.")

    def open_sample(self):
        p = Path(self.settings.get("demo_png", ""))
        if not p.is_file():
            self.task_note.setText(
                "No pregenerated sample configured. Set demo_png in local setup."
            )
            return
        self.add_record(p, "Pregenerated sample — not current pose", p.parent, None)

    def open_saved(self):
        n, _ = QFileDialog.getOpenFileName(
            self, "Open saved SVG or PNG", "", "Results (*.svg *.png)"
        )
        if n:
            try:
                if Path(n).suffix.lower() == ".svg":
                    validate_svg(n)
                self.add_record(Path(n), "Reopened external result", Path(n).parent, None)
            except Exception:
                self.task_note.setText("Invalid or unsupported result file.")

    def retry_png(self):
        i = self.result_index
        if not 0 <= i < len(self.records):
            return
        r = self.records[i]
        p = Path(r["path"])
        if p.suffix.lower() != ".png":
            self.task_note.setText("Open Original PNG above before retrying conversion.")
            return
        self.trace_file(p, {"input_id": r.get("input_id"), "source_record": r, "api_called": False})

    def recover_request(self, previous=None):
        if self.jobs.busy:
            return
        # Contextual recovery stays attached to the displayed task. The Tools
        # menu also retains workspace-level recovery after an application restart.
        if not isinstance(previous, Path):
            candidates = sorted(
                self.root.glob("generate-*/job.json"), key=lambda p: p.stat().st_mtime
            )
            if not candidates:
                self.task_note.setText("No AI request in this demo workspace.")
                return
            previous = candidates[-1].parent
        state = read(previous / "status.json")
        request_path = state.get("request_directory")
        if not request_path:
            self.task_note.setText(
                "No confirmed result is available. Check the persisted request ledger and provider "
                "console before any new generation. This check sends no POST."
            )
            return
        persisted = read(Path(request_path) / "state.json")
        if persisted["status"] not in (
            "downloaded",
            "generated_download_pending",
            "download_failed",
        ):
            self.task_note.setText(
                "Request outcome is unresolved or rejected. No automatic generation retry. "
                "Check provider status using the saved request identifier when available."
            )
            return
        previous_job = read(previous / "job.json")
        job = new_job(
            self.root,
            "recover",
            {
                **{k: previous_job[k] for k in (
                    "mode", "refinement_context", "display_photo", "parent_records",
                    "parent_result", "original_photo",
                ) if k in previous_job},
                "input_id": previous_job.get("input_id"),
                "source_job": str(previous),
                "request_directory": request_path,
                "recovery": "GET only; no new generation POST",
            },
        )
        self.task_note.setText(
            "Recovering the known image download, then converting locally. No new generation."
        )
        self.jobs.start(job)

    def stop_waiting(self):
        self.jobs.stop_waiting()
        self.want_ai = False
        self.task_note.setText(
            "Stopped local waiting. Background work continues saving its "
            "result. An already submitted server request is not cancelled and "
            "may consume quota."
        )

    def toggle_theme(self):
        self.dark = not self.dark
        self.theme_button.setText("Light background" if self.dark else "Dark background")
        self.show_record(self.result_index)

    def save_mano(self):
        if (
            self.jobs.busy
            or not self.preview_directory
            or not (self.preview_directory / "native-state.json").is_file()
            or self.preview_target != self.target()
        ):
            self.task_note.setText("Update the hand pose before saving an editing session.")
            return
        directory = QFileDialog.getExistingDirectory(self, "Choose session destination")
        if not directory:
            return
        from uuid import uuid4

        target = Path(directory) / ("hand-session-" + uuid4().hex[:8])
        target.mkdir()
        for name in (
            "native-state.json",
            "pose.json",
            "meshes.npz",
            "photo.png",
            "collision.json",
            "status.json",
            "job.json",
            "solver-protocol.json",
        ):
            shutil.copyfile(self.preview_directory / name, target / name)
        write(
            target / "session.json",
            {
                "state_sha256": sha(target / "native-state.json"),
                "mesh_sha256": sha(target / "meshes.npz"),
                "photo_sha256": sha(target / "photo.png"),
                "output_camera": self.camera(),
                "size": self.size.currentData(),
                "publication_ready": False,
            },
        )
        self.task_note.setText("Full editing session saved locally: " + str(target))

    def resume_mano(self):
        if self.jobs.busy or not self.target():
            self.task_note.setText("Import the matching photograph first.")
            return
        file, _ = QFileDialog.getOpenFileName(
            self, "Open saved session", "", "Session (session.json)"
        )
        if not file:
            return
        try:
            from PIL import Image, ImageOps

            folder = Path(file).parent
            record = read(file)
            for name, key in (
                ("native-state.json", "state_sha256"),
                ("meshes.npz", "mesh_sha256"),
                ("photo.png", "photo_sha256"),
            ):
                if sha(folder / name) != record[key]:
                    raise ValueError("Saved session changed")
            with (
                Image.open(self.editor.controller.state.image_path) as a,
                Image.open(folder / "photo.png") as b,
            ):
                if not np.array_equal(
                    np.array(ImageOps.exif_transpose(a).convert("RGB")), np.array(b.convert("RGB"))
                ):
                    raise ValueError("This session belongs to a different photograph")
            state = read(folder / "native-state.json")
            if state.get("rejection_reasons"):
                raise ValueError("Rejected pose cannot be resumed as accepted")
            self.mano_resume = folder
            self.output_camera = record.get("output_camera")
            self.size.setCurrentIndex(max(0, self.size.findData(record.get("size", "2048*2048"))))
            self.update_preview()
        except (OSError, ValueError, KeyError) as exc:
            self.task_note.setText("Could not restore session: " + str(exc))

    def open_mano(self):
        p = Path(self.settings.get("mano_pose", ""))
        if not p.is_file():
            self.task_note.setText(
                "Configure a saved full MANO pose in local setup. No model inference will run."
            )
            return
        try:
            d = np.load(p, allow_pickle=False)
            for key in ("raw_vertices", "faces", "hand_pose", "global_orient", "betas"):
                if key not in d:
                    raise ValueError("Incomplete pose")
            import pyvista as pv
            from pyvistaqt import QtInteractor

            dialog = QDialog(self)
            dialog.setWindowTitle("Saved MANO pose — read-only experimental preview")
            dialog.resize(750, 700)
            layout = QVBoxLayout(dialog)
            label = QLabel(
                "Saved complete MANO pose. Separate from the photo editor.\nNo "
                "arbitrary 21-point edits, contact correction or whole forearm."
            )
            label.setWordWrap(True)
            layout.addWidget(label)
            plot = QtInteractor(dialog)
            layout.addWidget(plot)
            f = d["faces"]
            plot.add_mesh(
                pv.PolyData(d["raw_vertices"], np.column_stack([np.full(len(f), 3), f]).ravel()),
                color="#c5b8a3",
                smooth_shading=True,
            )
            plot.enable_parallel_projection()
            plot.view_xy()
            plot.reset_camera()
            dialog.finished.connect(plot.close)
            dialog.show()
            self.mano_dialog = dialog
        except Exception:
            self.task_note.setText(
                "Saved MANO pose could not be loaded. A complete cached pose is "
                "required; no substitute shown."
            )

    def closeEvent(self, event):
        # Keep owned QProcess alive; no accidental server request termination/retry.
        if self.jobs.busy:
            self.stop_waiting()
            self.hide()
            event.ignore()
            return
        self.hide()
        event.ignore()
