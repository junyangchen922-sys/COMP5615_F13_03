"""Offline refinement checks: real Qt dialogs, simulated provider, no inference."""
import base64
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from scripts.demo_d01 import generation, refinement, revisions
from scripts.demo_d01.common import read, sha, write
from scripts.demo_d01.test_offline import Transport
from scripts.demo_d01.upload_consent import bind_confirmation, consent_record
from scripts.g01b import client

ENV = {"DASHSCOPE_API_KEY": "simulated-not-a-secret", "DASHSCOPE_REGION": "singapore"}


def saved_ai(folder):
    directory = folder / "first-generation"
    source = folder / "references"
    directory.mkdir()
    source.mkdir()
    image = Image.new("RGB", (1024, 1024), "white")
    ImageDraw.Draw(image).ellipse((200, 100, 700, 800), outline="black", width=5)
    image.save(directory / "original.png")
    Image.new("RGB", (200, 300), "silver").save(source / "photo.png")
    write(directory / "job.json", {
        "kind": "generate", "input_id": "old-pose", "size": "1024*1024",
        "references_directory": str(source),
        "reference_hashes": {"photo.png": sha(source / "photo.png")},
    })
    write(directory / "status.json", {"status": "complete", "png": "original.png"})
    return revisions.result_records(directory)


def job_from_source(folder, include_photo=True):
    source = folder / "refinement-input"
    source.mkdir()
    for name, color in (("previous.png", "white"), ("photo.png", "silver")):
        Image.new("RGB", (1024, 1024), color).save(source / name)
    names = ["previous.png"] + (["photo.png"] if include_photo else [])
    text = "Clarify only the visible thumb edge. Keep the other hand unchanged."
    consent = consent_record(
        source, "old-pose", "1024*1024", reference_names=names, full_prompt=text,
    )
    job = {
        "kind": "generate", "mode": "refine", "input_id": "old-pose",
        "size": "1024*1024", "references_directory": str(source),
        "reference_order": names, "reference_hashes": consent["reference_hashes"],
        "upload_consent": consent, "prompt_text": text, "ledger": str(folder / "ledger"),
    }
    return source, job


@pytest.mark.parametrize("include_photo", [True, False])
def test_exact_parent_image_order_and_editable_prompt(tmp_path, include_photo):
    source, job = job_from_source(tmp_path, include_photo)
    dest = tmp_path / "job"
    dest.mkdir()
    prepared = generation.prepare(dest, job)
    confirmation = bind_confirmation(prepared, job)
    payload = client.build_request(prepared, read(prepared / "config.json"))
    content = payload["input"]["messages"][0]["content"]
    images = [entry["image"] for entry in content if "image" in entry]
    assert len(images) == (2 if include_photo else 1)
    assert base64.b64decode(images[0].split(",", 1)[1]) == (source / "previous.png").read_bytes()
    assert content[-1]["text"] == job["prompt_text"]
    assert read(confirmation)["request_fingerprint"]
    assert not (prepared / "shaded.png").exists()
    assert not (prepared / "structure.png").exists()
    # A changed reference set cannot reuse approval.
    job["upload_consent"]["reference_order"] = ["photo.png", "previous.png"]
    with pytest.raises(ValueError):
        bind_confirmation(prepared, job)


@pytest.mark.parametrize("mode,status", [
    ("auth", "rejected_no_auto_retry"), ("timeout", "outcome_unknown_no_auto_retry"),
    ("download", "download_failed"),
])
def test_refinement_request_failure_never_reposts(tmp_path, mode, status):
    _, job = job_from_source(tmp_path)
    dest = tmp_path / "job"
    dest.mkdir()
    transport = Transport(mode)
    result = generation.generate(dest, job, transport, ENV)
    assert result["status"] == status
    with pytest.raises(client.GateError, match="already reserved"):
        client.generate(
            dest / "prepared", bind_confirmation(dest / "prepared", job),
            tmp_path / "ledger", transport, ENV,
        )
    assert transport.posts == 1


