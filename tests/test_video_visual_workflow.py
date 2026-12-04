"""Visual workflow contracts. Synthetic images/poses are not AI or MANO acceptance."""

from pathlib import Path

import pytest

from scripts.demo_d01.common import read, sha, write
from tests.test_video_assets import make_synthetic_package
from tests.test_video_assets import source_video as source_video
from tests.test_video_guidance import editor as editor


@pytest.fixture
def dialog(qtbot, editor, monkeypatch, tmp_path):
    from scripts.demo_d01.video_pipeline.dialog import VideoDialog

    monkeypatch.setattr(
        "scripts.demo_d01.video_pipeline.dialog.config",
        lambda: {"output_root": str(tmp_path / "output")},
    )
    view = VideoDialog(editor)
    qtbot.addWidget(view)
    view.show()
    yield view
    view.visual.player.media.stop()
    view.close()


def test_default_screen_is_visual_with_five_keys_and_no_manual_panel(dialog):
    assert not dialog.advanced.isVisible()
    assert dialog.visual.isVisible()
    assert dialog.visual.grid.count() == 5
    assert dialog.visual.tiers[5].isChecked()
    assert set(dialog.visual.tiers) == {5, 10, 15}
    assert dialog.visual.player.stack.currentWidget() is dialog.visual.player.empty
    assert dialog.visual.player.media.source().isEmpty()
    assert not dialog.visual.player.dark_svg.isEnabled()
    dialog.advanced_button.click()
    assert dialog.advanced.isVisible() and not dialog.visual.isVisible()
    dialog.advanced_button.click()
    assert dialog.visual.isVisible() and not dialog.advanced.isVisible()


def test_choose_video_automatically_prepares_five_after_import(
    dialog, source_video, monkeypatch, tmp_path, qtbot
):
    from scripts.demo_d01.video_pipeline.video import import_video

    session = tmp_path / "session"
    data = import_video(source_video, session, "dynamic")
    calls = []
    monkeypatch.setattr(
        "PySide6.QtWidgets.QFileDialog.getOpenFileName", lambda *a, **k: (str(source_video), "")
    )
    monkeypatch.setattr(dialog, "start", lambda action, **args: calls.append((action, args)))
    dialog.visual.create.click()
    assert calls[0][0] == "import"
    dialog.job_finished(
        tmp_path, {"status": "complete", "session": str(session), "video": data["video"]}
    )
    qtbot.waitUntil(lambda: len(calls) == 2)
    assert calls[1][0] == "automatic-prepare"
    assert calls[1][1]["key_count"] == 5
    assert calls[1][1]["settings"]["diagnostic"] is False


def test_upgrade_keeps_existing_images_and_passes_only_the_higher_total(
    dialog, source_video, monkeypatch, tmp_path, qapp
):
    package = make_synthetic_package(source_video, tmp_path, monkeypatch, "dynamic")
    old = read(package / "manifest.json")
    hashes = [sha(package / k["ai"]) for k in old["keys"]]
    dialog.load_package(package)
    dialog.session = tmp_path / "session"
    dialog.session_frames = 33
    calls, prompts = [], []
    monkeypatch.setattr(dialog, "start", lambda action, **args: calls.append((action, args)))
    monkeypatch.setattr("scripts.demo_d01.video_pipeline.usage.confirm_upgrade",
                        lambda parent, total, reusable: prompts.append((total, reusable)) or True)
    dialog.visual.sync()
    for count in (10, 15):
        dialog.visual.tiers[count].click()
        assert calls[-1][0] == "automatic-prepare"
        assert calls[-1][1]["key_count"] == count
        assert calls[-1][1]["reuse_package"] == str(package)
    assert prompts == [(10, len(old["keys"])), (15, len(old["keys"]))]
    assert [sha(package / k["ai"]) for k in old["keys"]] == hashes


def test_loading_indicators_do_not_hide_already_available_illustrations(
    dialog, source_video, monkeypatch, tmp_path, qapp
):
    from scripts.demo_d01.loading import LoadingView

    package = make_synthetic_package(source_video, tmp_path, monkeypatch, "dynamic")
    data = read(package / "manifest.json")
    data["keys"][1].pop("ai")
    write(package / "manifest.json", data)
    dialog.load_package(package)
    directory = tmp_path / "running"
    write(directory / "status.json", {"status": "running", "phase": "references"})
    monkeypatch.setattr(dialog.jobs, "directory", directory)
    monkeypatch.setattr(dialog.jobs, "process", object())
    dialog.visual.sync()
    assert not dialog.visual.gallery.findChildren(LoadingView)  # Completed models stay visible.
    assert dialog.visual.player.stack.currentWidget() is dialog.visual.player.loading
    assert dialog.visual.data["keys"][0]["ai"]
    monkeypatch.setattr(dialog.jobs, "process", None)
    dialog.visual.sync()
    assert dialog.visual.player.stack.currentWidget() is dialog.visual.player.empty


