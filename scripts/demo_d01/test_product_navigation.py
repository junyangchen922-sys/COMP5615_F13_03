"""Real Qt product-navigation regression. Job execution is simulated; no AI calls."""
import os
import subprocess
import sys
from pathlib import Path


def test_navigation_and_contextual_actions(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), str(tmp_path)],
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        capture_output=True, text=True, timeout=45,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert (tmp_path / "checks.json").is_file()


def exercise(folder):
    from types import SimpleNamespace

    from scripts.demo_d01.common import setup_imports, sha, write
    setup_imports()
    from fingerspelling_asset_generator.resources import ApplicationResources
    from fingerspelling_asset_generator.widgets import SkeletonView
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QFileDialog, QWidget

    from scripts.demo_d01.app import DemoWindow
    from scripts.demo_d01.studio import Studio

    app = QApplication([])
    view = SkeletonView(
        interactor=QWidget(),
        renderer_factory=lambda _: SimpleNamespace(show_selection=lambda _: None),
    )
    w = DemoWindow(
        resources=ApplicationResources(folder, folder / "unused", folder / "unused", folder),
        output_root=folder, view=view,
    )
    w.import_timer.stop()
    w.show()
    w._refresh_confirmation()
    assert not w.confirm_preview_button.isEnabled()
    assert w.generate_button.text() == "Detect 3D Skeleton"
    assert w.final_action_panel.isAncestorOf(w.confirm_preview_button)
    assert w.output_button.isHidden() and w.editor_panel.save_button.isHidden()
    assert w.preview_svg_button.isHidden() and w.export_svg_button.isHidden()
    assert [a.text() for a in w.menuBar().actions()] == ["File", "Tools", "Advanced"]

    # Simulate completed detection; exercise the real navigation and live Qt controls.
    target = ["original-target"]
    Studio.target = lambda self: target[0]
    photo = folder / "input.png"
    image = QImage(256, 256, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    assert image.save(str(photo))
    w.controller.select_image(photo)
    w.controller.set_sign_language("ASL")
    w.controller.set_symbol("A")
    run_id = w.controller.start()
    w.controller.succeed(run_id, SimpleNamespace(
        output_dir=folder, completed_with_fallback=False,
    ))
    w.editor_session = object()
    w._validation_error = None
    w.open_studio()
    s = w.studio
    s.timer.stop()
    s.root = folder
    s.settings.pop("demo_png", None)
    calls = []
    s.update_preview = lambda: calls.append(target[0])
    s.current_id = lambda: "settings"
    w._refresh_confirmation()
    assert w.confirm_preview_button.text() == "Generate 3D Preview"
    w.confirm_preview_button.click()
    assert calls == ["original-target"]
    s.preview_directory = folder
    s.preview_target = target[0]
    s.output_camera = s.camera()
    s.hide()
    w._refresh_confirmation()
    assert w.confirm_preview_button.text() == "View 3D Preview"
    w.confirm_preview_button.click()
    assert s.isVisible() and len(calls) == 1
    target[0] = "edited-target"
    w._refresh_confirmation()
    assert w.confirm_preview_button.text() == "Update 3D Preview"
    w.confirm_preview_button.click()
    assert calls == ["original-target", "edited-target"]
    s.preview_target = target[0]
    s.refresh()
    assert s.width() == min(1440, max(300, s.screen().availableGeometry().width() - 48))
    assert s.minimumWidth() == min(1120, s.width())
    assert_svg_resize(s, folder)
    s.records.clear()
    s.result_index = -1
    s.stack.setCurrentWidget(s.empty_result)
    s.refresh()
    assert s.update_button.isHidden() and s.use_view.isHidden()
    assert s.trace_button.isHidden() and s.stop_button.isHidden()
    assert s.retry_button.isHidden() and s.recovery_button.isHidden()
    assert s.trace_action.isEnabled()
    # Menu conversion preserves the local-only path.
    selected = []
    s.trace_file = lambda path, *args: selected.append(Path(path))
    QFileDialog.getOpenFileName = lambda *a, **k: (str(photo), "")
    s.trace_action.trigger()
    assert selected == [photo]

    s.add_record(photo, "External PNG", folder, None)
    s.refresh()
    assert s.retry_button.isVisible()
    s.retry_button.click()
    assert selected == [photo, photo]
    svg = folder / "final.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">'
        '<metadata>{"publication_ready":false}</metadata>'
        '<path fill="currentColor" fill-rule="evenodd" '
        'd="M20 20H230V230H20Z M60 60V190H190V60Z"/></svg>',
        encoding="utf-8",
    )
    original_sha = sha(svg)
    s.add_record(svg, "SVG", folder, None)
    s.refresh()
    assert s.retry_button.isHidden() and s.theme_button.isEnabled()
    bg = s.plot.background_color
    style = s.styleSheet()
    s.theme_button.click()
    assert s.dark and s.theme_button.text() == "Light background"
    assert s.plot.background_color == bg and s.styleSheet() == style
    assert sha(svg) == original_sha
    QTest.qWait(150)
    s.grab().save(str(folder / "studio-dark-svg.png"))
    s.theme_button.click()
    # Actual export action, not a reimplementation of copying.
    exported = folder / "exported.svg"
    QFileDialog.getSaveFileName = lambda *a, **k: (str(exported), "")
    s.export_button.click()
    assert sha(exported) == original_sha
    s.open_result_action.trigger()  # Reopens the PNG through the actual handler.
    assert s.records[-1]["path"] == str(photo)
    assert s.stack.currentWidget() is s.png

    write(folder / "job.json", {"kind": "generate", "input_id": "settings"})
    write(folder / "status.json", {"status": "running"})
    s.jobs.directory = folder
    s.jobs.process = object()  # No QProcess, inference, or HTTP.
    s.refresh()
    w._refresh_confirmation()
    assert not w.confirm_preview_button.isEnabled()
    assert s.stop_button.isVisible() and not s.trace_action.isEnabled()
    assert not s.open_result_action.isEnabled()
    angle = s.result_loading.angle
    QTest.qWait(180)
    assert s.result_loading.angle != angle
    s.stop_button.click()
    s.refresh()
    assert s.stop_button.isHidden() and s.jobs.detached
    assert "not cancelled" in s.task_note.text()
    s.jobs.process = None
    s.jobs.detached = False
    write(folder / "status.json", {"status": "download_failed"})
    s.refresh()
    assert s.recovery_button.isVisible()
    recovered = []
    s.recover_request = lambda previous: recovered.append(previous)
    s.recovery_button.click()
    assert recovered == [folder]
    s.current_id = lambda: "other-photo-or-view"
    s.refresh()
    assert s.recovery_button.isHidden()
    assert s.recovery_action.isEnabled()  # Restart/history recovery remains accessible.
    s.grab().save(str(folder / "studio-clean.png"))
    w.grab().save(str(folder / "editor-clean.png"))
    write(folder / "checks.json", {
        "actual_qt": True, "simulated_backend": True, "api_requests": 0,
        "navigation_no_repeat_fit": True, "local_conversion_dispatch": True,
        "export_hash_match": True, "svg_theme_isolated": True,
        "contextual_recovery": True, "busy_controls_and_spinner": True,
    })
    w.editor_session = None
    w.close()
    app.processEvents()


