"""Real Qt/ledger/export checks with simulated API responses; no live API key is used."""

import io
import shutil
from pathlib import Path

import pytest
from fingerspelling_asset_generator.resources import ApplicationResources
from PIL import Image, ImageDraw

from scripts.demo_d01.app import DemoWindow
from scripts.demo_d01.common import ROOT
from tests.test_g01b import Fake, Response
from tests.test_video_assets import make_synthetic_package
from tests.test_video_assets import source_video as source_video


@pytest.fixture
def editor(qtbot, tmp_path, monkeypatch):
    # Match desktop startup: load the Qt/VTK editor before offscreen mesh rendering.
    monkeypatch.setattr("scripts.demo_d01.video_pipeline.dialog.config",
                        lambda: {"output_root": str(tmp_path / "output")})
    resources = ApplicationResources(
        ROOT, tmp_path / "unused-hand.task", tmp_path / "unused-pose.task",
        ROOT / "schemas/schema3.0",
    )
    window = DemoWindow(resources=resources, output_root=tmp_path / "observations")
    qtbot.addWidget(window)
    yield window
    window.close()


@pytest.fixture
def pending_package(source_video, tmp_path, monkeypatch, qapp):
    from scripts.demo_d01.common import read, write

    original = make_synthetic_package(source_video, tmp_path, monkeypatch, "dynamic")
    package = tmp_path / "pending"
    shutil.copytree(original, package)
    data = read(package / "manifest.json")
    for key in data["keys"]:
        (package / key["ai"]).unlink()
        for name in ("ai", "ai_sha256", "ai_provenance", "alignment"):
            key.pop(name, None)
    write(package / "manifest.json", data)
    return package


class IllustrationTransport(Fake):
    def get(self, *args, **kwargs):
        self.downloads += 1
        image = Image.new("RGB", (1024, 1024), "white")
        ImageDraw.Draw(image).line((220, 500, 550, 320, 800, 600), fill="black", width=8)
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return Response(raw=buffer.getvalue())


def batch(package, dest, transport, approval):
    from scripts.demo_d01.generation import request_config
    from scripts.demo_d01.video_pipeline.provider import generate_missing

    dest.mkdir()
    return generate_missing(
        package, dest, dest.parent / "request-ledger", approval, transport=transport,
        environ={"DASHSCOPE_API_KEY": "test-only-not-a-real-key",
                 "DASHSCOPE_REGION": request_config()["region"]},
    )


def test_budget_approval_is_required_and_bound_to_actual_pending_images(pending_package, tmp_path):
    from scripts.demo_d01.video_pipeline.pipeline import attach_image
    from scripts.demo_d01.video_pipeline.usage import approve_plan, generation_plan

    transport = IllustrationTransport()
    plan = generation_plan(pending_package)
    assert (plan["total"], plan["reusable"], plan["new_images"]) == (2, 0, 2)
    with pytest.raises(ValueError, match="not approved"):
        batch(pending_package, tmp_path / "unapproved", transport, None)
    approval = approve_plan(pending_package, plan)
    original = tmp_path / "package"
    from scripts.demo_d01.common import read

    source = read(original / "manifest.json")["keys"][0]
    attach_image(pending_package, source["frame"], original / source["ai"])
    assert generation_plan(pending_package)["new_images"] == 1
    with pytest.raises(ValueError, match="changed"):
        batch(pending_package, tmp_path / "stale", transport, approval)
    assert transport.calls == 0


def test_confirmed_batch_generates_only_missing_images_and_keeps_old_package(
    pending_package, tmp_path
):
    from scripts.demo_d01.common import read, sha
    from scripts.demo_d01.video_pipeline.pipeline import attach_image
    from scripts.demo_d01.video_pipeline.usage import approve_plan, generation_plan

    original = tmp_path / "package"
    old = read(original / "manifest.json")
    hashes = [sha(original / k["ai"]) for k in old["keys"]]
    key = old["keys"][0]
    attach_image(pending_package, key["frame"], original / key["ai"])
    plan = generation_plan(pending_package)
    assert (plan["reusable"], plan["new_images"]) == (1, 1)
    transport = IllustrationTransport()
    result = batch(
        pending_package, tmp_path / "approved", transport, approve_plan(pending_package, plan)
    )
    assert result["status"] == "complete" and transport.calls == 1
    assert generation_plan(pending_package)["new_images"] == 0
    assert [sha(original / k["ai"]) for k in old["keys"]] == hashes
    saved = read(pending_package / "manifest.json")["keys"][0]
    assert sha(pending_package / saved["ai"]) == hashes[0]


@pytest.mark.parametrize("uncertain", [False, True])
def test_batch_stops_on_quota_rejection_or_unknown_outcome_without_retry(
    pending_package, tmp_path, uncertain
):
    from scripts.demo_d01.video_pipeline.usage import approve_plan, generation_plan

    transport = IllustrationTransport(timeout=uncertain, status=403 if not uncertain else 200)
    approval = approve_plan(pending_package, generation_plan(pending_package))
    result = batch(pending_package, tmp_path / "rejected", transport, approval)
    assert result["status"] == "batch_stopped"
    assert transport.calls == 1 and len(result["results"]) == 1
    assert generation_plan(pending_package)["new_images"] == 2
    # Even a new approval cannot repost a reserved/uncertain identical payload.
    result = batch(pending_package, tmp_path / "repeat", transport, approval)
    assert result["status"] == "batch_stopped" and transport.calls == 1


