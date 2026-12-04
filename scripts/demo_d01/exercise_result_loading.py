# ruff: noqa: E402
"""Actual Qt display with simulated job states. Never calls an AI service."""

import argparse
import shutil
from pathlib import Path

from .common import config, new_job, setup_imports, write

setup_imports()
from fingerspelling_asset_generator.main_window import UnsavedChoice
from fingerspelling_asset_generator.resources import locate_resources
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from .app import DemoWindow


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--png", type=Path, required=True)
    parser.add_argument("--svg", type=Path, required=True)
    parser.add_argument("--mesh", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    app = QApplication([])
    editor = DemoWindow(
        resources=locate_resources(Path(config()["resource_root"])),
        output_root=args.out / "observations",
        unsaved_prompt=lambda: UnsavedChoice.DISCARD,
    )
    editor.import_timer.stop()
    editor.open_studio()
    s = editor.studio
    s.timer.stop()
    QTest.qWait(250)
    s.show_mesh(args.mesh)
    s.preview_directory = args.mesh.parent
    job = new_job(args.out, "generate", {"simulation": True})
    shutil.copyfile(args.png, job / "original.png")
    s.add_record(job / "original.png", "Existing PNG", job, None)
    s.jobs.directory = job
    s.jobs.process = object()  # Busy state only. No subprocess or network.
    write(job / "status.json", {"status": "running", "kind": "generate"})
    s.refresh()
    assert s.stack.currentWidget() is s.result_loading
    angle = s.result_loading.angle
    QTest.qWait(220)
    assert s.result_loading.angle != angle
    assert not s.export_button.isEnabled()
    assert "Generating AI" in s.result_loading.title
    s.grab().save(str(args.out / "01-ai-loading.png"))
    write(job / "status.json", {"status": "running", "phase": "vectorizing"})
    s.refresh()
    assert "Converting PNG" in s.result_loading.title
    s.grab().save(str(args.out / "02-svg-loading.png"))
    s.jobs.process = None
    s.finished(
        job,
        {
            "status": "png_ready_vector_failed",
            "png": "original.png",
            "vector_error": "structure_rejected",
        },
    )
    assert s.stack.currentWidget() is s.png
    assert not s.result_loading.timer.isActive()
    assert not s.format_buttons[".svg"].isEnabled()
    assert s.format_buttons[".png"].isEnabled() and s.export_button.isEnabled()
    assert "structure checks" in s.task_note.text()
    s.grab().save(str(args.out / "03-png-only-explained.png"))
    # A valid existing SVG tests successful completion; not this rejected image's result.
    shutil.copyfile(args.svg, job / "valid-existing.svg")
    s.finished(job, {"status": "complete", "png": "original.png", "svg": "valid-existing.svg"})
    assert s.stack.currentWidget() is s.svg
    assert "SVG ready" in s.task_note.text()
    s.grab().save(str(args.out / "04-simulated-svg-ready.png"))
    # Failed/late completion without a new record must restore the previous visible result.
    s.jobs.process = object()
    s.refresh()
    assert s.stack.currentWidget() is s.result_loading
    s.jobs.process = None
    s.refresh()
    assert s.stack.currentWidget() is s.svg and not s.result_loading.timer.isActive()
    write(
        args.out / "checks.json",
        {
            "actual_qt": True,
            "simulated_job_states": True,
            "actual_ai_requests": 0,
            "phase_labels": True,
            "animation_advances": True,
            "png_only_failure_explained": True,
            "success_selects_svg": True,
            "previous_result_restored": True,
        },
    )
    editor.close()
    app.processEvents()
    print("Right result loading UI checks passed; zero AI requests")


if __name__ == "__main__":
    main()
