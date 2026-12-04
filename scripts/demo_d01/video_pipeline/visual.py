"""Visual keyframe gallery and in-app MP4 playback for the video workflow."""

import bisect
import time
from pathlib import Path

import cv2
import numpy as np
from fingerspelling_asset_generator.widgets import ImagePreview
from PySide6.QtCore import QByteArray, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtMultimedia import (
    QAudioOutput,
    QMediaPlayer,
    QVideoFrame,
    QVideoFrameFormat,
    QVideoSink,
)
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..common import read, sha, validate_svg
from ..loading import LoadingView
from .config import load_package, local_file


# These labels describe worker events, never a predicted percentage or ETA.
PHASE_LABELS = {
    "importing": ("Reading source video", "Reading video…"),
    "extracting": ("Extracting source frame", "Source frame…"),
    "selecting": ("Selecting key moments", "Selecting keys…"),
    "skeleton": ("Extracting 3D skeleton", "Skeleton…"),
    "mano": ("Fitting MANO 3D model", "MANO fit…"),
    "validating": ("Checking model geometry", "Model checks…"),
    "model_animation": ("Preparing MANO motion models", "Motion models…"),
    "collision_refining": ("Resolving local collisions", "Collision repair…"),
    "references": ("Rendering MANO reference images", "References…"),
    "ai_preparing": ("Preparing approved AI request", "AI request…"),
    "ai_waiting": ("Waiting for AI response", "AI response…"),
    "vectorizing": ("Tracing AI image to SVG", "Tracing SVG…"),
    "loading_interpolator": ("Loading RIFE interpolation model", "Loading RIFE…"),
    "interpolating": ("Interpolating motion frames", "Interpolating…"),
    "rendering": ("Rendering animation frames", "Rendering…"),
    "svg_animation": ("Composing SVG animation", "SVG animation…"),
    "encoding": ("Encoding MP4 video", "Encoding MP4…"),
    "verifying": ("Validating exported video", "Video checks…"),
}


