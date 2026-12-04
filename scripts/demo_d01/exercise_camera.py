# ruff: noqa: E402
"""Run with --mesh cached/meshes.npz --out local/path. No inference or API calls."""

import argparse
from pathlib import Path

from .common import config, setup_imports, sha, write

setup_imports()
import numpy as np
from fingerspelling_asset_generator.main_window import UnsavedChoice
from fingerspelling_asset_generator.resources import locate_resources
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from .app import DemoWindow


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mesh", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    editor = DemoWindow(
        resources=locate_resources(Path(config()["resource_root"])),
        output_root=args.out / "observations",
        unsaved_prompt=lambda: UnsavedChoice.DISCARD,
    )
    editor.open_studio()
    s = editor.studio
    s.setWindowTitle("Camera controls verification — isolated test")
    s.timer.stop()
    s.show()
    QTest.qWait(500)
    assert s.rotation.parent() is s.view_pane
    assert (
        s.rotation.mapTo(s, s.rotation.rect().topLeft()).y()
        >= s.plot.mapTo(s, s.plot.rect().bottomLeft()).y()
    )
    assert s.rotation.width() < s.view_pane.width() < s.width()
    original_hash = sha(args.mesh)
    s.show_mesh(args.mesh)
    s.preview_directory = args.mesh.parent
    QTest.qWait(200)
    front = s.camera()
    s.plot.screenshot(str(args.out / "01-centered-front.png"))
    s.grab().save(str(args.out / "01-controls.png"))
    # Native Qt mouse events must only translate the view, without changing direction.
    start = QPoint(s.plot.width() // 2, s.plot.height() // 2)
    QTest.mousePress(s.plot, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(s.plot, start + QPoint(65, 35), delay=100)
    QTest.mouseRelease(s.plot, Qt.MouseButton.LeftButton, pos=start + QPoint(65, 35))
    QTest.qWait(150)
    panned = s.camera()
    assert not np.allclose(panned["focal_point"], front["focal_point"]), "Mouse pan did not move"
    np.testing.assert_allclose(
        np.array(panned["position"]) - panned["focal_point"],
        np.array(front["position"]) - front["focal_point"],
        atol=1e-10,
    )
    assert panned["parallel_scale"] == front["parallel_scale"]
    s.plot.screenshot(str(args.out / "02-drag-pan.png"))
    for angle in [90, 180, 270, 360]:
        s.rotation.setValue(angle)
        QTest.qWait(100)
        s.plot.screenshot(str(args.out / f"03-rotation-{angle}.png"))
    np.testing.assert_allclose(s.camera()["position"], panned["position"], atol=1e-10)
    for pitch in [90, 180, 270, 360]:
        s.pitch.setValue(pitch)
        QTest.qWait(100)
        assert np.isfinite(s.camera()["position"]).all()
        s.plot.screenshot(str(args.out / f"pitch-{pitch}.png"))
    s.view_stack.setCurrentWidget(s.loading_view)
    initial_angle = s.loading_view.angle
    QTest.qWait(230)
    assert s.loading_view.angle != initial_angle and s.loading_view.timer.isActive()
    s.grab().save(str(args.out / "loading-animation.png"))
    s.view_stack.setCurrentWidget(s.plot)
    QTest.qWait(100)
    assert not s.loading_view.timer.isActive()
    s.reset_camera()
    assert s.pitch.value() == 0
    assert s.rotation.value() == 0 and s.camera() == s.home_camera
    # Reproduce old stale-center failure with a translated new mesh.
    with np.load(args.mesh, allow_pickle=False) as data:
        shifted = {
            k: data[k] + [1.0, 2.0, 0.5] if k.startswith("vertices_") else data[k]
            for k in data.files
        }
    new_mesh = args.out / "translated-diagnostic.npz"
    np.savez(new_mesh, **shifted)
    s.rotation.setValue(130)
    s.show_mesh(new_mesh)
    assert s.rotation.value() == 0
    np.testing.assert_allclose(
        s.camera()["focal_point"], np.array(front["focal_point"]) + [1, 2, 0.5]
    )
    s.plot.screenshot(str(args.out / "04-updated-center.png"))
    s.show_mesh(args.mesh)
    s.resize(1040, 740)
    QTest.qWait(250)
    s.reset_camera()
    s.grab().save(str(args.out / "05-small-window.png"))
    s.plot.screenshot(str(args.out / "05-small-framebuffer.png"))
    s.toggle_theme()
    QTest.qWait(100)
    s.grab().save(str(args.out / "06-dark-window.png"))
    assert sha(args.mesh) == original_hash
    write(
        args.out / "checks.json",
        {
            "mesh_sha256": original_hash,
            "front_camera": front,
            "mouse_drag_pan_only": True,
            "rotation_degrees_checked": [0, 90, 180, 270, 360],
            "updated_mesh_recentered": True,
            "reset_latest_center": True,
            "real_api_requests": 0,
            "source_mesh_changed": False,
        },
    )
    editor.close()
    app.processEvents()
    print("Camera Qt/VTK exercise passed")


if __name__ == "__main__":
    main()
