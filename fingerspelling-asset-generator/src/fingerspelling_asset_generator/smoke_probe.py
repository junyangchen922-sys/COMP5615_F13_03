"""Opt-in release probe that exercises the same UI workflow as a user."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from cv_experiment.schema3 import Vec3, load_sign_skeleton
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from .asset_manifest import AssetExportOptions, AssetExportRequest, export_svg_asset
from .controller import AppState
from .joint_editor import JointComponent, JointRef
from .main_window import MainWindow


def start_processing_probe(
    window: MainWindow,
    image_path: Path,
    report_directory: Path,
    sign_language: str,
    symbol: str,
) -> None:
    report_directory.mkdir(parents=True, exist_ok=True)
    window.select_image(image_path)
    window.language_input.setText(sign_language)
    window.symbol_input.setText(symbol)
    window.generate()
    timer = QTimer(window)
    timer.setInterval(100)

    def check_completion() -> None:
        if window.is_processing:
            return
        timer.stop()
        try:
            report = run_probe(window, image_path, report_directory)
            _write_report(report_directory, report)
            QApplication.exit(0 if report["status"] == "succeeded" else 1)
        except Exception as error:
            _write_report(
                report_directory,
                {"status": "failed", "image": str(image_path), "error": repr(error)},
            )
            QApplication.exit(1)

    timer.timeout.connect(check_completion)
    timer.start()


def run_probe(window: MainWindow, image_path: Path, report_directory: Path) -> dict[str, object]:
    """Check completed inference, edit the wrist, and persist a strictly reloaded review."""
    state = window.controller.state
    result = state.result
    succeeded = state.state is AppState.SUCCEEDED and result is not None
    all_detected = bool(
        result is not None
        and all(value == "detected" for value in asdict(result.components).values())
    )
    report: dict[str, object] = {
        "image": str(image_path),
        "message": state.status_text,
        "error": str(state.error) if state.error else window.error_label.text(),
        "all_components_detected": all_detected,
        "joint_edit_saved": False,
        "reviewed_output_dir": None,
        "reviewed_strict_reload": False,
        "original_output_unchanged": False,
        "svg_exported": False,
        "manifest_valid": False,
        "svg_hash_valid": False,
        "reviewed_json_unchanged_after_svg": False,
    }
    if result is not None:
        report.update({
            "components": asdict(result.components),
            "elapsed_ms": result.elapsed_ms,
            "output_dir": str(result.output_dir),
            "model_sha256": dict(result.model_sha256),
        })
        window.reset_camera()
    if succeeded and all_detected and result is not None:
        original_files = {path.name: path.read_bytes() for path in result.output_dir.iterdir()}
        original_wrist = result.skeleton.body.left_wrist
        report["original_left_wrist_x"] = original_wrist.x
        wrist = JointRef(JointComponent.BODY, 15)
        target = Vec3(original_wrist.x + 0.001, original_wrist.y, original_wrist.z)
        # Use the panel's normal intents so MainWindow applies JointEditSession
        # hierarchy, validation and scene refresh before calling the real saver.
        window.editor_panel.edit_toggle.setChecked(True)
        window.editor_panel.joint_selected.emit(wrist)
        window.editor_panel.target_changed.emit(wrist, target)
        session = window.editor_session
        if session is None or session.current.body.left_wrist != target:
            raise RuntimeError("The probe's 1 mm left-wrist edit was not applied")
        saved = window.save_reviewed()
        reviewed_dir = window.controller.state.current_output_dir
        if saved and reviewed_dir is not None and reviewed_dir != result.output_dir:
            report["joint_edit_saved"] = True
            report["reviewed_output_dir"] = str(reviewed_dir)
            reviewed = load_sign_skeleton(reviewed_dir)
            report["reviewed_strict_reload"] = reviewed == session.current
            reviewed_json = {
                name: (reviewed_dir / name).read_bytes()
                for name in ("body.json", "left_hand.json", "right_hand.json")
            }
            exported = export_svg_asset(AssetExportRequest(
                source_directory=reviewed_dir,
                skeleton=reviewed,
                camera=window.view.camera_snapshot(),
                options=AssetExportOptions(
                    hand="both",
                    variant="release-probe",
                    licence="NOASSERTION",
                    consultant_status="pending",
                    consultant_id=None,
                    pipeline_version="0.1.0",
                    pose_dataset_version="release-probe",
                ),
            ))
            manifest = json.loads(exported.manifest_path.read_text(encoding="utf-8"))
            record = next(
                item for item in manifest["assets"]
                if item["asset_id"] == exported.asset_id
            )
            actual_hash = hashlib.sha256(exported.svg_path.read_bytes()).hexdigest()
            report["svg_exported"] = exported.svg_path.is_file()
            report["svg_path"] = str(exported.svg_path)
            report["manifest_path"] = str(exported.manifest_path)
            report["manifest_valid"] = (
                manifest.get("schema") == "fingerspelling-asset-manifest/1.0"
                and record.get("file") == exported.svg_path.name
            )
            report["svg_hash_valid"] = (
                record.get("sha256") == actual_hash == exported.svg_sha256
            )
            report["reviewed_json_unchanged_after_svg"] = reviewed_json == {
                name: (reviewed_dir / name).read_bytes() for name in reviewed_json
            }
        report["original_output_unchanged"] = original_files == {
            path.name: path.read_bytes() for path in result.output_dir.iterdir()
        }
        report["error"] = window.error_label.text()
    skeleton_screenshot = report_directory / "skeleton.png"
    window.view.save_png(skeleton_screenshot)
    report["skeleton_screenshot_saved"] = (
        skeleton_screenshot.is_file() and skeleton_screenshot.stat().st_size > 0
    )
    report["screenshot_saved"] = window.grab().save(str(report_directory / "window.png"))
    passed = succeeded and all_detected and all(report[field] for field in (
        "joint_edit_saved", "reviewed_strict_reload", "original_output_unchanged",
        "svg_exported", "manifest_valid", "svg_hash_valid",
        "reviewed_json_unchanged_after_svg", "screenshot_saved",
        "skeleton_screenshot_saved",
    ))
    report["status"] = "succeeded" if passed else "failed"
    return report


def _write_report(report_directory: Path, report: dict[str, object]) -> None:
    (report_directory / "probe-report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