def test_partially_completed_batch_keeps_downloaded_images(pending_package, tmp_path):
    from scripts.demo_d01.video_pipeline.usage import approve_plan, generation_plan

    class SecondCallRejected(IllustrationTransport):
        def post(self, *args, **kwargs):
            self.status = 200 if self.calls == 0 else 403
            return super().post(*args, **kwargs)

    transport = SecondCallRejected()
    plan = generation_plan(pending_package)
    result = batch(
        pending_package, tmp_path / "partial", transport, approve_plan(pending_package, plan)
    )
    assert result["status"] == "batch_stopped" and transport.calls == 2
    after = generation_plan(pending_package)
    assert (after["reusable"], after["new_images"]) == (1, 1)


def test_budget_modal_cancel_and_confirm_control_generation(
    qtbot, pending_package, monkeypatch, editor
):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import (
        QApplication,
        QCheckBox,
        QDialogButtonBox,
        QLabel,
        QPushButton,
    )

    from scripts.demo_d01.video_pipeline.dialog import VideoDialog

    dialog = VideoDialog(editor)
    dialog.load_package(pending_package)
    dialog.package_frames = 2  # Two-key synthetic fixture, not a real five-key asset.
    dialog.refresh()
    calls = []
    monkeypatch.setattr(dialog, "start", lambda *args, **kwargs: calls.append((args, kwargs)))
    monkeypatch.setattr("scripts.demo_d01.generation.preflight", lambda *_: None)

    def cancel():
        modal = QApplication.activeModalWidget()
        summary = modal.findChild(QLabel, "aiBudgetSummary").text()
        assert "Reusable images (verified): 0" in summary and "New images: 2" in summary
        assert not modal.findChild(QPushButton, "confirmBatchGenerate").isEnabled()
        modal.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Cancel).click()

    QTimer.singleShot(0, cancel)
    dialog.confirm_missing_images()
    assert calls == [] and "No AI request" in dialog.note.text()

    def confirm():
        modal = QApplication.activeModalWidget()
        modal.findChild(QCheckBox, "confirmBatchQuota").setChecked(True)
        modal.findChild(QPushButton, "confirmBatchGenerate").click()

    QTimer.singleShot(0, confirm)
    dialog.confirm_missing_images()
    assert len(calls) == 1 and calls[0][0] == ("generate-missing",)
    assert calls[0][1]["approval"]["plan"]["new_images"] == 2
    dialog.close()


def test_completed_result_embeds_preview_and_upgrade_keeps_old_version(
    qtbot, source_video, tmp_path, monkeypatch, qapp, editor
):
    from scripts.demo_d01.video_pipeline.dialog import VideoDialog
    from scripts.demo_d01.video_pipeline.render import render_package

    package = make_synthetic_package(source_video, tmp_path, monkeypatch, "dynamic")
    result = tmp_path / "result"
    render_package(package, result, None, interpolation="hold")
    dialog = VideoDialog(editor)
    dialog.load_package(package)
    calls = []
    monkeypatch.setattr(dialog, "start", lambda *a, **kw: calls.append((a, kw)))
    dialog.job_finished(tmp_path, {"status": "complete", "result": str(result)})
    assert dialog.visual.player.result == result
    assert dialog.visual.player.media.source().toLocalFile().endswith(".mp4")
    dialog.request_count(10)
    assert dialog.target_keys.currentData() == 10
    assert calls[0][0] == ("automatic-prepare",)
    assert calls[0][1]["reuse_package"] == str(package)
    assert dialog.result_history.count() == 1 and dialog.result == result
    assert (result / "manifest.json").is_file() and (result / "frame-checks.json").is_file()
    second = tmp_path / "second-result"
    shutil.copytree(result, second)
    dialog.job_finished(tmp_path, {"status": "complete", "result": str(second)})
    assert dialog.result_history.count() == 2 and dialog.result == second
    dialog.result_history.setCurrentIndex(0)
    assert dialog.result == result and dialog.visual.player.result == result
    assert (second / "manifest.json").is_file()
    dialog.visual.player.media.stop()
    dialog.close()


def test_batch_completion_exports_but_failure_does_not_auto_continue(
    qtbot, pending_package, monkeypatch, editor
):
    from scripts.demo_d01.video_pipeline.dialog import VideoDialog

    dialog = VideoDialog(editor)
    calls = []
    monkeypatch.setattr(dialog, "start", lambda *args, **kwargs: calls.append((args, kwargs)))
    def ready_package(path):
        dialog.package = Path(path)
        dialog.render.setEnabled(True)

    monkeypatch.setattr(dialog, "load_package", ready_package)
    for status in ("batch_stopped", "complete"):
        dialog.job_finished(Path(), {
            "status": status, "package": str(pending_package), "batch_generation": True,
        })
        if status == "batch_stopped":
            assert calls == []
    assert calls[0][0] == ("render",)
    dialog.close()
