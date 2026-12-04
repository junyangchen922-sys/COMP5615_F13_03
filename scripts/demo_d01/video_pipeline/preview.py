"""Play the exported SVG frames on their original clock; retain every result version."""

import bisect
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
)

from ..common import read, sha
from .config import local_file


class AnimationPreview(QDialog):
    def __init__(self, parent, result, reusable, upgrade):
        super().__init__(parent)
        self.setObjectName("animationQualityPreview")
        self.setWindowTitle("Preview first — keep this version or add AI keys")
        self.resize(640, 760)
        self.result = Path(result)
        manifest = read(self.result / "manifest.json")
        self.records = read(self.result / "frame-checks.json")
        self.times = [r["source_time_s"] for r in self.records]
        self.duration = manifest["duration_s"]
        self.paths = [local_file(self.result, r["svg"]) for r in self.records]
        if any(sha(p) != r["svg_sha256"] for p, r in zip(self.paths, self.records, strict=True)):
            raise ValueError("Exported SVG changed; inspect or export this version again")
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setInterval(8)
        self.timer.timeout.connect(self.tick)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            f"{manifest['settings']['key_count']} AI key images • "
            f"{len(self.records)} video frames • "
            f"{self.duration:.2f}s. Inspect fingers and the turning motion."
        ))
        self.view = QSvgWidget()
        self.view.setMinimumSize(320, 320)
        self.view.setStyleSheet("background: white")
        layout.addWidget(self.view, 1)
        self.position = QLabel()
        layout.addWidget(self.position)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setObjectName("previewFrame")
        self.slider.setRange(0, len(self.records) - 1)
        self.slider.valueChanged.connect(self.show_frame)
        self.slider.sliderPressed.connect(self.pause)
        layout.addWidget(self.slider)
        controls = QHBoxLayout()
        play = QPushButton("Play / replay")
        play.clicked.connect(self.play)
        pause = QPushButton("Pause")
        pause.clicked.connect(self.pause)
        controls.addWidget(play)
        controls.addWidget(pause)
        movie = QPushButton("Open actual MP4")
        movie.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(local_file(self.result, manifest["video"])))
        ))
        controls.addWidget(movie)
        layout.addLayout(controls)
        hint = QLabel(
            "Happy with the animation? Keep this version. If detail is missing, add AI keys. "
            "Extra AI images use additional image-generation allowance; RIFE playback uses none. "
            "Old images and versions remain available."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        for count in (10, 15):
            if count <= manifest["settings"]["key_count"]:
                continue
            ready = min(count, reusable)
            button = QPushButton(
                f"Upgrade to {count} keys — estimate: reuse {ready}, "
                f"new {count - ready} AI images"
            )
            button.setObjectName(f"upgradePreview{count}")
            button.clicked.connect(lambda _, n=count: self.choose_upgrade(n, upgrade))
            layout.addWidget(button)
        keep = QPushButton("Keep this version")
        keep.clicked.connect(self.accept)
        layout.addWidget(keep)
        self.show_frame(0)
        self.play()

    def show_frame(self, index):
        self.view.load(str(self.paths[index]))
        self.position.setText(f"Frame {index + 1}/{len(self.records)} — {self.times[index]:.3f}s")

    def play(self):
        self.slider.setValue(0)
        self.clock.start()
        self.timer.start()

    def pause(self):
        self.timer.stop()

    def tick(self):
        time_s = self.clock.elapsed() / 1000
        index = max(0, bisect.bisect_right(self.times, min(time_s, self.duration)) - 1)
        self.slider.setValue(index)
        if time_s >= self.duration:
            self.pause()

    def choose_upgrade(self, count, callback):
        self.pause()
        callback(count)
        self.accept()

    def done(self, result):
        self.pause()
        super().done(result)