def test_lower_tier_without_a_saved_version_never_renders_the_higher_total(
    dialog, monkeypatch, tmp_path
):
    dialog.package = tmp_path / "saved-fifteen"
    monkeypatch.setattr(
        "scripts.demo_d01.video_pipeline.dialog.load_package",
        lambda _: {
            "settings": {"mode": "dynamic", "key_count": 15},
            "keys": [{"frame": i} for i in range(15)],
        },
    )
    monkeypatch.setattr(dialog, "start", lambda *a, **k: pytest.fail("Wrong tier rendered"))
    dialog.request_count(10)
    assert dialog.target_keys.currentData() == 15
    assert "No generation started" in dialog.note.text()


def test_generated_mp4_plays_inside_the_window_without_a_system_player(
    dialog, source_video, monkeypatch, tmp_path, qapp, qtbot
):
    from scripts.demo_d01.video_pipeline.render import render_package

    package = make_synthetic_package(source_video, tmp_path, monkeypatch, "dynamic")
    result = tmp_path / "result"
    render_package(package, result, None, interpolation="hold")
    monkeypatch.setattr(
        "PySide6.QtGui.QDesktopServices.openUrl",
        lambda *a: pytest.fail("Playback must remain inside the app"),
    )
    dialog.load_package(package)
    dialog.job_finished(tmp_path, {"status": "complete", "result": str(result)})
    assert dialog.visual.player.result == result
    qtbot.waitUntil(lambda: dialog.visual.player.media.position() > 0, timeout=15000)
    qtbot.waitUntil(lambda: not dialog.visual.player.video.pixmap().isNull(), timeout=15000)
    assert dialog.visual.player.video.pixmap().toImage().pixelColor(0, 0).red() > 200
    assert dialog.visual.player.media.error() == dialog.visual.player.media.Error.NoError
    assert dialog.result_history.count() == 1
    player = dialog.visual.player
    player.media.pause()
    hashes = {p: sha(p) for p in result.rglob("*") if p.is_file()}
    monkeypatch.setattr(dialog, "start", lambda *a, **k: pytest.fail("Preview started a job"))
    assert player.dark_svg.isEnabled()
    player.dark_svg.click()
    player.media.setPosition(0)
    qtbot.waitUntil(lambda: player.svg_index == 0)
    assert player.stack.currentWidget() is player.svg_view
    from PySide6.QtCore import Qt

    assert player.svg_view.renderer().aspectRatioMode() == Qt.AspectRatioMode.KeepAspectRatio
    first = player.svg_view.grab().toImage()
    assert first.pixelColor(0, 0).name() == "#20252b"
    assert any(first.pixelColor(x, y).red() > 200
               for y in range(0, first.height(), 4) for x in range(0, first.width(), 4))
    player.media.setPosition(round(player.svg_times[-1] * 1000))
    qtbot.waitUntil(lambda: player.svg_index == len(player.svg_records) - 1)
    assert player.svg_view.grab().toImage() != first
    player.set_busy(True)
    assert player.stack.currentWidget() is player.loading and not player.dark_svg.isEnabled()
    player.set_busy(False)
    assert player.stack.currentWidget() is player.svg_view and player.dark_svg.isEnabled()
    player.dark_svg.click()
    assert player.stack.currentWidget() is player.video
    assert {p: sha(p) for p in hashes} == hashes
    player.clear()
    assert not player.dark_svg.isEnabled() and not player.dark_svg.isChecked()


def test_automatic_surface_findings_do_not_block_model_preparation(
    source_video, monkeypatch, tmp_path
):
    import numpy as np
    from scripts.demo_d01.video_pipeline import automatic
    from scripts.demo_d01.video_pipeline.config import Settings
    from scripts.demo_d01.video_pipeline.video import import_video

    session = tmp_path / "session"
    data = import_video(source_video, session, "dynamic")
    monkeypatch.setattr(automatic, "config", lambda: {"resource_root": str(tmp_path)})
    monkeypatch.setattr(automatic, "suggest_keys", lambda *a: {
        "suggestions": [{"source_frame": 0, "time_s": 0}, {"source_frame": 1, "time_s": .25}],
    })
    preview = tmp_path / "preview"
    write(preview / "status.json", {"status": "complete", "geometry_accepted": False})
    monkeypatch.setattr(automatic, "fit_frame", lambda *a, **k: preview)
    saved = []
    def save(session, frame, folder):
        saved.append((frame, folder))
        data["keys"].append({"directory": "key-0", "source_frame": frame["source_frame"]})
        write(session / "session.json", data)
        np.savez(session / "key-0/meshes.npz", vertices_right=np.array([[0, 0, 0], [1, 1, 1]]))
        return data
    (session / "key-0").mkdir()
    monkeypatch.setattr(automatic, "save_key", save)
    settings = []
    def prepare(*a, **kwargs):
        settings.append(kwargs["settings"])
        return {"reused_ai_keys": 0}
    monkeypatch.setattr(automatic, "prepare_package", prepare)
    result = automatic.prepare_automatic(
        {"session": str(session), "settings": Settings().to_dict()}, tmp_path / "job"
    )
    assert result["automatic_prepared"] and len(saved) == 2
    assert settings[0].diagnostic is True
    assert read(preview / "status.json")["geometry_accepted"] is False
    assert sha(source_video) == data["video"]["sha256"]


