# ruff: noqa: E402
"""Actual Qt/VTK skeleton controls check using cached targets; no inference/API."""

import argparse
from pathlib import Path

from .common import config, setup_imports, write

setup_imports()
import numpy as np
from fingerspelling_asset_generator.joint_editor import ALL_JOINTS, JointEditSession, joint_position
from fingerspelling_asset_generator.main_window import UnsavedChoice
from fingerspelling_asset_generator.resources import locate_resources
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from cv_experiment.schema3 import load_sign_skeleton

from .app import DemoWindow


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--targets", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    w = DemoWindow(
        resources=locate_resources(Path(config()["resource_root"])),
        output_root=args.out / "observations",
        unsaved_prompt=lambda: UnsavedChoice.DISCARD,
    )
    w.show()
    QTest.qWait(400)
    sk = load_sign_skeleton(args.targets)
    w.editor_session = JointEditSession(sk)
    v = w.view
    v.show_skeleton(sk)
    w._sync_editor()
    QTest.qWait(200)

    def camera():
        cam = v.interactor.camera
        return np.array([cam.position, cam.focal_point, cam.up])

    front = camera()
    original = repr(sk)
    v.interactor.screenshot(str(args.out / "front.png"))
    w.grab().save(str(args.out / "controls-light.png"))
    assert v.rotation.width() < v.width() < w.width()
    assert v.rotation.mapTo(v, QPoint()).y() >= v.interactor.height()

    def pan(button):
        before = camera()
        start = QPoint(v.interactor.width() // 2, v.interactor.height() // 2)
        QTest.mousePress(v.interactor, button, pos=start)
        QTest.mouseMove(v.interactor, start + QPoint(35, 20), delay=100)
        QTest.mouseRelease(v.interactor, button, pos=start + QPoint(35, 20))
        QTest.qWait(70)
        after = camera()
        assert not np.allclose(before[1], after[1]), "Pan must move focal point"
        np.testing.assert_allclose(before[0] - before[1], after[0] - after[1], atol=1e-9)
        np.testing.assert_allclose(before[2], after[2], atol=1e-9)

    pan(Qt.MouseButton.LeftButton)
    panned = camera()
    for slider in (v.rotation, v.pitch):
        for angle in (90, 180, 270, 360):
            slider.setValue(angle)
            QTest.qWait(30)
            assert np.isfinite(camera()).all()
        np.testing.assert_allclose(camera(), panned, atol=1e-9)
    assert repr(v.skeleton) == original
    v.rotation.setValue(35)
    v.pitch.setValue(20)
    rotated = camera()
    v.refresh_skeleton(sk)
    np.testing.assert_allclose(camera(), rotated)
    assert (v.rotation.value(), v.pitch.value()) == (35, 20)
    v.interactor.screenshot(str(args.out / "rotated.png"))
    w.reset_camera()
    np.testing.assert_allclose(camera(), front)
    assert (v.rotation.value(), v.pitch.value()) == (0, 0)

    w.editor_panel.edit_toggle.setChecked(True)
    assert v._edit_mode
    # Actual mouse gesture at an isolated shoulder; exercise editor event pipeline.
    ref = ALL_JOINTS[0]
    point = v._get_projector().world_to_display(joint_position(sk, ref))
    ratio = v.interactor.devicePixelRatioF()
    start = QPoint(round(point.x / ratio), round(v.interactor.height() - 1 - point.y / ratio))
    before = camera()
    QTest.mousePress(v.interactor, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(v.interactor, start + QPoint(12, 8), delay=100)
    QTest.mouseRelease(v.interactor, Qt.MouseButton.LeftButton, pos=start + QPoint(12, 8))
    QTest.qWait(100)
    assert repr(w.editor_session.current) != original, "Joint drag must still edit points"
    np.testing.assert_allclose(camera(), before)
    pan(Qt.MouseButton.RightButton)
    w.editor_panel.browse_toggle.setChecked(True)
    pan(Qt.MouseButton.LeftButton)
    v.rotation.setValue(80)
    v.show_skeleton(sk)
    assert v.rotation.value() == v.pitch.value() == 0
    np.testing.assert_allclose(camera(), front)
    w.resize(1040, 820)
    w.toggle_theme()
    QTest.qWait(200)
    w.grab().save(str(args.out / "controls-dark-small.png"))
    v.interactor.screenshot(str(args.out / "dark-viewport.png"))
    write(
        args.out / "checks.json",
        {
            "status": "passed",
            "checks": [
                "browse mouse pans without rotation",
                "yaw and pitch full turns including poles",
                "camera controls preserve skeleton",
                "refresh preserves camera and slider angles",
                "reset/new skeleton reset sliders",
                "edit-mode joint dragging works",
                "edit right-drag pans",
                "return to browse pans",
                "light/dark and minimum window size",
            ],
            "inference_calls": 0,
            "api_calls": 0,
        },
    )
    w.close()
    app.processEvents()


if __name__ == "__main__":
    main()
