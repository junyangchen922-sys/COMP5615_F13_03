"""Live card identity, private credentials and visible generation feedback; no live AI."""

from pathlib import Path

from PySide6.QtWidgets import QLabel, QMessageBox, QToolButton

from scripts.demo_d01.common import read, sha, write
from scripts.demo_d01.loading import LoadingView
from tests.test_video_visual_workflow import dialog as dialog
from tests.test_video_guidance import editor as editor
from tests.test_video_assets import source_video as source_video, make_synthetic_package


def test_completed_models_stay_ready_and_only_source_matched_card_spins(
    dialog, source_video, tmp_path, monkeypatch
):
    from scripts.demo_d01.video_pipeline.video import import_video

    session = tmp_path / "session"
    data = import_video(source_video, session, "dynamic")
    def model(i):
        return {"source_frame": i, "time_s": i * .25, "sha256": "fixture",
                "directory": f"key-{i}"}
    data["keys"] = [model(0), model(1)]
    write(session / "session.json", data)
    write(session / "motion-suggestions.json", {
        "source_video_sha256": data["video"]["sha256"], "requested_key_count": 5,
        "planned_source_frames": [0, 1, 2, 3],
    })
    dialog.restore_session(session)
    job = tmp_path / "running"
    write(job / "status.json", {"status": "running", "phase": "mano",
          "key_number": 1, "target_keys": 2, "source_time_s": .5})
    monkeypatch.setattr(dialog.jobs, "directory", job)
    monkeypatch.setattr(dialog.jobs, "process", object())
    dialog.visual.sync()
    cards = [dialog.visual.grid.itemAt(i).widget() for i in range(4)]
    for card in cards[:2]:
        assert not card.findChildren(LoadingView)
        assert any("3D ready" in label.text() for label in card.findChildren(QLabel))
        assert not any(label.text() == "Queued" for label in card.findChildren(QLabel))
    spinner = dialog.visual.gallery.findChildren(LoadingView)
    assert len(spinner) == 1 and spinner[0].property("keyIndex") == 2
    assert any(label.text() == "Queued" for label in cards[3].findChildren(QLabel))
    data["keys"].append(model(2))
    write(session / "session.json", data)
    write(job / "status.json", {"status": "running", "phase": "collision_refining",
          "key_number": 2, "target_keys": 2, "source_time_s": .75})
    dialog.visual.sync()
    card = dialog.visual.grid.itemAt(2).widget()
    assert not card.findChildren(LoadingView)
    assert any("3D ready" in label.text() for label in card.findChildren(QLabel))
    assert dialog.visual.grid.itemAt(3).widget().findChild(LoadingView).property("keyIndex") == 3
    monkeypatch.setattr(dialog.jobs, "process", None)


def test_completed_ai_png_remains_visible_while_next_image_is_generating(
    dialog, source_video, tmp_path, monkeypatch
):
    package = make_synthetic_package(source_video, tmp_path, monkeypatch, "dynamic")
    data = read(package / "manifest.json")
    data["keys"][1].pop("ai")
    data["keys"][1].pop("ai_sha256")
    write(package / "manifest.json", data)
    first_hash = sha(package / data["keys"][0]["ai"])
    dialog.load_package(package)
    job = tmp_path / "running"
    write(job / "status.json", {"status": "running", "phase": "ai_waiting",
          "key_number": 2, "target_keys": 2, "source_time_s": .5})
    monkeypatch.setattr(dialog.jobs, "directory", job)
    monkeypatch.setattr(dialog.jobs, "process", object())
    dialog.visual.sync()
    first = dialog.visual.grid.itemAt(0).widget()
    assert first.findChild(QToolButton) is not None
    assert any(label.text() == "AI PNG ready" for label in first.findChildren(QLabel))
    assert not first.findChildren(LoadingView)
    active = dialog.visual.grid.itemAt(1).widget()
    assert active.findChild(LoadingView).property("keyIndex") == 1
    assert "Waiting for AI response" in dialog.visual.player.loading.title
    assert sha(package / data["keys"][0]["ai"]) == first_hash
    monkeypatch.setattr(dialog.jobs, "process", None)


def test_missing_credentials_show_error_popup_and_banner_before_approval(
    dialog, source_video, tmp_path, monkeypatch
):
    package = make_synthetic_package(source_video, tmp_path, monkeypatch, "dynamic")
    data = read(package / "manifest.json")
    for key in data["keys"]:
        key.pop("ai")
        key.pop("ai_sha256")
    write(package / "manifest.json", data)
    dialog.load_package(package)
    dialog.package_frames = 2
    dialog.refresh()
    def fail(*_):
        raise ValueError("Missing local DASHSCOPE_API_KEY; no network request made")
    monkeypatch.setattr("scripts.demo_d01.generation.preflight", fail)
    monkeypatch.setattr("scripts.demo_d01.video_pipeline.usage.confirm_generation",
                        lambda *a: (_ for _ in ()).throw(AssertionError("Approval should not open")))
    monkeypatch.setattr(dialog, "start", lambda *a, **k: (_ for _ in ()).throw(AssertionError("No job")))
    dialog.confirm_missing_images()
    alert = dialog.findChild(QMessageBox, "videoGenerationError")
    assert alert is not None and alert.isVisible()
    assert "DASHSCOPE_API_KEY" in alert.text()
    assert "DASHSCOPE_API_KEY" in dialog.visual.status.text()
    assert "#fde8e8" in dialog.visual.status.styleSheet()
    assert not dialog.jobs.busy
    alert.close()


def test_starting_approved_batch_immediately_shows_progress_and_blocks_duplicates(
    dialog, tmp_path, monkeypatch
):
    dialog.root = tmp_path / "jobs"
    calls = []
    def start(folder):
        calls.append(folder)
        dialog.jobs.directory = folder
        dialog.jobs.process = object()
        return True
    monkeypatch.setattr(dialog.jobs, "start", start)
    approval = {"plan": {"total": 5, "new_images": 5}}
    dialog.start("generate-missing", package="fixture", approval=approval)
    assert "Preparing approved AI request" in dialog.visual.player.loading.title
    assert dialog.visual.player.stack.currentWidget() is dialog.visual.player.loading
    assert not dialog.visual.continue_button.isEnabled()
    dialog.start("generate-missing", package="fixture", approval=approval)
    assert len(calls) == 1
    dialog.jobs.process = None


def test_private_key_file_loaded_without_overriding_existing_environment(tmp_path, monkeypatch):
    from scripts.demo_d01 import generation

    key_file = tmp_path / "private-key"
    key_file.write_text("test-private-key")
    key_file.chmod(0o600)
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    monkeypatch.delenv("DASHCOPE_API_KEY", raising=False)
    monkeypatch.setattr(generation, "config", lambda: {"dashscope_api_key_file": str(key_file)})
    assert generation.environment()["DASHSCOPE_API_KEY"] == "test-private-key"
    monkeypatch.setenv("DASHSCOPE_API_KEY", "test-environment-priority")
    assert generation.environment()["DASHSCOPE_API_KEY"] == "test-environment-priority"