def test_failed_mano_still_stops_before_saving_or_ai(source_video, monkeypatch, tmp_path):
    from scripts.demo_d01.video_pipeline import automatic
    from scripts.demo_d01.video_pipeline.video import import_video

    session = tmp_path / "session"
    import_video(source_video, session, "dynamic")
    monkeypatch.setattr(automatic, "config", lambda: {"resource_root": str(tmp_path)})
    monkeypatch.setattr(automatic, "suggest_keys", lambda *a: {
        "suggestions": [{"source_frame": 0, "time_s": 0}],
    })
    preview = tmp_path / "failed"
    write(preview / "status.json", {"status": "adjustment_rejected"})
    monkeypatch.setattr(automatic, "fit_frame", lambda *a, **k: preview)
    monkeypatch.setattr(automatic, "save_key", lambda *a: pytest.fail("Incomplete model saved"))
    result = automatic.prepare_automatic({"session": str(session)}, tmp_path / "job")
    assert result["status"] == "failed"
    assert "No AI request sent" in result["message"]
    assert read(session / "session.json")["keys"] == []


@pytest.mark.parametrize("count", [10, 15])
def test_tier_click_cancel_keeps_selection_and_starts_no_preparation(
    dialog, monkeypatch, tmp_path, count
):
    dialog.session = tmp_path / "session"
    dialog.session_frames = 33
    dialog.visual.sync()
    calls, prompts = [], []
    monkeypatch.setattr(dialog, "start", lambda *a, **k: calls.append((a, k)))
    monkeypatch.setattr("scripts.demo_d01.video_pipeline.usage.confirm_upgrade",
                        lambda parent, total, reusable: prompts.append((total, reusable)) or False,
                        raising=False)
    dialog.visual.tiers[count].click()
    assert prompts == [(count, 0)]
    assert not calls
    assert dialog.target_keys.currentData() == 5
    assert dialog.visual.tiers[5].isChecked()
    assert not dialog.jobs.busy


@pytest.mark.parametrize("accepted", [False, True])
def test_upgrade_modal_requires_explicit_confirmation(qapp, accepted):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QDialogButtonBox, QLabel, QPushButton
    from scripts.demo_d01.video_pipeline.usage import confirm_upgrade

    def respond():
        modal = qapp.activeModalWidget()
        assert modal.objectName() == "keyframeUpgradeConfirmation"
        text = modal.findChild(QLabel, "keyframeUpgradeSummary").text()
        assert "Target: 10" in text and "Reusable images: up to 5" in text
        assert "Additional images: 5" in text and "5 image-generation requests" in text
        if accepted:
            modal.findChild(QPushButton, "confirmKeyframeUpgrade").click()
        else:
            buttons = modal.findChild(QDialogButtonBox)
            assert buttons.button(QDialogButtonBox.StandardButton.Cancel).isDefault()
            buttons.rejected.emit()

    QTimer.singleShot(0, respond)
    assert confirm_upgrade(None, 10, 5) is accepted


def test_complete_cached_tier_switch_needs_no_extra_ai_prompt(
    dialog, source_video, tmp_path, monkeypatch, qapp
):
    package = make_synthetic_package(source_video, tmp_path, monkeypatch, "dynamic")
    dialog.load_package(package)
    monkeypatch.setattr("scripts.demo_d01.video_pipeline.dialog.load_package",
                        lambda _: {"keys": [{"ai": "saved.png"}] * 10})
    monkeypatch.setattr(dialog.library, "package_for", lambda *a: package)
    monkeypatch.setattr("scripts.demo_d01.video_pipeline.usage.confirm_upgrade",
                        lambda *a: pytest.fail("Cached images must not require AI approval"))
    requests = []
    monkeypatch.setattr(dialog, "request_count", requests.append)
    dialog.request_tier(10)
    assert requests == [10]


