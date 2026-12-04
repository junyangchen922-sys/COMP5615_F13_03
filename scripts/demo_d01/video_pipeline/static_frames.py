"""Select an exported SVG frame locally; retain independent static result versions."""

import time
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from fingerspelling_asset_generator.widgets import ImagePreview
from PIL import Image
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from ..common import fingerprint, read, sha, svg_raster, validate_svg, write
from .config import local_file


class FrameStore:
    def __init__(self, root):
        self.root = Path(root)

    def load(self, folder):
        folder = Path(folder)
        data = read(folder / "selection.json")
        if data.get("schema") != "video-static-frame/1":
            raise ValueError("Unsupported static frame selection")
        for name in ("static.svg", "static.png", "static.jpeg"):
            if sha(folder / name) != data["files"][name]:
                raise ValueError("Saved static frame changed: " + name)
        validate_svg(folder / "static.svg")
        return data

    def history(self):
        valid = []
        for path in self.root.glob("frame-*/selection.json"):
            try:
                valid.append((self.load(path.parent)["created_at_ns"], path.parent))
            except (OSError, ValueError, KeyError):
                continue
        return [p for _, p in sorted(valid)]

    def active(self):
        if not (self.root / "active.json").is_file():
            return None
        name = read(self.root / "active.json")["selection"]
        if name is None:
            return None
        if not isinstance(name, str) or Path(name).name != name or not name.startswith("frame-"):
            raise ValueError("Invalid saved frame selection")
        folder = self.root / name
        self.load(folder)
        return folder

    def activate(self, folder):
        if folder is not None:
            folder = Path(folder)
            if folder.parent.resolve() != self.root.resolve():
                raise ValueError("Static frame belongs to another library")
            self.load(folder)
        write(self.root / "active.json", {"selection": folder.name if folder else None})

    def pair(self, folder):
        folder = Path(folder)
        data = self.load(folder)
        return {"svg": folder / "static.svg", "png": folder / "static.png",
                "jpeg": folder / "static.jpeg", "video_frame_source": data["source"]}

    def select(self, result, index, package=None):
        result = Path(result)
        manifest = read(result / "manifest.json")
        if (manifest.get("schema") != "ai-svg-keyframe-result/1"
                or manifest.get("status") != "complete" or not manifest.get("video")):
            raise ValueError("Generate a complete animation before selecting a static frame")
        records = read(result / "frame-checks.json")
        if type(index) is not int or not 0 <= index < len(records):
            raise ValueError("Choose a valid video frame")
        record = records[index]
        vector = local_file(result, record["svg"])
        if sha(vector) != record["svg_sha256"]:
            raise ValueError("Exported SVG changed; selection was not replaced")
        validate_svg(vector)
        size = manifest["settings"]["size"]
        if type(size) is not int or not 128 <= size <= 2048:
            raise ValueError("Invalid static frame canvas size")
        identity = fingerprint({"result": str(result.resolve()),
                                "manifest": sha(result / "manifest.json"), "frame": record,
                                "raster_background": "transparent-v1"})
        for folder in self.history():
            if self.load(folder)["identity"] == identity:
                self.activate(folder)
                return folder
        model_frame = None
        if (package and record.get("key") is not None
                and record.get("key_source_time_s") == record["source_time_s"]):
            keys = read(Path(package) / "manifest.json")["keys"]
            model_frame = keys[record["key"]]["frame"]
        self.root.mkdir(parents=True, exist_ok=True)
        folder = self.root / ("frame-" + uuid4().hex)
        with TemporaryDirectory(prefix=".pending-", dir=self.root) as temp:
            pending = Path(temp)
            (pending / "static.svg").write_bytes(vector.read_bytes())
            image = svg_raster(vector, (size, size))
            image.save(pending / "static.png", "PNG")
            background = Image.new("RGBA", image.size, "white")
            background.alpha_composite(image)
            background.convert("RGB").save(pending / "static.jpeg", "JPEG", quality=95)
            write(pending / "selection.json", {
                "schema": "video-static-frame/1", "identity": identity,
                "created_at_ns": time.time_ns(), "ai_requests": 0, "publication_ready": False,
                "result": str(result.resolve()), "package": str(package) if package else None,
                "model_frame": model_frame,
                "source": {"result_name": result.name,
                           "result_manifest_sha256": sha(result / "manifest.json"),
                           "key_count": manifest["settings"]["key_count"], "frame": index,
                           "source_time_s": record["source_time_s"], "method": record["method"],
                           "svg_sha256": record["svg_sha256"]},
                "files": {name: sha(pending / name)
                          for name in ("static.svg", "static.png", "static.jpeg")},
            })
            pending.rename(folder)
        self.activate(folder)
        return folder


def selection_label(data):
    source = data["source"]
    return (f"{source['key_count']} keys · {source['source_time_s']:.3f}s · "
            f"version {source['result_manifest_sha256'][:8]}")