def test_png_kept_and_local_vectorization_after_simulated_generation(tmp_path, monkeypatch):
    from scripts.demo_d01 import worker

    _, job = job_from_source(tmp_path)
    dest = tmp_path / "job"
    dest.mkdir()
    calls = []

    def trace(png, target, metadata):
        calls.append(sha(png))
        target.mkdir()
        svg = target / "result.svg"
        svg.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">'
            '<metadata>{"publication_ready":false}</metadata>'
            '<path fill="currentColor" d="M1 1H20V20Z"/></svg>', encoding="utf-8",
        )
        return svg

    monkeypatch.setattr(worker, "trace_png", trace)
    monkeypatch.setattr(worker, "vectorization_summary", lambda _: {})
    transport = Transport("success")
    result = generation.generate(dest, job, transport, ENV)
    assert result["status"] == "complete" and (dest / result["svg"]).is_file()
    assert calls == [sha(dest / result["png"])]
    assert transport.posts == 1
    # Local retry failure preserves the downloaded parent independently.
    monkeypatch.setattr(worker, "trace_png", lambda *a: (_ for _ in ()).throw(ValueError()))
    result = generation.finish_download(dest, job, Path(result["request_directory"]))
    assert result["status"] == "png_ready_vector_failed"
    assert (dest / "original.png").is_file() and transport.posts == 1


def test_saved_provenance_and_tampering(tmp_path):
    records = saved_ai(tmp_path)
    result = revisions.ai_result(records)
    assert result and revisions.original_photo(result)
    unrelated = tmp_path / "unrelated.png"
    Image.new("RGB", (64, 64), "white").save(unrelated)
    assert revisions.ai_result([{
        "path": str(unrelated), "directory": str(tmp_path), "input_id": None,
    }]) is None
    photo = Path(revisions.original_photo(result)["path"])
    photo.write_bytes(b"changed")
    assert revisions.original_photo(result) is None
    records[0]["path"] = str(unrelated)
    assert revisions.ai_result(records) is None


def test_cancel_and_busy_do_not_queue_any_generation(tmp_path, monkeypatch):
    from scripts.demo_d01 import refinement_dialog

    records = saved_ai(tmp_path)
    queued = []
    studio = SimpleNamespace(
        jobs=SimpleNamespace(busy=False, start=queued.append), records=records,
        photo_identity=lambda: "photo", root=tmp_path, settings={},
        task_note=SimpleNamespace(setText=lambda _: None),
    )
    monkeypatch.setattr(generation, "preflight", lambda *a: None)
    monkeypatch.setattr(refinement_dialog, "confirm_refinement", lambda *a: None)
    refinement.begin(studio)
    assert queued == []
    assert len(list(tmp_path.glob("refinement-inputs-*"))) == 1
    studio.jobs.busy = True
    refinement.begin(studio)
    assert len(list(tmp_path.glob("refinement-inputs-*"))) == 1


def test_real_qt_refinement_and_version_comparison(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), str(tmp_path)],
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert read(tmp_path / "checks.json")["api_requests"] == 0


