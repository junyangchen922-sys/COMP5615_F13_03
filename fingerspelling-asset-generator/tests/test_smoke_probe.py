import json
from pathlib import Path

import pytest
from cv_experiment.pipeline import write_schema3_sample
from cv_experiment.schema3 import documents_from_skeleton, load_sign_skeleton
from PySide6.QtWidgets import QApplication
from test_main_window import photo, result, window

from fingerspelling_asset_generator.smoke_probe import start_processing_probe


def completed_inference(tmp_path, fallback=False):
    inference = result(tmp_path, fallback)
    write_schema3_sample(documents_from_skeleton(inference.skeleton), inference.output_dir)
    return inference


def test_processing_probe_drives_window_and_writes_success_report(qtbot, tmp_path, monkeypatch):
    app_window = window(qtbot, tmp_path, lambda *args, **kwargs: completed_inference(tmp_path))
    report_dir = tmp_path / "探针 report"
    exits = []
    monkeypatch.setattr(QApplication, "exit", lambda code=0: exits.append(code))
    start_processing_probe(app_window, photo(tmp_path), report_dir, "BSL", "B")
    qtbot.waitUntil(lambda: bool(exits))
    report = json.loads((report_dir / "probe-report.json").read_text(encoding="utf-8"))
    assert exits == [0]
    assert report["status"] == "succeeded"
    assert report["components"]["body"] == "detected"
    assert report["all_components_detected"] is True
    assert report["svg_exported"] is True
    assert report["manifest_valid"] is True
    assert report["svg_hash_valid"] is True
    assert report["reviewed_json_unchanged_after_svg"] is True
    assert (report_dir / "window.png").is_file()
    assert report["skeleton_screenshot_saved"] is True
    assert (report_dir / "skeleton.png").read_bytes() == b"fake-png"


def test_processing_probe_rejects_partial_result(qtbot, tmp_path, monkeypatch):
    app_window = window(
        qtbot, tmp_path, lambda *args, **kwargs: completed_inference(tmp_path, True)
    )
    report_dir = tmp_path / "partial report"
    exits = []
    monkeypatch.setattr(QApplication, "exit", lambda code=0: exits.append(code))
    start_processing_probe(app_window, photo(tmp_path), report_dir, "BSL", "B")
    qtbot.waitUntil(lambda: bool(exits))
    report = json.loads((report_dir / "probe-report.json").read_text(encoding="utf-8"))
    assert exits == [1]
    assert report["status"] == "failed"
    assert report["all_components_detected"] is False


def test_processing_probe_reports_screenshot_failure(qtbot, tmp_path, monkeypatch):
    app_window = window(qtbot, tmp_path, lambda *args, **kwargs: completed_inference(tmp_path))
    report_dir = tmp_path / "screenshot failure"
    exits = []

    class FailedCapture:
        def save(self, _path):
            return False

    monkeypatch.setattr(app_window, "grab", FailedCapture)
    monkeypatch.setattr(QApplication, "exit", lambda code=0: exits.append(code))
    start_processing_probe(app_window, photo(tmp_path), report_dir, "BSL", "B")
    qtbot.waitUntil(lambda: bool(exits))
    report = json.loads((report_dir / "probe-report.json").read_text(encoding="utf-8"))
    assert exits == [1]
    assert report["status"] == "failed"
    assert report["screenshot_saved"] is False


def test_image_probe_edits_and_strictly_reloads_reviewed_output(qtbot, tmp_path, monkeypatch):
    inference = completed_inference(tmp_path)
    original_files = {path.name: path.read_bytes() for path in inference.output_dir.iterdir()}
    app_window = window(qtbot, tmp_path, lambda *args, **kwargs: inference)
    report_dir = tmp_path / "reviewed 探针"
    exits = []
    monkeypatch.setattr(QApplication, "exit", lambda code=0: exits.append(code))

    start_processing_probe(app_window, photo(tmp_path), report_dir, "BSL", "B")
    qtbot.waitUntil(lambda: bool(exits))
    report = json.loads((report_dir / "probe-report.json").read_text(encoding="utf-8"))

    assert report["joint_edit_saved"] is True
    assert report["reviewed_strict_reload"] is True
    reviewed = Path(report["reviewed_output_dir"])
    assert reviewed.is_dir()
    assert reviewed != inference.output_dir
    assert reviewed.parent == inference.output_dir.parent
    assert load_sign_skeleton(reviewed).body.left_wrist.x == pytest.approx(
        inference.skeleton.body.left_wrist.x + 0.001
    )
    assert report["original_left_wrist_x"] == inference.skeleton.body.left_wrist.x
    assert report["original_output_unchanged"] is True
    assert report["svg_exported"] is True
    assert Path(report["svg_path"]).is_file()
    assert Path(report["manifest_path"]).is_file()
    assert report["manifest_valid"] is True
    assert report["svg_hash_valid"] is True
    assert report["reviewed_json_unchanged_after_svg"] is True
    unchanged_files = {path.name: path.read_bytes() for path in inference.output_dir.iterdir()}
    assert unchanged_files == original_files
    assert app_window.controller.state.current_output_dir == reviewed
    assert app_window.controller.state.result is inference
    assert app_window.editor_session is not None and not app_window.editor_session.is_dirty
    assert exits == [0]