class StaticFramePanel(QWidget):
    def __init__(self, workspace):
        super().__init__()
        self.workspace = workspace
        self.folder = None
        self.models = self.model_info = None
        layout = QVBoxLayout(self)
        self.title = QLabel()
        layout.addWidget(self.title)
        self.formats = QWidget()
        row = QHBoxLayout(self.formats)
        row.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.formats)
        self.dark = QPushButton("Dark background")
        self.dark.setCheckable(True)
        self.dark.toggled.connect(self.show_svg)
        row.addWidget(self.dark)
        for label, callback in (("SVG", self.show_svg), ("PNG", self.show_png)):
            button = QPushButton(label)
            button.clicked.connect(callback)
            row.addWidget(button)
        self.stack = QStackedWidget()
        self.svg = QSvgWidget()
        self.svg.setMinimumSize(0, 0)
        self.png = ImagePreview()
        self.png.setMinimumSize(0, 0)
        self.stack.addWidget(self.svg)
        self.stack.addWidget(self.png)
        self.model_error = QLabel()
        self.model_error.setWordWrap(True)
        self.model_error.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stack.addWidget(self.model_error)
        layout.addWidget(self.stack, 1)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.preview_models = QPushButton("Preview skeleton / MANO")
        self.preview_models.setObjectName("previewStaticFrameModels")
        self.preview_models.clicked.connect(lambda: workspace.static_tabs.setCurrentIndex(0))
        row.addWidget(self.preview_models)
        self.edit_model = QPushButton("Edit source key skeleton / MANO")
        self.edit_model.clicked.connect(workspace.edit_static_frame_model)
        row.addWidget(self.edit_model)
        for kind in ("svg", "png", "jpeg"):
            button = QPushButton("Save " + kind.upper())
            button.setObjectName("saveVideoStatic" + kind.upper())
            button.clicked.connect(lambda _, kind=kind: workspace.save_static(kind))
            row.addWidget(button)
        self.hide()

    def load(self, folder):
        data = self.workspace.frame_store.load(folder)
        self.folder = Path(folder)
        self.title.setText("Static asset from video · " + selection_label(data))
        from .static_models import load_model_preview

        self.model_info = None
        try:
            self.model_info = load_model_preview(data)
            detail = ("Original key" if self.model_info["kind"] == "original" else
                      "Interpolated frame · read-only")
            self.note.setText(
                detail + ". "
                + ("Saved source model; edit requires complete parameters. "
                   if self.model_info["kind"] == "original" else
                   "3D estimates are not re-detected or refitted. ")
                + "SVG / PNG / JPEG retained; 0 AI requests."
            )
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            self.model_error.setText("3D preview unavailable: " + str(exc))
            self.note.setText(self.model_error.text() + "; static exports remain available. 0 AI.")
        self.edit_model.setEnabled(bool(self.model_info and self.model_info["can_edit"]))
        self.preview_models.setEnabled(self.model_info is not None)
        self.show_svg()

    def show_models(self):
        self.note.hide()
        self.formats.hide()
        self.preview_models.hide()
        if self.model_info:
            from .static_models import StaticModelPreview

            try:
                if self.models is None:
                    self.models = StaticModelPreview(self)
                    self.stack.addWidget(self.models)
                self.models.load(self.model_info)
                self.stack.setCurrentWidget(self.models)
                return
            except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
                self.model_error.setText("3D preview unavailable: " + str(exc))
        self.edit_model.setEnabled(False)
        self.stack.setCurrentWidget(self.model_error)

    def close_models(self):
        if self.models:
            self.models.close_renderers()
            self.models = None

    def show_svg(self, *_):
        self.note.show()
        self.formats.show()
        self.preview_models.show()
        if self.folder is None:
            return
        text = validate_svg(self.folder / "static.svg")
        color, background = ("#eef2f5", "#20252b") if self.dark.isChecked() else (
            "#20252b", "#ffffff"
        )
        self.svg.load(QByteArray(text.replace("currentColor", color).encode()))
        self.svg.renderer().setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
        self.svg.setStyleSheet("background:" + background)
        self.dark.setText("Light background" if self.dark.isChecked() else "Dark background")
        self.stack.setCurrentWidget(self.svg)

    def show_png(self):
        self.note.show()
        self.formats.show()
        self.preview_models.show()
        if self.folder:
            self.png.show_image(QPixmap(str(self.folder / "static.png")))
            self.stack.setCurrentWidget(self.png)