def assert_svg_resize(studio, folder):
    """Measure actual Qt pixels: a circle must stay circular after layout changes."""
    import numpy as np
    from PySide6.QtGui import QImage
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QSplitter

    from scripts.demo_d01.common import sha

    svg = folder / "aspect-ratio.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="4000" height="2000" '
        'viewBox="0 0 200 100"><path fill="currentColor" '
        'd="M80 50 A20 20 0 1 0 120 50 A20 20 0 1 0 80 50Z"/></svg>',
        encoding="utf-8",
    )
    original = sha(svg)
    initial_size = (studio.width(), studio.height())
    studio.add_record(svg, "Aspect-ratio diagnostic", folder, None)
    QTest.qWait(100)
    assert (studio.width(), studio.height()) == initial_size, (
        "Intrinsic SVG size must not enlarge the window"
    )
    split = studio.findChild(QSplitter)
    for index, (size, panes) in enumerate([
        ((1280, 760), [400, 800]), ((1120, 900), [750, 320]), ((1440, 700), [700, 700]),
    ]):
        studio.resize(*size)
        split.setSizes(panes)
        QTest.qWait(100)
        image = studio.svg.grab().toImage().convertToFormat(QImage.Format.Format_RGBA8888)
        pixels = np.frombuffer(image.bits(), dtype=np.uint8).reshape(
            image.height(), image.bytesPerLine()
        )[:, :image.width() * 4].reshape(image.height(), image.width(), 4)
        y, x = np.where(np.all(pixels[:, :, :3] < 100, axis=2))
        assert len(x) > 100
        assert abs((x.max() - x.min()) - (y.max() - y.min())) <= 2
        assert abs((x.max() + x.min()) / 2 - (image.width() - 1) / 2) <= 2
        assert abs((y.max() + y.min()) / 2 - (image.height() - 1) / 2) <= 2
        assert image.save(str(folder / f"svg-aspect-{index}.png"))
    assert sha(svg) == original


if __name__ == "__main__":
    exercise(Path(sys.argv[1]))
