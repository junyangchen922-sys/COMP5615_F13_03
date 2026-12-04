"""Isolated real-file-dialog regression: a native stack overflow cannot kill pytest."""

import json
import os
import subprocess
import sys
from pathlib import Path


def test_portrait_selection_resize_reselection_and_cancel(tmp_path):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=40,
        env=env,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    result = json.loads((tmp_path / "result.json").read_text())
    assert result == {"selected_images": 2, "cancel_preserved_photo": True, "inference_calls": 0}


def exercise(folder):
    from scripts.demo_d01.common import setup_imports

    setup_imports()
    from types import SimpleNamespace

    from fingerspelling_asset_generator.resources import ApplicationResources
    from fingerspelling_asset_generator.widgets import SkeletonView
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QApplication, QFileDialog, QLineEdit, QWidget

    from scripts.demo_d01.app import DemoWindow

    app = QApplication([])
    images = []
    for name, size in [("portrait 竖幅.png", (1534, 1768)), ("landscape.png", (1600, 700))]:
        path = folder / name
        image = QImage(*size, QImage.Format.Format_RGB32)
        image.fill(QColor("#235a80"))
        assert image.save(str(path))
        images.append(path)
    calls = []
    # Exercise the real photo pane/dialog/layout without loading 3D or ML assets.
    view = SkeletonView(
        interactor=QWidget(),
        renderer_factory=lambda _: SimpleNamespace(show_selection=lambda _: None),
    )
    w = DemoWindow(
        resources=ApplicationResources(folder, folder / "unused", folder / "unused", folder),
        output_root=folder,
        view=view,
        processor=lambda *a, **k: calls.append(a),
    )
    w.setWindowTitle("Photo selection regression — no inference")
    w.resize(1040, 820)
    w.show()
    state = {"phase": "open", "index": 0, "resize": 0, "error": None, "dialog_ticks": 0}
    timer = QTimer()

    def tick():
        try:
            dialogs = [
                d for d in app.topLevelWidgets() if isinstance(d, QFileDialog) and d.isVisible()
            ]
            print(state["phase"], state["index"], len(dialogs), flush=True)
            if state["phase"] == "open":
                state["phase"] = "choose"
                state["dialog_ticks"] = 0
                QTimer.singleShot(0, w.choose_button.click)
            elif state["phase"] == "choose" and dialogs:
                state["dialog_ticks"] += 1
                if state["dialog_ticks"] < 4:
                    return
                if state["index"] == len(images):
                    state["phase"] = "cancelled"
                    dialogs[0].reject()
                else:
                    dialogs[0].findChild(QLineEdit, "fileNameEdit").setText(
                        str(images[state["index"]])
                    )
                    state["phase"] = "selected"
                    dialogs[0].accept()
            elif state["phase"] == "selected" and dialogs:
                # QFileSystemModel loads asynchronously; accept once its folder is ready.
                dialogs[0].accept()
            elif state["phase"] == "selected" and not dialogs:
                assert w.controller.state.image_path == images[state["index"]]
                assert not w.preview.pixmap().isNull()
                assert w.isVisible() and not w.is_processing
                sizes = [(1280, 920), (1040, 820), (1200, 850), (1040, 820)]
                if state["resize"] < len(sizes):
                    w.resize(*sizes[state["resize"]])
                    state["resize"] += 1
                else:
                    w.grab().save(str(folder / f"selected-{state['index']}.png"))
                    state.update(index=state["index"] + 1, resize=0, phase="open")
            elif state["phase"] == "cancelled" and not dialogs:
                assert w.controller.state.image_path == images[-1]
                assert calls == []
                (folder / "result.json").write_text(
                    json.dumps(
                        {
                            "selected_images": len(images),
                            "cancel_preserved_photo": True,
                            "inference_calls": len(calls),
                        }
                    )
                )
                timer.stop()
                w.close()
                app.quit()
        except Exception as exc:
            state["error"] = str(exc)
            timer.stop()
            app.exit(1)

    timer.timeout.connect(tick)
    timer.start(350)
    QTimer.singleShot(25000, lambda: app.exit(2))
    code = app.exec()
    if state["error"]:
        print(state["error"], file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(exercise(Path(sys.argv[1])))