class FramePicker(QWidget):
    def __init__(self, visual):
        super().__init__(visual)
        self.visual, self.player = visual, visual.player
        self.workspace = getattr(visual.dialog.editor, "panel_workspace", None)
        self.index = 0
        self.result = None
        self.package = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.begin = QPushButton("Choose a frame as static asset")
        self.begin.setObjectName("chooseStaticFrame")
        self.begin.clicked.connect(self.start)
        row.addWidget(self.begin)
        self.view_static = QPushButton("View static asset")
        self.view_static.clicked.connect(self.open_static)
        row.addWidget(self.view_static)
        self.summary = QLabel(
            "Static export defaults to the animation's last frame until you select one."
        )
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.controls = QWidget()
        controls = QHBoxLayout(self.controls)
        controls.setContentsMargins(0, 0, 0, 0)
        self.position = QLabel()
        controls.addWidget(self.position, 1)
        self.previous, self.next = QPushButton("Previous frame"), QPushButton("Next frame")
        self.previous.clicked.connect(lambda: self.choose(self.index - 1))
        self.next.clicked.connect(lambda: self.choose(self.index + 1))
        controls.addWidget(self.previous)
        controls.addWidget(self.next)
        self.use, self.cancel = QPushButton("Use this frame and view static"), QPushButton("Cancel")
        self.use.setObjectName("useStaticFrame")
        self.use.clicked.connect(self.confirm)
        self.cancel.clicked.connect(self.finish)
        controls.addWidget(self.use)
        controls.addWidget(self.cancel)
        layout.addWidget(self.controls)
        self.controls.hide()
        self.player.media.positionChanged.connect(self.position_changed)
        self.player.seek.sliderPressed.connect(self.player.media.pause)
        self.setVisible(self.workspace is not None)
        self.sync(False)

    def start(self):
        self.result = self.player.result
        self.package = self.visual.dialog.result_packages.get(
            str(self.result), self.visual.dialog.package
        )
        position = self.player.media.position()
        ended = self.player.media.mediaStatus() == self.player.media.MediaStatus.EndOfMedia
        self.player.media.pause()
        self.player.play.setEnabled(False)
        self.player.static_selection = True
        self.player.svg_index = None
        self.visual.gallery_scroll.hide()
        self.view_static.hide()
        self.controls.show()
        self.begin.hide()
        self.position_changed(position)
        self.choose(len(self.player.svg_records) - 1 if ended else self.index)

    def position_changed(self, value):
        if not self.player.static_selection or not self.player.svg_records:
            return
        import bisect

        self.index = max(0, bisect.bisect_right(self.player.svg_times, (value + 0.5) / 1000) - 1)
        self.player.show_svg_frame(value)
        self.position.setText(
            f"Frame {self.index + 1} / {len(self.player.svg_records)} · "
            f"{self.player.svg_times[self.index]:.3f}s · 0 AI requests"
        )
        self.previous.setEnabled(self.index > 0)
        self.next.setEnabled(self.index < len(self.player.svg_records) - 1)
        self.workspace.update_pending_static()

    def choose(self, index):
        index = min(max(index, 0), len(self.player.svg_records) - 1)
        position = round(self.player.svg_times[index] * 1000)
        self.player.media.setPosition(position)
        self.position_changed(position)

    def confirm(self):
        if self.result != self.visual.dialog.result or self.visual.dialog.jobs.busy:
            self.summary.setText(
                "Animation changed; select a frame again. Old static asset retained."
            )
            self.finish()
            return
        if not self.workspace.can_use_video_static():
            return
        try:
            folder = self.workspace.frame_store.select(self.result, self.index, self.package)
            self.workspace.clear_static_photo()
            self.workspace.refresh_static_sources(folder)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.summary.setText("Frame not selected: " + str(exc))
            return
        self.finish()
        self.sync(False)
        self.workspace.open_video_static()

    def finish(self):
        self.player.static_selection = False
        self.controls.hide()
        self.begin.show()
        self.view_static.show()
        self.visual.gallery_scroll.show()
        self.workspace.update_pending_static()
        if not self.visual.dialog.jobs.busy:
            self.player.switch_svg(self.player.dark_svg.isChecked())
            self.player.set_busy(False)

    def open_static(self):
        if self.workspace:
            self.workspace.open_video_static()

    def sync(self, busy):
        if not self.workspace:
            return
        if self.controls.isVisible() and (busy or self.result != self.visual.dialog.result):
            self.finish()
        self.begin.setEnabled(
            not busy and self.player.result == self.visual.dialog.result
            and bool(self.player.svg_records)
        )
        try:
            folder = self.workspace.frame_store.active()
            self.view_static.setEnabled(folder is not None)
            self.begin.setText("Choose another static frame" if folder
                               else "Choose a frame as static asset")
            if self.player.static_selection:
                self.summary.setText(
                    "Preview only — click Use this frame and view static to apply. 0 AI."
                )
            elif folder:
                data = self.workspace.frame_store.load(folder)
                different = Path(data["result"]) != self.visual.dialog.result
                self.summary.setText(
                    "Selected static: " + selection_label(data)
                    + (" · different animation version; kept unchanged." if different else "")
                )
            else:
                self.summary.setText(
                    "Static export defaults to the animation's last frame until you select one."
                )
        except (OSError, ValueError, KeyError) as exc:
            self.view_static.setEnabled(False)
            self.summary.setText("Saved static selection unavailable: " + str(exc))