class VideoPlayer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.result = None
        self.static_selection = False
        self.svg_records = []
        self.svg_times = []
        self.svg_index = None
        self.dark_svg = QPushButton("Dark SVG preview")
        self.dark_svg.setObjectName("darkSvgPreview")
        self.dark_svg.setCheckable(True)
        self.dark_svg.setEnabled(False)
        self.dark_svg.toggled.connect(self.switch_svg)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        self.empty = QLabel("Your generated video will appear here")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.loading = LoadingView()
        self.loading.set_message("Creating video…", "")
        self.video = ImagePreview()
        self.video.clear()
        self.video.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video.setMinimumSize(0, 0)
        self.video.setStyleSheet("background: #172033;")
        self.poster = ImagePreview()
        self.poster.setMinimumSize(0, 0)
        self.poster.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.svg_view = QSvgWidget()
        self.svg_view.setMinimumSize(0, 0)
        self.svg_view.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.svg_view.setStyleSheet("background: #20252b;")
        for widget in (self.empty, self.loading, self.video, self.poster, self.svg_view):
            self.stack.addWidget(widget)
        layout.addWidget(self.stack)
        self.media = QMediaPlayer(self)
        self.media.setObjectName("generatedVideoPlayer")
        self.audio = QAudioOutput(self)
        self.audio.setMuted(True)
        self.media.setAudioOutput(self.audio)
        # Display decoded frames in Widgets: video overlays can be black over VNC/Xvfb.
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self.show_frame)
        self.media.setVideoSink(self.sink)
        row = QHBoxLayout()
        self.play = QPushButton("Play / pause")
        self.play.clicked.connect(self.toggle)
        self.seek = QSlider(Qt.Orientation.Horizontal)
        self.seek.setRange(0, 0)
        self.seek.sliderMoved.connect(self.media.setPosition)
        self.media.durationChanged.connect(lambda value: self.seek.setRange(0, value))
        self.media.positionChanged.connect(self.seek.setValue)
        self.media.positionChanged.connect(self.show_svg_frame)
        self.media.errorOccurred.connect(self.failed)
        self.time = QLabel("0.00s")
        self.media.positionChanged.connect(lambda value: self.time.setText(f"{value / 1000:.2f}s"))
        row.addWidget(self.play)
        row.addWidget(self.seek, 1)
        row.addWidget(self.time)
        layout.addLayout(row)
        self.play.setEnabled(False)

    def show_frame(self, frame):
        if frame.isValid():
            # Our encoder writes YUV420P. Convert on CPU to avoid Qt's GL readback
            # returning a valid-looking black image on CPU-only Linux desktops.
            if frame.pixelFormat() == QVideoFrameFormat.PixelFormat.Format_YUV420P:
                if not frame.map(QVideoFrame.MapMode.ReadOnly):
                    return
                try:
                    width, height = frame.width(), frame.height()
                    planes = []
                    for index in range(3):
                        rows, cols = (height, width) if index == 0 else (height // 2, width // 2)
                        plane = np.ndarray(
                            (rows, frame.bytesPerLine(index)),
                            dtype=np.uint8,
                            buffer=frame.bits(index),
                        )
                        planes.append(plane[:, :cols].ravel())
                    packed = np.concatenate(planes).reshape(height * 3 // 2, width)
                    rgb = cv2.cvtColor(packed, cv2.COLOR_YUV2RGB_I420)
                    image = QImage(
                        rgb.data,
                        width,
                        height,
                        rgb.strides[0],
                        QImage.Format.Format_RGB888,
                    ).copy()
                finally:
                    frame.unmap()
            else:
                image = frame.toImage()
            picture = QPixmap.fromImage(image)
            if not picture.isNull():
                self.video.show_image(picture)

    def switch_svg(self, enabled):
        self.svg_index = None
        if (enabled or self.static_selection) and self.svg_records:
            self.stack.setCurrentWidget(self.svg_view)
            self.show_svg_frame(self.media.position())
        elif self.result:
            self.stack.setCurrentWidget(self.video if self.svg_records else self.poster)

    def show_svg_frame(self, position):
        if not (self.dark_svg.isChecked() or self.static_selection) or not self.svg_records:
            return
        clock = (position + (0.5 if self.static_selection else 0)) / 1000
        index = max(0, bisect.bisect_right(self.svg_times, clock) - 1)
        if index == self.svg_index:
            return
        try:
            record = self.svg_records[index]
            path = local_file(self.result, record["svg"])
            if sha(path) != record["svg_sha256"]:
                raise ValueError("Exported SVG changed")
            text = validate_svg(path)
            # Preview tint only: keep saved SVG, AI images and MP4 unchanged.
            color, background = ("#eef2f5", "#20252b") if self.dark_svg.isChecked() else (
                "#20252b", "#ffffff"
            )
            self.svg_view.load(QByteArray(text.replace("currentColor", color).encode()))
            self.svg_view.setStyleSheet("background:" + background)
            self.stack.setCurrentWidget(self.svg_view)
            self.svg_view.renderer().setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
            self.svg_index = index
        except (OSError, ValueError, KeyError) as exc:
            self.empty.setText("SVG preview unavailable: " + str(exc))
            self.stack.setCurrentWidget(self.empty)
            self.media.pause()

    def toggle(self):
        if self.media.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media.pause()
        else:
            if self.media.position() >= self.media.duration():
                self.media.setPosition(0)
            self.media.play()

    def failed(self, *_):
        self.empty.setText("Video playback unavailable: " + self.media.errorString())
        self.stack.setCurrentWidget(self.empty)
        self.play.setEnabled(False)

    def set_busy(self, busy):
        if busy:
            self.media.pause()
            self.stack.setCurrentWidget(self.loading)
        elif self.stack.currentWidget() is self.loading:
            self.stack.setCurrentWidget(
                (self.svg_view if self.dark_svg.isChecked() else self.video)
                if self.media.source().isLocalFile()
                else (self.poster if self.result else self.empty)
            )
        self.play.setEnabled(
            not busy and not self.static_selection and bool(self.media.source().isLocalFile())
        )
        self.seek.setEnabled(not busy)
        self.dark_svg.setEnabled(not busy and bool(self.svg_records))

    def load_result(self, result):
        self.static_selection = False
        self.result = Path(result)
        data = read(self.result / "manifest.json")
        self.svg_index = None
        self.svg_records = read(self.result / "frame-checks.json") if data["video"] else []
        self.svg_times = [record["source_time_s"] for record in self.svg_records]
        self.dark_svg.setEnabled(bool(self.svg_records))
        if data["video"]:
            self.media.setSource(QUrl.fromLocalFile(str(local_file(self.result, data["video"]))))
            self.switch_svg(self.dark_svg.isChecked())
            self.play.setEnabled(True)
            self.media.play()
        else:
            self.media.stop()
            self.media.setSource(QUrl())
            self.poster.show_image(QPixmap(str(local_file(self.result, data["png"]))))
            self.stack.setCurrentWidget(self.poster)
            self.play.setEnabled(False)

    def clear(self):
        self.static_selection = False
        self.media.stop()
        self.media.setSource(QUrl())
        self.video.show_image(QPixmap())
        self.video.clear()
        self.poster.show_image(QPixmap())
        self.poster.clear()
        self.svg_records = []
        self.svg_times = []
        self.svg_index = None
        self.result = None
        self.dark_svg.setChecked(False)
        self.dark_svg.setEnabled(False)
        self.empty.setText("Your generated video will appear here")
        self.stack.setCurrentWidget(self.empty)
        self.play.setEnabled(False)


class VisualWorkflow(QWidget):
    def __init__(self, dialog):
        super().__init__(dialog)
        self.dialog = dialog
        self.setStyleSheet("""
            QPushButton#generateVideo, QPushButton#continueVideoGeneration { background: #285D8F; color: white; }
            QPushButton#generateVideo:disabled, QPushButton#continueVideoGeneration:disabled { background: #ECEFF1; color: #7A8695; }
            QPushButton#keyTier5:checked, QPushButton#keyTier10:checked,
            QPushButton#keyTier15:checked {
                background: #E8F0F8; color: #1F4C76; border: 2px solid #285D8F;
            }
            QFrame#keyframeCard { background: #F7F9FC; border: 1px solid #DCE3EC;
                border-radius: 8px; }
        """)
        self.package_stamp = None
        self.data = None
        self.gallery_stamp = None
        self.job_clock = self.step_clock = None
        self.clock_job = self.clock_step = None
        layout = QVBoxLayout(self)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel("<h2>Video Asset Generator</h2>"))
        top = QHBoxLayout()
        self.source = QLabel("Choose a video to start")
        top.addWidget(self.source, 1)
        self.output_mode = QPushButton("Dynamic video")
        self.output_mode.setCheckable(True)
        self.output_mode.setChecked(True)
        self.output_mode.clicked.connect(self.switch_mode)
        top.addWidget(self.output_mode)
        self.create = QPushButton("Choose video & generate")
        self.create.setObjectName("generateVideo")
        self.create.clicked.connect(dialog.choose_video)
        top.addWidget(self.create)
        layout.addLayout(top)
        self.continue_button = QPushButton("Continue generation")
        self.continue_button.setObjectName("continueVideoGeneration")
        self.continue_button.setMinimumHeight(44)
        self.continue_button.clicked.connect(dialog.resume_generation)
        layout.addWidget(self.continue_button)
        row = QHBoxLayout()
        row.addWidget(QLabel("AI keyframes"))
        self.tiers = {}
        group = QButtonGroup(self)
        for count in (5, 10, 15):
            button = QPushButton(str(count) + (" · default" if count == 5 else ""))
            button.setCheckable(True)
            button.setObjectName(f"keyTier{count}")
            button.clicked.connect(lambda _, value=count: dialog.request_tier(value))
            group.addButton(button)
            row.addWidget(button)
            self.tiers[count] = button
        row.addStretch()
        self.allowance = QLabel("5 images to start")
        row.addWidget(self.allowance)
        layout.addLayout(row)
        self.gallery = QWidget()
        self.grid = QGridLayout(self.gallery)
        self.grid.setContentsMargins(0, 0, 0, 0)
        scroll = self.gallery_scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.gallery)
        scroll.setMinimumHeight(175)
        scroll.setMaximumHeight(350)
        layout.addWidget(scroll)
        self.status = QLabel("Start with 5 images. Add more detail with 10 or 15.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        preview_heading = QHBoxLayout()
        preview_heading.addWidget(QLabel("<b>Video preview</b>"), 1)
        self.player = VideoPlayer(self)
        self.player.setMinimumHeight(320)
        preview_heading.addWidget(self.player.dark_svg)
        layout.addLayout(preview_heading)
        layout.addWidget(self.player, 1)
        from .static_frames import FramePicker

        self.static_picker = FramePicker(self)
        layout.addWidget(self.static_picker)
        bottom = QHBoxLayout()
        bottom.addWidget(QLabel("Saved versions"))
        bottom.addWidget(dialog.result_history, 1)
        self.svg = QPushButton("Save SVG")
        self.movie = QPushButton("Save MP4")
        self.svg.clicked.connect(lambda: dialog.save_output("svg"))
        self.movie.clicked.connect(lambda: dialog.save_output("video"))
        bottom.addWidget(self.svg)
        bottom.addWidget(self.movie)
        layout.addLayout(bottom)
        self.timer = QTimer(self)
        self.timer.setInterval(350)
        self.timer.timeout.connect(self.sync)
        self.timer.start()
        self.sync()

    def switch_mode(self):
        self.dialog.mode.setCurrentIndex(
            self.dialog.mode.findData("dynamic" if self.output_mode.isChecked() else "static")
        )
        self.sync()

    def sync(self):
        d = self.dialog
        busy = d.jobs.busy
        state = {}
        if d.jobs.directory:
            try:
                state = read(d.jobs.directory / "status.json")
                active = state.get("active_image_directory")
                if busy and active:
                    child = read(local_file(d.jobs.directory, active + "/status.json"))
                    if child.get("phase") in PHASE_LABELS:
                        state["phase"] = child["phase"]
            except (OSError, ValueError):
                pass
        stamp = None
        if d.package:
            try:
                stamp = (str(d.package), (d.package / "manifest.json").stat().st_mtime_ns)
                if stamp != self.package_stamp:
                    self.data = load_package(d.package)
            except (OSError, ValueError, KeyError):
                self.data = None
        else:
            self.data = None
        self.package_stamp = stamp
        keys = self.data["keys"] if self.data else []
        slots = None
        slot_times = []
        if not self.data and d.session:
            try:
                keys = [{**k, "frame": k["source_frame"], "source_time_s": k["time_s"],
                         "preview": str(d.session / k["directory"])}
                        for k in read(d.session / "session.json")["keys"]]
                source = read(d.session / "session.json")
                plan_file = d.session / "motion-suggestions.json"
                if plan_file.is_file():
                    plan = read(plan_file)
                    planned = plan.get("planned_source_frames", [])
                    if (plan.get("source_video_sha256") == source["video"]["sha256"]
                            and plan.get("requested_key_count") == d.target_keys.currentData()
                            and planned):
                        saved = {k["frame"]: k for k in keys}
                        slots = [saved.get(i) for i in planned]
                        slot_times = [source["video"]["frame_times"][i] for i in planned]
            except (OSError, ValueError, KeyError, IndexError):
                pass
        slots = slots if slots is not None else keys
        ready = sum(bool(k.get("ai")) for k in keys)
        dynamic = d.mode.currentData() == "dynamic"
        target = max(len(keys), d.target_keys.currentData()) if dynamic else 1
        if d.session:
            target = min(target, d.session_frames)
        self.output_mode.setChecked(dynamic)
        self.output_mode.setText("Dynamic video" if dynamic else "Static image")
        self.output_mode.setEnabled(not busy and d.session is None)
        self.create.setEnabled(not busy)
        self.create.setText("Replace video…" if d.session or d.package else "Choose video & generate")
        self.continue_button.setVisible(bool(d.session or d.package))
        self.continue_button.setEnabled(not busy)
        if busy:
            self.continue_button.setText("Processing — see current stage below")
        elif not self.data or len(keys) < target:
            missing_models = max(0, target - len(keys))
            self.continue_button.setText(
                f"Continue: generate {missing_models} remaining 3D models (0 AI calls now)"
                if missing_models else "Continue: prepare AI reference images (0 AI calls now)"
            )
        elif ready < target:
            self.continue_button.setText(
                f"Generate {target - ready} AI illustrations (PNG) — confirm usage…"
            )
        else:
            self.continue_button.setText(
                "Preview saved video (0 AI calls)" if d.result else
                "Create SVG animation and MP4 (0 AI calls)"
            )
        if d.session:
            try:
                self.source.setText(Path(read(d.session / "session.json")["video"]["path"]).name)
            except (OSError, KeyError, ValueError):
                pass
        elif d.package:
            self.source.setText("Saved video package · " + d.package.name)
        for count, button in self.tiers.items():
            button.setChecked(count == d.target_keys.currentData())
            button.setEnabled(dynamic and not busy and bool(d.session or d.package))
        self.allowance.setText(f"3D models: {len(keys)}/{target} · AI illustrations: {ready}/{target}")
        phase = state.get("phase", "")
        title, short_title = PHASE_LABELS.get(phase, ("Preparing local task", "Preparing…"))
        frame = state.get("frame")
        source_time = state.get("source_time_s")
        if isinstance(frame, dict):
            source_time = frame.get("time_s", source_time)
        active_index = None
        if source_time is not None:
            active_index = next((i for i in range(max(len(slots), len(slot_times)))
                                 if abs((slot_times[i] if i < len(slot_times) else
                                         slots[i]["source_time_s"]) - source_time) < 1e-6), None)
        elif self.data and state.get("key_number"):
            active_index = state["key_number"] - 1
        step = (phase, state.get("key_number"), frame if isinstance(frame, int) else source_time)
        ai_active = phase in ("ai_preparing", "ai_waiting", "vectorizing")
        detail = ""
        if busy:
            now = time.monotonic()
            if self.clock_job != d.jobs.directory or self.job_clock is None:
                self.clock_job, self.job_clock = d.jobs.directory, now
                self.clock_step = None
            if self.clock_step != step:
                self.clock_step, self.step_clock = step, now
            parts = []
            if state.get("key_number"):
                parts.append(f"Key {state['key_number']} / {state.get('target_keys', target)}")
            if isinstance(frame, int) and state.get("total"):
                parts.append(f"Frame {frame} / {state['total']}")
            if source_time is not None:
                parts.append(f"Source {source_time:.3f}s")
            parts.append(f"Elapsed {int(now - self.job_clock)}s · stage {int(now - self.step_clock)}s")
            if phase == "ai_waiting":
                parts.append("Submitting / awaiting response or image download; no automatic retry")
            elif phase != "ai_preparing":
                parts.append("Local processing · no new AI call")
            detail = " · ".join(parts)
        stopped = (not busy and state.get("status") in (
            "review_required", "failed", "failed_to_start", "interrupted_unknown", "batch_stopped"
        ) and bool(state.get("message")) and state["message"] in d.note.text())
        blocked = stopped and state.get("status") == "review_required"
        error = d.generation_error_message if not busy else ""
        self.status.setText(error or (title + " — " + detail if busy else
                            ("Stopped — " if stopped else "") + d.note.text()))
        self.status.setStyleSheet(
            "background:#fde8e8; color:#9b1c1c; padding:12px; font-weight:bold; border:2px solid #d44;"
            if error else ("background:#fff3d8; color:#7a4600; padding:8px; font-weight:bold;"
                           if stopped else "")
        )
        self.player.loading.set_message(title, detail)
        self.player.set_busy(busy)
        if not busy and not self.player.result:
            self.player.empty.setText(
                "Saved model available in Video input / 3D models. No AI request sent."
                if blocked else ("Stopped: " + d.note.text() if stopped else "Your generated video will appear here")
            )
        for spinner in self.gallery.findChildren(LoadingView):
            spinner.set_message(short_title, f"Elapsed {int(time.monotonic() - self.job_clock)}s"
                                if busy else "")
        self.static_picker.sync(busy)
        self.svg.setEnabled(not busy and d.result is not None)
        self.movie.setEnabled(not busy and d.result is not None)
        self.movie.setText("Save MP4" if dynamic else "Save JPEG")
        stamp = (self.package_stamp, target, busy, step, ready, blocked,
                 active_index, tuple(k.get("directory") if k else None for k in slots))
        if stamp == self.gallery_stamp:
            return
        self.gallery_stamp = stamp
        while self.grid.count():
            self.grid.takeAt(0).widget().deleteLater()
        for index in range(target):
            card = QFrame()
            card.setObjectName("keyframeCard")
            card.setFrameShape(QFrame.Shape.StyledPanel)
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            column = QVBoxLayout(card)
            column.setContentsMargins(6, 6, 6, 6)
            key = slots[index] if index < len(slots) else None
            if key and key.get("ai"):
                column.addWidget(QLabel("AI PNG ready"))
                picture = QToolButton()
                picture.setObjectName(f"editKey{key['frame']}")
                picture.setText("View / edit 3D")
                picture.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
                picture.setIcon(QIcon(QPixmap(str(local_file(d.package, key["ai"])))))
                picture.setIconSize(QSize(160, 120))
                picture.setEnabled(not busy)
                picture.clicked.connect(lambda _, frame=key["frame"]: d.edit_key(frame))
            elif key and not (busy and ai_active and index == active_index):
                column.addWidget(QLabel("3D ready · AI PNG not generated"))
                picture = QPushButton("View Skeleton / MANO")
                picture.setObjectName(f"editKey{key['frame']}")
                picture.setEnabled(not busy)
                if key.get("preview"):
                    source = {"path": str(d.session / f"frame-{key['frame']:06d}.png"),
                              "sha256": key["sha256"], "source_frame": key["frame"],
                              "time_s": key["source_time_s"]}
                    picture.clicked.connect(
                        lambda _, path=key["preview"], frame=source: d.show_generated_model(path, frame)
                    )
                else:
                    picture.clicked.connect(lambda _, frame=key["frame"]: d.edit_key(frame))
                picture.setMinimumHeight(140)
            elif busy and index == active_index:
                if key:
                    column.addWidget(QLabel("3D ready · generating AI PNG"))
                picture = LoadingView()
                picture.setObjectName("keyframeSpinner")
                picture.setProperty("keyIndex", index)
                picture.set_message(short_title, "See current stage below")
                picture.setMinimumHeight(140)
            else:
                picture = QLabel("Queued" if busy else "Not generated")
                picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
                picture.setMinimumHeight(140)
            column.addWidget(picture)
            caption_time = slot_times[index] if index < len(slot_times) else (
                key["source_time_s"] if key else None
            )
            caption = (f"{index + 1} · {caption_time:.2f}s" if caption_time is not None
                       else str(index + 1))
            if key and d.package:
                from .key_revisions import revisions

                if revisions(d.root, d.package, key["frame"]):
                    caption += " · model revision saved"
            column.addWidget(QLabel(caption))
            self.grid.addWidget(card, index // 5, index % 5)