@pytest.mark.parametrize("target,existing", [(10, 5), (15, 10), (15, 5)])
def test_upgrade_notice_counts_existing_images_without_starting_ai(
    dialog, monkeypatch, tmp_path, target, existing
):
    dialog.session = tmp_path / "session"
    dialog.session_frames = 33
    dialog.reuse_package = tmp_path / "existing-images"
    monkeypatch.setattr("scripts.demo_d01.video_pipeline.dialog.load_package",
                        lambda _: {"keys": [{"ai": "saved.png"}] * existing})
    monkeypatch.setattr(dialog.library, "package_for", lambda *a: None)
    monkeypatch.setattr(dialog.library, "best_package", lambda seed, count: seed)
    prompts, requests = [], []
    monkeypatch.setattr("scripts.demo_d01.video_pipeline.usage.confirm_upgrade",
                        lambda parent, total, reusable: prompts.append((total, reusable)) or True)
    monkeypatch.setattr(dialog, "request_count", requests.append)
    monkeypatch.setattr(dialog, "start", lambda *a, **k: pytest.fail("Prompt ran a worker"))
    dialog.request_tier(target)
    assert prompts == [(target, existing)]
    assert requests == [target]


def test_partial_session_shows_models_separately_from_ai_and_can_continue(
    dialog, source_video, tmp_path, monkeypatch
):
    from PySide6.QtWidgets import QLabel, QPushButton
    from scripts.demo_d01.video_pipeline.video import import_video

    session = tmp_path / "partial-session"
    data = import_video(source_video, session, "dynamic")
    data["keys"] = [{"source_frame": i, "time_s": i * .25, "sha256": "test",
                     "directory": f"key-{i}"} for i in range(2)]
    write(session / "session.json", data)
    dialog.restore_session(session)
    calls = []
    monkeypatch.setattr(dialog, "start", lambda action, **args: calls.append((action, args)))
    dialog.visual.sync()
    assert dialog.visual.continue_button.isVisible()
    assert "2/4" in dialog.visual.allowance.text()  # Four source frames in this fixture.
    assert "0/4" in dialog.visual.allowance.text()
    assert "2 remaining 3D models" in dialog.visual.continue_button.text()
    assert any("AI PNG not generated" in label.text()
               for label in dialog.visual.gallery.findChildren(QLabel))
    assert not any("PNG pending" in button.text()
                   for button in dialog.visual.gallery.findChildren(QPushButton))
    dialog.visual.continue_button.click()
    assert len(calls) == 1 and calls[0][0] == "automatic-prepare"
    assert calls[0][1]["key_count"] == 5
    assert read(session / "session.json")["keys"] == data["keys"]


def test_prepared_missing_png_continue_opens_usage_confirmation_only(
    dialog, source_video, tmp_path, monkeypatch
):
    from scripts.demo_d01.video_pipeline.config import save_package

    package = make_synthetic_package(
        source_video, tmp_path, monkeypatch, "dynamic", key_times=[0, .25, .5, .75]
    )
    data = read(package / "manifest.json")
    for key in data["keys"]:
        key.pop("ai")
        key.pop("ai_sha256")
    save_package(package, data)
    dialog.load_package(package)
    calls = []
    monkeypatch.setattr(dialog, "start", lambda *a, **k: pytest.fail("Unexpected job"))
    monkeypatch.setattr(dialog, "confirm_missing_images", lambda: calls.append("confirm"))
    dialog.visual.sync()
    assert "Generate 4 AI illustrations (PNG)" in dialog.visual.continue_button.text()
    dialog.visual.continue_button.click()
    assert calls == ["confirm"]
    assert all(not k.get("ai") for k in read(package / "manifest.json")["keys"])


def test_continue_busy_button_is_disabled_and_starts_no_duplicate_job(dialog, monkeypatch, tmp_path):
    dialog.session = Path("/not-read-during-busy")
    dialog.jobs.directory = tmp_path / "running"
    write(dialog.jobs.directory / "status.json", {"status": "running", "phase": "mano"})
    monkeypatch.setattr(dialog.jobs, "process", object())
    monkeypatch.setattr(dialog, "start", lambda *a, **k: pytest.fail("Duplicate job"))
    dialog.visual.sync()
    assert not dialog.visual.continue_button.isEnabled()
    dialog.resume_generation()
    monkeypatch.setattr(dialog.jobs, "process", None)


def test_complete_ai_keys_continue_renders_locally_without_ai_confirmation(
    dialog, source_video, tmp_path, monkeypatch
):
    package = make_synthetic_package(
        source_video, tmp_path, monkeypatch, "dynamic", key_times=[0, .25, .5, .75]
    )
    dialog.load_package(package)
    calls = []
    monkeypatch.setattr(dialog, "start", lambda action, **args: calls.append((action, args)))
    monkeypatch.setattr(dialog, "confirm_missing_images", lambda: pytest.fail("No AI needed"))
    dialog.visual.sync()
    assert "Create SVG animation and MP4" in dialog.visual.continue_button.text()
    dialog.visual.continue_button.click()
    assert calls == [("render", {"package": str(package), "interpolation": "hold"})]