def exercise(folder):
    from scripts.demo_d01.common import setup_imports
    setup_imports()
    from fingerspelling_asset_generator.resources import ApplicationResources
    from fingerspelling_asset_generator.widgets import SkeletonView
    from PySide6.QtCore import QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QPushButton, QWidget

    from scripts.demo_d01.app import DemoWindow
    from scripts.demo_d01.refinement_dialog import RefinementDialog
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
    s = Studio(w)
    s.timer.stop()
    s.root = folder
    s.show()
    original = saved_ai(folder)
    s.add_record(Path(original[0]["path"]), "AI PNG", Path(original[0]["directory"]), "old-pose")
    original = [dict(r) for r in s.records]
    s.refresh()
    assert s.refine_button.isVisible() and s.refine_button.isEnabled()
    assert not s.ai_button.isEnabled(), "Refinement must work without a new 3D preview"
    generation.preflight = lambda *a: None  # No credentials or network needed for UI checks.
    queued = []
    s.jobs.start = queued.append
    errors = []
    accepted = []

    def edit_dialog():
        dialog = app.activeModalWidget()
        try:
            assert isinstance(dialog, RefinementDialog)
            dialog.where.setCurrentText("Image-left hand")
            dialog.part.setCurrentText("Thumb")
            dialog.notes.setText("upper edge near palm; \u4fdd\u7559\u53f3\u624b")
            assert dialog.prompt.isReadOnly()
            assert "Image-left hand" in dialog.prompt.toPlainText()
            dialog.preview_button.click()
            QTest.qWait(100)
            assert dialog.prompt.isVisible()
            dialog.grab().save(str(folder / "guided-prompt.png"))
            dialog.edit_button.click()
            assert not dialog.prompt.isReadOnly() and not dialog.where.isEnabled()
            dialog.prompt.setPlainText("x" * 4001)
            assert not dialog.submit.isEnabled()
            text = "Edit image 1: clarify the left thumb upper edge only. Preserve everything else."
            dialog.prompt.setPlainText(text)
            accepted.append(text)
            assert dialog.submit.isEnabled()
            dialog.grab().save(str(folder / "edited-prompt.png"))
            dialog.submit.click()
        except Exception as exc:
            errors.append(repr(exc))
            dialog.reject()

    QTimer.singleShot(150, edit_dialog)
    s.refine_button.click()
    assert not errors, errors
    assert len(queued) == 1
    dest = queued[0]
    job = read(dest / "job.json")
    assert job["mode"] == "refine" and job["prompt_edited"]
    assert job["prompt_text"] == accepted[0]
    assert job["reference_order"] == ["previous.png", "photo.png"]
    assert job["parent_records"] == original and job["size"] == "1024*1024"
    assert job["input_id"] == "old-pose" and s.current_id() is None
    # Simulated completed worker output. No inference, HTTP, or vector fitting is faked as real.
    image = Image.new("RGB", (1024, 1024), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((200, 100, 700, 800), outline="black", width=5)
    draw.arc((180, 200, 550, 500), 15, 130, fill="black", width=6)
    image.save(dest / "original.png")
    svg = dest / "result.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">'
        '<metadata>{"publication_ready":false}</metadata>'
        '<path fill="none" stroke="currentColor" stroke-width="5" '
        'd="M200 100H700V800H200Z"/></svg>', encoding="utf-8",
    )
    status = {"status": "complete", "png": "original.png", "svg": "result.svg"}
    write(dest / "status.json", status)
    s.finished(dest, status)
    assert s.records[0]["directory"] == str(dest)
    assert s.stack.currentWidget() is s.svg
    assert s.refine_button.isEnabled() and s.compare_button.isVisible()
    assert len(s.revision_pairs) == 1
    after = [dict(r) for r in s.records]

    def choose(side):
        def callback():
            dialog = app.activeModalWidget()
            try:
                QTest.qWait(100)
                dialog.grab().save(str(folder / ("compare-" + side + ".png")))
                dialog.findChild(QPushButton, "use-" + side).click()
            except Exception as exc:
                errors.append(repr(exc))
                dialog.reject()
        QTimer.singleShot(100, callback)
        s.compare_button.click()

    choose("before")
    assert s.records == original
    choose("after")
    assert s.records == after and len(queued) == 1 and not errors
    assert revisions.history(revisions.ai_result(after))[0]["before"] == original
    # Reopened local trace still resolves to the original AI lineage.
    trace = folder / "local-trace"
    trace.mkdir()
    (trace / "original.png").write_bytes((dest / "original.png").read_bytes())
    write(trace / "job.json", {
        "kind": "trace", "input_id": "old-pose", "provenance": {"source_record": after[0]},
    })
    write(trace / "status.json", {"status": "complete", "png": "original.png"})
    assert revisions.ai_result(revisions.result_records(trace))["job"]["mode"] == "refine"
    # Same PNG target with a different photo is a late result; retain the selected version.
    revisions.select_records(s, original)
    s.photo_identity = lambda: "a-different-photo"
    s.add_record(Path(original[0]["path"]), "Selected PNG", folder, "other-pose")
    current = [dict(r) for r in s.records]
    s.finished(dest, status)
    assert s.records == current and "earlier settings" in s.task_note.text()
    s.finished(dest, {"status": "rejected_no_auto_retry"})
    assert s.records == current
    s.grab().save(str(folder / "studio-refinement.png"))
    write(folder / "checks.json", {
        "actual_qt": True, "simulated_backend": True, "api_requests": 0,
        "guided_and_manual_prompt": True, "no_3d_required": True,
        "versions_restorable": True, "late_result_does_not_replace": True,
    })
    s.close()
    w.close()
    app.processEvents()


if __name__ == "__main__":
    exercise(Path(sys.argv[1]))
