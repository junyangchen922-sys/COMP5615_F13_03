"""Task progress UI uses real worker phases; no live AI or MANO inference."""

import pytest
from scripts.demo_d01.common import write
from tests.test_video_visual_workflow import dialog as dialog
from tests.test_video_guidance import editor as editor
from tests.test_video_assets import source_video as source_video


@pytest.mark.parametrize("phase,title", [
    ("skeleton", "Extracting 3D skeleton"),
    ("mano", "Fitting MANO 3D model"),
    ("validating", "Checking model geometry"),
    ("collision_refining", "Resolving local collisions"),
    ("ai_waiting", "Waiting for AI response"),
    ("vectorizing", "Tracing AI image to SVG"),
    ("interpolating", "Interpolating motion frames"),
    ("svg_animation", "Composing SVG animation"),
    ("encoding", "Encoding MP4 video"),
    ("verifying", "Validating exported video"),
])
def test_loading_names_the_current_worker_stage(dialog, tmp_path, monkeypatch, phase, title):
    directory = tmp_path / "running"
    write(directory / "status.json", {"status": "running", "phase": phase,
          "key_number": 2, "target_keys": 5, "source_time_s": 0.16})
    monkeypatch.setattr(dialog.jobs, "directory", directory)
    monkeypatch.setattr(dialog.jobs, "process", object())
    dialog.visual.sync()
    assert title in dialog.visual.player.loading.title
    assert "2 / 5" in dialog.visual.player.loading.detail
    assert "0.160s" in dialog.visual.status.text()
    assert "Elapsed" in dialog.visual.status.text()
    monkeypatch.setattr(dialog.jobs, "process", None)


def test_mano_review_is_a_visible_stopped_state_not_a_loading_spinner(
    dialog, tmp_path, monkeypatch
):
    directory = tmp_path / "blocked"
    message = "MANO needs review at 0.160s. No AI request sent; previous images and videos are kept."
    write(directory / "status.json", {"status": "review_required", "message": message,
          "blocked_frame": {"time_s": 0.16}})
    monkeypatch.setattr(dialog.jobs, "directory", directory)
    dialog.note.setText(message)
    dialog.visual.sync()
    assert "Stopped" in dialog.visual.status.text()
    assert "No AI request sent" in dialog.visual.player.empty.text()
    assert dialog.visual.player.stack.currentWidget() is dialog.visual.player.empty
    assert not dialog.visual.player.loading.isVisible()
    assert not dialog.jobs.busy


def test_active_batch_image_reports_vectorizing_instead_of_waiting_for_ai(
    dialog, tmp_path, monkeypatch
):
    directory = tmp_path / "batch"
    write(directory / "status.json", {"status": "running", "phase": "ai_preparing",
          "key_number": 2, "target_keys": 5, "active_image_directory": "image-0004"})
    write(directory / "image-0004/status.json", {"status": "running", "phase": "vectorizing"})
    monkeypatch.setattr(dialog.jobs, "directory", directory)
    monkeypatch.setattr(dialog.jobs, "process", object())
    dialog.visual.sync()
    assert "Tracing AI image to SVG" in dialog.visual.player.loading.title
    monkeypatch.setattr(dialog.jobs, "process", None)


def test_elapsed_timer_updates_without_claiming_a_percentage_or_eta(
    dialog, tmp_path, monkeypatch
):
    clock = [10.0]
    monkeypatch.setattr("scripts.demo_d01.video_pipeline.visual.time.monotonic", lambda: clock[0])
    directory = tmp_path / "timer"
    write(directory / "status.json", {"status": "running", "phase": "mano", "key_number": 1})
    monkeypatch.setattr(dialog.jobs, "directory", directory)
    monkeypatch.setattr(dialog.jobs, "process", object())
    dialog.visual.sync()
    clock[0] += 42
    dialog.visual.sync()
    assert "Elapsed 42s" in dialog.visual.status.text()
    assert "stage 42s" in dialog.visual.status.text()
    write(directory / "status.json", {"status": "running", "phase": "validating", "key_number": 1})
    dialog.visual.sync()
    assert "Elapsed 42s" in dialog.visual.status.text()
    assert "stage 0s" in dialog.visual.status.text()
    assert "%" not in dialog.visual.status.text()
    monkeypatch.setattr(dialog.jobs, "process", None)


def test_frame_fitting_forwards_skeleton_and_mano_stage_events(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from PIL import Image
    from scripts.demo_d01.video_pipeline.automatic import fit_frame
    from scripts.demo_d01.common import sha

    photo = tmp_path / "photo.png"
    Image.new("RGB", (128, 128), "white").save(photo)
    monkeypatch.setattr("scripts.demo_d01.video_pipeline.automatic.config",
                        lambda: {"resource_root": str(tmp_path)})
    monkeypatch.setattr("scripts.demo_d01.inference.isolated_process",
                        lambda request: SimpleNamespace(sample_id="sample", skeleton=object()))
    monkeypatch.setattr("cv_experiment.schema3.documents_from_skeleton",
                        lambda skeleton: SimpleNamespace(body={}, left_hand={}, right_hand={}))
    def preview(dest, job, skeleton, *, progress):
        progress({"phase": "mano"})
        progress({"phase": "validating"})
        return {"status": "complete", "geometry_accepted": False}
    monkeypatch.setattr("scripts.demo_d01.mano_bridge.preview", preview)
    events = []
    fit_frame({"path": str(photo), "sha256": sha(photo)}, tmp_path / "job", "ASL", "B",
              progress=events.append)
    assert [e["phase"] for e in events] == ["skeleton", "mano", "validating"]
