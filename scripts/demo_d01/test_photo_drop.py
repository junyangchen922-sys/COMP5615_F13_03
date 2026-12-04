"""Real Qt drag/drop dispatch; no detection or remote upload is performed."""

import os
import subprocess
import sys
from pathlib import Path


def test_photo_drop_selection_and_preservation(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), str(tmp_path)],
        capture_output=True, text=True, timeout=30,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def exercise(folder):
    from types import SimpleNamespace

    from scripts.demo_d01.common import setup_imports, sha, write

    setup_imports()
    from fingerspelling_asset_generator.main_window import UnsavedChoice
    from fingerspelling_asset_generator.resources import ApplicationResources
    from fingerspelling_asset_generator.widgets import SkeletonView
    from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
    from PySide6.QtGui import QColor, QDragEnterEvent, QDragLeaveEvent, QDropEvent, QImage
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget

    from scripts.demo_d01.app import DemoWindow

    app = QApplication([])
    calls = []
    view = SkeletonView(
        interactor=QWidget(),
        renderer_factory=lambda _: SimpleNamespace(show_selection=lambda _: None),
    )
    w = DemoWindow(
        resources=ApplicationResources(folder, folder / "unused", folder / "unused", folder),
        output_root=folder, view=view,
        processor=lambda *a, **k: calls.append("inference"),
    )
    w.import_timer.stop()
    w.show()
    QTest.qWait(100)
    assert w.preview.acceptDrops() and "Drag an image" in w.preview.text()
    assert w.preview.toolTip() == ""
    paths = []
    for name, size in [("landscape \u56fe\u7247.JPG", (1200, 600)), ("portrait.png", (600, 1200))]:
        path = folder / name
        image = QImage(*size, QImage.Format.Format_RGB32)
        image.fill(QColor("#256488"))
        assert image.save(str(path))
        paths.append(path)
    hashes = [sha(p) for p in paths]
    actions = Qt.DropAction.CopyAction | Qt.DropAction.MoveAction

    def drag(urls, *, complete=True, allowed=True):
        mime = QMimeData()
        mime.setUrls(urls)
        event = QDragEnterEvent(
            QPoint(15, 15), actions, mime,
            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
        )
        QApplication.sendEvent(w.preview, event)
        assert event.isAccepted() == allowed
        if allowed:
            assert event.dropAction() == Qt.DropAction.CopyAction
            assert "dashed" in w.preview.styleSheet()
        if complete:
            drop = QDropEvent(
                QPointF(15, 15), actions, mime,
                Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
            )
            QApplication.sendEvent(w.preview, drop)
            if allowed:
                assert drop.isAccepted() and drop.dropAction() == Qt.DropAction.CopyAction
        else:
            QApplication.sendEvent(w.preview, QDragLeaveEvent())
        assert w.preview.styleSheet() == w.photo_drop.idle_style

    drag([QUrl.fromLocalFile(str(paths[0]))], complete=False)
    assert w.controller.state.image_path is None
    drag([QUrl.fromLocalFile(str(paths[0]))])
    assert w.controller.state.image_path == paths[0]
    assert not w.preview.pixmap().isNull() and w.image_path_label.text() == paths[0].name
    w.resize(1040, 820)
    drag([QUrl.fromLocalFile(str(paths[1]))])
    QTest.qWait(100)
    assert w.controller.state.image_path == paths[1]
    pixmap = w.preview.pixmap()
    assert abs(pixmap.width() / pixmap.height() - 0.5) < 0.01

    bad = folder / "not-an-image.txt"
    bad.write_text("not an image")
    for urls in (
        [QUrl.fromLocalFile(str(bad))],
        [QUrl.fromLocalFile(str(folder))],
        [QUrl.fromLocalFile(str(folder / "missing.png"))],
        [QUrl.fromLocalFile(str(p)) for p in paths],
        [QUrl("https://example.invalid/image.png")],
    ):
        drag(urls, allowed=False)
        assert w.controller.state.image_path == paths[1]

    broken = folder / "broken.jpg"
    broken.write_bytes(b"not image data")
    drag([QUrl.fromLocalFile(str(broken))])
    assert w.controller.state.image_path == paths[1]
    assert "could not be opened" in w.error_label.text()

    prompts = []
    w.editor_session = SimpleNamespace(is_dirty=True)
    w._unsaved_prompt = lambda: (prompts.append("asked"), UnsavedChoice.CANCEL)[1]
    drag([QUrl.fromLocalFile(str(paths[0]))])
    assert prompts == ["asked"]
    assert w.controller.state.image_path == paths[1]
    assert w.editor_session.is_dirty
    w.editor_session = None

    w._thread = object()  # Busy flag only, no worker.
    drag([QUrl.fromLocalFile(str(paths[0]))], allowed=False)
    assert w.controller.state.image_path == paths[1]
    w._thread = None
    # Existing chooser still invokes the exact same import path.
    w._file_chooser = lambda: paths[0]
    w.choose_button.click()
    assert w.controller.state.image_path == paths[0]
    assert [sha(p) for p in paths] == hashes
    assert calls == [] and w.studio is None
    w.grab().save(str(folder / "photo-drop-loaded.png"))
    write(folder / "checks.json", {
        "actual_qt_drop_events": True, "local_unicode_paths": True,
        "invalid_inputs_preserve_photo": True, "unsaved_cancel_preserves_edits": True,
        "busy_drop_blocked": True, "chooser_preserved": True, "source_files_unchanged": True,
        "inference_calls": 0, "api_calls": 0,
    })
    w.close()
    app.processEvents()


if __name__ == "__main__":
    exercise(Path(sys.argv[1]))
