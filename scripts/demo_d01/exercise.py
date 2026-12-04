# ruff: noqa: E402
"""Actual Qt/MediaPipe offline exercise. One top-level event loop, no nested waits."""

import os
import sys
import time
from pathlib import Path

from .common import config, export_result, setup_imports, sha, write

setup_imports()
from fingerspelling_asset_generator.joint_editor import JointComponent, JointRef, joint_position
from fingerspelling_asset_generator.main_window import UnsavedChoice
from fingerspelling_asset_generator.resources import locate_resources
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from cv_experiment.schema3 import Vec3

from .app import DemoWindow


def assert_model_matches_editor(window):
    import numpy as np

    from .common import read

    state = read(window.studio.preview_directory / "native-state.json")
    for hand in state["hands"]:
        actual = [[p.x, p.y, p.z] for p in getattr(
            window.editor_session.current, hand["side"] + "_hand"
        ).landmarks]
        np.testing.assert_array_equal(actual, hand["scene_points"])


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    c = config()
    out = Path(c["output_root"]) / "verification"
    out.mkdir(parents=True, exist_ok=True)
    w = DemoWindow(
        resources=locate_resources(Path(c["resource_root"])),
        output_root=Path(c["output_root"]) / "observations",
        unsaved_prompt=lambda: UnsavedChoice.DISCARD,
    )
    image = Path(os.environ["D01_TEST_IMAGE"])
    w.setWindowTitle("Fingerspelling Photo Editor — MANO verification")
    w.show()
    state = {"stage": 0, "ticks": 0, "start": time.monotonic(), "error": None}
    timer = QTimer()
    timer.setInterval(300)

    def shot(window, name):
        window.grab().save(str(out / name))
        if hasattr(window, "plot") and getattr(window, "preview_directory", None):
            window.plot.screenshot(str(out / (Path(name).stem + "-3d-framebuffer.png")))

    def tick():
        try:
            state["ticks"] += 1
            if time.monotonic() - state["start"] > 360:
                raise TimeoutError("Exercise timed out")
            stage = state["stage"]
            if stage == 0:
                shot(w, "01-startup.png")
                w.language_input.setText("BSL")
                w.symbol_input.setText("E")
                w.select_image(image)
                w.generate()
            elif stage == 1:
                if w.is_processing:
                    return
                if w.editor_session is None:
                    raise RuntimeError(w.error_label.text())
                if "confirmation_wait" not in state:
                    if os.environ.get("D01_PRECONFIRM_EDIT") == "1":
                        w.editor_panel.edit_toggle.setChecked(True)
                        ref = JointRef(JointComponent.LEFT_HAND, 0)
                        w._select_joint(ref)
                        p = joint_position(w.editor_session.current, ref)
                        w._target_changed(ref, Vec3(p.x + 0.01, p.y, p.z))
                    state["confirmation_wait"] = time.monotonic()
                    state["unconfirmed_skeleton"] = w.editor_session.current
                assert w.studio is None, "Studio must not open automatically"
                assert w.editor_session.current == state["unconfirmed_skeleton"]
                if time.monotonic() - state["confirmation_wait"] < 2.0:
                    return
                shot(w, "02-imported-skeleton.png")
                state["import_wrists"] = [
                    [getattr(p, axis) for axis in ("x", "y", "z")]
                    for p in (
                        w.editor_session.current.left_hand.landmarks[0],
                        w.editor_session.current.right_hand.landmarks[0],
                    )
                ]
                assert w.confirm_preview_button.isEnabled()
                QTest.mouseClick(w.confirm_preview_button, Qt.MouseButton.LeftButton)
                assert not hasattr(w.studio, "history")
                assert w.studio.records == []
                assert w.studio.jobs.busy
                assert not w.confirm_preview_button.isEnabled()
            elif stage == 2:
                s = w.studio
                if s.jobs.busy:
                    assert s.view_stack.currentWidget() is s.loading_view
                    if not state.get("loading_captured"):
                        shot(s, "02-generating-model.png")
                        state["loading_captured"] = True
                    return
                assert s.view_stack.currentWidget() is s.plot
                if not s.preview_directory:
                    raise RuntimeError(s.task_note.text())
                import numpy as np

                wrists = np.array(
                    [
                        [getattr(p, axis) for axis in ("x", "y", "z")]
                        for p in (
                            w.editor_session.current.left_hand.landmarks[0],
                            w.editor_session.current.right_hand.landmarks[0],
                        )
                    ]
                )
                np.testing.assert_allclose(
                    wrists.mean(0), np.mean(state["import_wrists"], axis=0), atol=1e-8
                )
                assert_model_matches_editor(w)
                state["aligned_wrists"] = wrists.tolist()
                shot(w, "03-aligned-skeleton.png")
                shot(s, "03-hand-preview.png")
                before_mesh = sha(s.preview_directory / "meshes.npz")
                before_output = s.current_id()
                s.rotation.setValue(12)
                assert s.current_id() != before_output
                s.freeze_camera()
                assert s.current_id() != before_output
                turned_output = s.output_camera.copy()
                s.reset_camera()
                assert s.output_camera == turned_output
                assert sha(s.preview_directory / "meshes.npz") == before_mesh
                s.rotation.setValue(25)
                s.pitch.setValue(18)
                state["expected_camera"] = s.camera()
                state["first"] = s.current_id()
                # No Use current view click: line preview must capture these sliders.
                QTest.mouseClick(s.line_button, Qt.MouseButton.LeftButton)
                from .common import read

                assert read(s.jobs.directory / "job.json")["camera"] == state["expected_camera"]
            elif stage == 3:
                s = w.studio
                if s.jobs.busy:
                    return
                if not s.references:
                    raise RuntimeError(s.task_note.text())
                s.show_record(
                    next(
                        i
                        for i, r in enumerate(s.records)
                        if r["directory"] == str(s.references) and r["label"] == "Line preview"
                    )
                )
                shot(s, "04-direct-svg.png")
                assert s.camera() == state["expected_camera"]
                assert s.current_id() == state["first"]
                s.rotation.setValue(35)
                s.refresh()
                assert "previous settings" in s.result_note.text()
                w.editor_panel.edit_toggle.setChecked(True)
                ref = JointRef(JointComponent.LEFT_HAND, 8)
                w._select_joint(ref)
                p = joint_position(w.editor_session.current, ref)
                w._target_changed(ref, Vec3(p.x + 0.002, p.y, p.z))
                s.refresh()
                assert s.current_id() is None and "previous settings" in s.result_note.text()
                shot(s, "05-stale-after-edit.png")
                state["scales"] = s.scales.copy() if s.scales else None
                state["output_camera"] = s.output_camera.copy()
                s.update_preview()
            elif stage == 4:
                s = w.studio
                if s.jobs.busy:
                    return
                assert_model_matches_editor(w)
                assert s.current_id() is not None, s.task_note.text()
                assert s.scales == state["scales"] and s.current_id() != state["first"]
                assert s.camera() == s.home_camera
                assert s.rotation.value() == 0
                assert s.output_camera == state["output_camera"]
                s.trace_file(
                    Path(c["demo_png"]), {"source": "historical G01-B E PNG", "api_called": False}
                )
            elif stage == 5:
                s = w.studio
                if s.jobs.busy:
                    return
                vectors = [r for r in s.records if r["label"] == "Smoothed SVG"]
                if not vectors:
                    raise RuntimeError(s.task_note.text())
                r = vectors[-1]
                assert len(s.records) == 2
                s.show_format(".png")
                assert Path(s.records[s.result_index]["path"]).suffix == ".png"
                s.show_format(".svg")
                assert Path(s.records[s.result_index]["path"]).suffix == ".svg"
                shot(s, "06-offline-svg.png")
                export_result(
                    Path(r["path"]), out / "exported.svg", {"record": r, "publication_ready": False}
                )
                s.add_record(out / "exported.svg", "Reopened exported SVG", out, None)
                shot(s, "07-reopened-svg.png")
                s.toggle_theme()
                w.toggle_theme()
            elif stage == 6:
                s = w.studio
                shot(s, "08-dark-svg.png")
                shot(w, "09-dark-editor.png")
                s.resize(1040, 740)
            elif stage == 7:
                s = w.studio
                shot(s, "10-resized.png")
                if os.environ.get("D01_MANO_SESSION_CHECK") == "1":
                    assert s.size.currentData() == "2048*2048"
                    from unittest.mock import patch

                    with patch.object(QFileDialog, "getExistingDirectory", return_value=str(out)):
                        s.save_mano()
                    session = next(out.glob("hand-session-*/session.json"))
                    state["saved_mesh"] = sha(session.parent / "meshes.npz")
                    with patch.object(
                        QFileDialog, "getOpenFileName", return_value=(str(session), "")
                    ):
                        s.resume_mano()
                else:
                    s.open_mano()
            elif stage == 8:
                s = w.studio
                if s.jobs.busy:
                    return
                if os.environ.get("D01_MANO_SESSION_CHECK") == "1":
                    assert s.current_id() is not None
                    import numpy as np

                    session = next(out.glob("hand-session-*/session.json"))
                    with (
                        np.load(session.parent / "meshes.npz") as a,
                        np.load(s.preview_directory / "meshes.npz") as b,
                    ):
                        for name in a.files:
                            np.testing.assert_array_equal(a[name], b[name])
                    assert_model_matches_editor(w)
                    state["full_pose_session_roundtrip"] = True
                if hasattr(s, "mano_dialog"):
                    shot(s.mano_dialog, "11-mano-viewer.png")
                    s.mano_dialog.close()
                write(
                    out / "exercise.json",
                    {
                        "actual_source_inference": True,
                        "editor_matches_actual_model_after_preview_edit_and_restore": True,
                        "line_preview_captures_current_camera": state["expected_camera"],
                        "no_auto_studio_after_two_seconds": True,
                        "preconfirmation_edit": os.environ.get("D01_PRECONFIRM_EDIT") == "1",
                        "actual_confirmation_button_clicked": True,
                        "source_image_sha256": sha(image),
                        "output_svg_sha256": sha(out / "exported.svg"),
                        "event_loop_ticks": state["ticks"],
                        "full_pose_session_roundtrip": state.get(
                            "full_pose_session_roundtrip", False
                        ),
                        "generation_size": s.size.currentData(),
                        "import_wrists": state["import_wrists"],
                        "aligned_wrists": state["aligned_wrists"],
                        "real_api_requests": 0,
                        "simulated_api": "separate test_offline.py",
                        "records": s.records,
                        "source_skeleton_output": str(w.controller.state.result.output_dir),
                        "status": "offline exercise completed",
                    },
                )
                timer.stop()
                if os.environ.get("D01_EXERCISE_HOLD") == "1":
                    s.show()
                    s.raise_()
                    return
                w.close()
                app.quit()
                return
            state["stage"] += 1
            print("stage", state["stage"], flush=True)
        except Exception as e:
            import traceback

            traceback.print_exc()
            state["error"] = str(e)
            timer.stop()
            if w.studio and w.studio.jobs.busy:
                w.studio.jobs.finished.connect(lambda *_: app.quit())
            else:
                w.close()
                app.quit()

    timer.timeout.connect(tick)
    timer.start()
    app.exec()
    return 1 if state["error"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
