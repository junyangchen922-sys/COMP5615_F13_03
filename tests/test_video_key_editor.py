"""Key-editor navigation and immutable drafts. Planar fixtures are not MANO acceptance."""

from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtWidgets import QMessageBox, QToolButton

from scripts.demo_d01.common import read, sha, write
from scripts.demo_d01.video_pipeline import key_revisions as saved
from tests.test_video_assets import make_synthetic_package
from tests.test_video_assets import source_video as source_video
from tests.test_video_guidance import editor as editor


@pytest.fixture
def package(source_video, tmp_path, monkeypatch, qapp):
    from cv_experiment.schema3 import DataStatus, default_sign_skeleton

    path = make_synthetic_package(source_video, tmp_path, monkeypatch, "dynamic")
    skeleton = default_sign_skeleton("ASL", "J")
    skeleton = replace(
        skeleton, right_hand=replace(skeleton.right_hand, data_status=DataStatus.DETECTED)
    )
    targets = {
        side: [list(asdict(p).values()) for p in getattr(skeleton, side + "_hand").landmarks]
        for side in ("left", "right")
    }
    state = {
        "schema": "demo-mano-edit-v1",
        "synthetic_test_fixture": True,
        "scene_convention": "schema3-signer-right-up-away",
        "asset_sha256": "synthetic-test-fixture-not-MANO",
        "fit_contract": "frozen-editor-xyz-v2",
        "editor_targets": targets,
        "rejection_reasons": [],
        "hands": [
            {
                "side": "right",
                "betas": [0.0] * 10,
                "global_orient": np.eye(3)[None].tolist(),
                "hand_pose": np.repeat(np.eye(3)[None], 15, axis=0).tolist(),
                "scene_points": targets["right"],
            }
        ],
    }
    data = read(path / "manifest.json")
    for key in data["keys"]:
        folder = path / key["directory"]
        write(folder / "native-state.json", state)
        saved.write_targets(folder / "targets", skeleton)
    for p in path.rglob("*"):
        if p.is_file() and p.name != "manifest.json" and p.suffix != ".png":
            data["files"][p.relative_to(path).as_posix()] = sha(p)
    write(path / "manifest.json", data)
    return path


@pytest.fixture
def editing(editor, package, qtbot, monkeypatch):
    from scripts.demo_d01.video_pipeline.dialog import VideoDialog

    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Discard)
    dialog = VideoDialog(editor)
    qtbot.addWidget(dialog)
    dialog.load_package(package)
    dialog.show()
    monkeypatch.setattr(editor, "_processor", lambda *a, **k: pytest.fail("Browsing ran detection"))
    monkeypatch.setattr(dialog, "start", lambda *a, **k: pytest.fail("Browsing ran a video job"))
    first = read(package / "manifest.json")["keys"][0]["frame"]
    dialog.visual.findChild(QToolButton, f"editKey{first}").click()
    panel = editor.key_editor
    assert panel.active, dialog.note.text()
    yield panel
    if editor.editor_session:
        editor.editor_session.mark_saved()
    panel.baseline_state = sha(editor.studio.preview_directory / "native-state.json")
    dialog.visual.player.media.stop()
    dialog.close()


def test_click_key_restores_photo_skeleton_and_mano_without_any_generation(editing):
    panel = editing
    editor, studio = panel.editor, panel.editor.studio
    assert not panel.dialog.isVisible()
    assert panel.tabs.tabText(0) == "MediaPipe 3D Skeleton"
    assert panel.tabs.tabText(1) == "MANO Hand Model"
    assert panel.tabs.height() >= 48
    assert panel.tabs.parentWidget() is panel.scene.parentWidget()
    assert not editor.result_summary.isVisible()
    assert not editor.scene_label.isVisible()
    assert "highlighted components" not in editor.status_label.text()
    assert "before continuing" not in editor.status_label.text()
    assert panel.tabs.isVisible()
    assert editor.isAncestorOf(panel.tabs)
    assert panel.tabs.parentWidget().layout().count() > 0
    assert editor.isAncestorOf(studio.view_pane)
    assert editor.controller.state.result.backend == "saved-video-key"
    original = read(panel.package / "manifest.json")["keys"][0]
    assert sha(editor.controller.state.image_path) == original["references"]["photo.png"]
    assert read(studio.preview_directory / "native-state.json")["synthetic_test_fixture"]
    panel.tabs.setCurrentIndex(1)
    assert studio.view_pane.isVisible() and not editor.view.isVisible()
    assert "0 AI" in panel.note.text()


def test_save_new_version_keeps_every_original_byte_and_is_recoverable(editing):
    panel = editing
    before = {p: sha(p) for p in panel.package.rglob("*") if p.is_file()}
    assert panel.save_current(), panel.note.text()
    revision = panel.revision
    record = saved.load_revision(revision)
    assert record["ai_requests"] == 0 and record["geometry_accepted"]
    assert panel.versions.count() == 2
    assert panel.open_key(panel.package, panel.frame, None)
    assert panel.revision is None
    assert panel.open_key(panel.package, panel.frame, "latest")
    assert panel.revision == revision
    assert {p: sha(p) for p in before} == before


def test_edited_skeleton_requires_updated_mano_before_saving(editing):
    from fingerspelling_asset_generator.joint_editor import JointComponent, JointRef

    from cv_experiment.schema3 import Vec3

    panel = editing
    panel.editor.editor_session.move_by(JointRef(JointComponent.RIGHT_HAND, 8), Vec3(0.001, 0, 0))
    panel.refresh()
    assert not panel.save.isEnabled()
    assert not panel.save_current()
    assert "update MANO" in panel.note.text() or "Update MANO" in panel.note.text()
    assert saved.revisions(panel.dialog.root, panel.package, panel.frame) == []


@pytest.mark.parametrize(
    "choice", [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Discard]
)
def test_unsaved_key_switch_can_cancel_or_discard_without_changing_original(
    editing, monkeypatch, choice
):
    from fingerspelling_asset_generator.joint_editor import JointComponent, JointRef

    from cv_experiment.schema3 import Vec3

    panel = editing
    original = panel.frame
    panel.editor.editor_session.move_by(JointRef(JointComponent.RIGHT_HAND, 8), Vec3(0.001, 0, 0))
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: choice)
    next_frame = read(panel.package / "manifest.json")["keys"][1]["frame"]
    ok = panel.open_key(panel.package, next_frame)
    assert ok == (choice == QMessageBox.StandardButton.Discard)
    assert panel.frame == (next_frame if ok else original)


def test_surface_findings_do_not_block_new_version_or_local_preparation(editing, tmp_path):
    panel = editing
    folder = panel.editor.studio.preview_directory
    status = read(folder / "status.json")
    status["geometry_accepted"] = False
    write(folder / "status.json", status)
    panel.editor.studio.preview_geometry_accepted = False
    assert panel.save_current()
    assert panel.update_animation.isEnabled()
    assert "surface findings recorded" in panel.versions.currentText()
    assert read(panel.revision / "revision.json")["geometry_accepted"] is False
    result = saved.prepare_revision(panel.revision, tmp_path / "new-version")
    assert result["revision_prepared"]
    assert read(Path(result["package"]) / "manifest.json")["settings"]["diagnostic"] is True


def test_revision_tampering_and_wrong_key_are_rejected(editing):
    panel = editing
    assert panel.save_current()
    with pytest.raises(ValueError, match="another key"):
        saved.load_revision(panel.revision, panel.package, panel.frame + 1)
    write(panel.revision / "pose/native-state.json", {"tampered": True})
    with pytest.raises(ValueError, match="revision changed"):
        saved.load_revision(panel.revision)


def test_legacy_targets_restore_without_fitted_joints_or_new_detection(package, tmp_path):
    data = read(package / "manifest.json")
    key = data["keys"][0]
    import shutil

    shutil.rmtree(package / key["directory"] / "targets")
    data["files"] = {
        name: digest
        for name, digest in data["files"].items()
        if not name.startswith(key["directory"] + "/targets/")
    }
    write(package / "manifest.json", data)
    folder, skeleton, origin = saved.workspace(tmp_path / "output", package, key["frame"])
    state = read(folder / "native-state.json")
    assert (
        list(asdict(skeleton.right_hand.landmarks[8]).values())
        == state["editor_targets"]["right"][8]
    )
    assert "body is fallback" in origin


def test_update_animation_dispatches_local_preparation_only(editing, monkeypatch):
    panel = editing
    assert panel.save_current()
    calls = []
    monkeypatch.setattr(panel.dialog, "start", lambda *a, **k: calls.append((a, k)))
    panel.update_animation.click()
    assert calls == [(("prepare-revision",), {"revision": str(panel.revision)})]
    assert not panel.active and panel.dialog.isVisible()


def test_revision_preparation_reuses_unchanged_ai_and_preserves_old_result(
    editing, monkeypatch, tmp_path
):
    from scripts.demo_d01.video_pipeline.usage import generation_plan

    panel = editing
    assert panel.save_current()
    original = {p: sha(p) for p in panel.package.rglob("*") if p.is_file()}
    # The existing synthetic bake fixture verifies the real prepare/reuse/export contract.
    result = saved.prepare_revision(panel.revision, tmp_path / "new-version")
    assert result["revision_prepared"]
    assert generation_plan(result["package"])["new_images"] == 0
    assert {p: sha(p) for p in original} == original
    assert read(Path(result["package"]) / "manifest.json")["settings"]["diagnostic"] is True


def test_changed_key_needs_only_its_new_image_and_cancel_sends_no_request(
    editing, tmp_path, monkeypatch, qtbot
):
    from fingerspelling_asset_generator.joint_editor import JointComponent, JointRef
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QDialogButtonBox, QLabel

    from cv_experiment.schema3 import Vec3
    from scripts.demo_d01.video_pipeline.usage import generation_plan

    panel = editing
    session = panel.editor.editor_session
    session.move_by(JointRef(JointComponent.RIGHT_HAND, 8), Vec3(0.001, 0, 0))
    # Simulate a successful local solver response; this fixture is not a real MANO hand.
    studio = panel.editor.studio
    folder = studio.preview_directory
    state = read(folder / "native-state.json")
    state["editor_targets"]["right"][8][0] += 0.001
    write(folder / "native-state.json", state)
    job = read(folder / "job.json")
    job["input_id"] = studio.target()
    write(folder / "job.json", job)
    studio.preview_target = studio.target()
    assert panel.save_current()
    revised = saved.prepare_revision(panel.revision, tmp_path / "changed-version")
    plan = generation_plan(revised["package"])
    assert (plan["total"], plan["reusable"], plan["new_images"]) == (2, 1, 1)
    assert panel.return_to_video()
    dialog = panel.dialog
    dialog.load_package(revised["package"])
    dialog.package_frames = 2
    dialog.refresh()
    summaries = []
    monkeypatch.setattr("scripts.demo_d01.generation.preflight", lambda *_: None)

    def cancel():
        modal = QApplication.activeModalWidget()
        summaries.append(modal.findChild(QLabel, "aiBudgetSummary").text())
        modal.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Cancel).click()

    QTimer.singleShot(0, cancel)
    dialog.continue_generation()
    assert "Reusable images (verified): 1" in summaries[0]
    assert "New images: 1" in summaries[0]
    assert "No AI request sent" in dialog.note.text()


def test_saved_revision_can_be_reopened_in_a_new_editor_process_context(editing, qtbot, tmp_path):
    from scripts.demo_d01.app import DemoWindow
    from scripts.demo_d01.video_pipeline.dialog import VideoDialog

    panel = editing
    assert panel.save_current()
    revision, package, frame = panel.revision, panel.package, panel.frame
    assert panel.return_to_video()
    panel.dialog.close()
    panel.editor.close()
    # Fresh window and adapters recover the revision solely from disk.
    fresh = DemoWindow(resources=panel.editor._resources, output_root=tmp_path / "fresh")
    qtbot.addWidget(fresh)
    replacement = VideoDialog(fresh)
    qtbot.addWidget(replacement)
    replacement.root = panel.dialog.root
    replacement.load_package(package)
    replacement.edit_key(frame)
    assert fresh.key_editor.revision == revision
    assert fresh.key_editor.versions.count() == 2
    assert fresh.key_editor.return_to_video()
    replacement.close()


def test_mano_tab_disables_skeleton_controls_and_resets_the_visible_model(editing, monkeypatch):
    panel = editing
    calls = []
    monkeypatch.setattr(panel.editor.studio, "reset_camera", lambda: calls.append("mano"))
    panel.tabs.setCurrentIndex(1)
    assert not panel.editor.editor_panel.isEnabled()
    panel.editor.reset_button.click()
    assert calls == ["mano"]
    panel.tabs.setCurrentIndex(0)
    assert panel.editor.editor_panel.isEnabled()


def test_model_identity_mismatch_cannot_enter_the_editor(package):
    data = read(package / "manifest.json")
    data["models"]["mano_sha256"] = "different-model"
    write(package / "manifest.json", data)
    with pytest.raises(ValueError, match="different MANO model"):
        saved.key_data(package, data["keys"][0]["frame"])


def test_prominent_model_tabs_switch_back_without_losing_pose_or_starting_jobs(editing):
    panel = editing
    editor, studio = panel.editor, panel.editor.studio
    parent = editor.view.parentWidget()
    image = editor.controller.state.image_path
    native = sha(studio.preview_directory / "native-state.json")
    for index in (1, 0, 1, 0):
        panel.tabs.setCurrentIndex(index)
        assert panel.tabs.isVisible()
        assert editor.view.isVisible() is (index == 0)
        assert studio.view_pane.isVisible() is (index == 1)
        assert editor.editor_panel.isEnabled() is (index == 0)
        assert editor.editor_panel.edit_toggle.isEnabled() is (index == 0)
        if index == 0:
            assert not editor.editor_panel.empty_hint.isVisible()
            assert editor.editor_panel.mode_hint.isVisible()
    assert editor.view.parentWidget() is parent
    assert editor.controller.state.image_path == image
    assert sha(studio.preview_directory / "native-state.json") == native
    assert not panel.dirty()
    panel.detach()
    assert not panel.tabs.isVisible()


def test_current_mano_uses_tabs_without_duplicate_preview_action(editing, monkeypatch):
    panel = editing
    editor = panel.editor
    monkeypatch.setattr(editor.studio, "update_preview", lambda: pytest.fail("Current model reran"))
    for index in (0, 1, 0):
        panel.tabs.setCurrentIndex(index)
        editor._refresh_confirmation()
        assert editor.final_action_panel.isHidden()
        assert editor.confirm_preview_button.parentWidget() is editor.editor_panel
        assert editor.confirm_preview_button.isHidden()
        assert not editor.confirm_preview_button.isEnabled()
        editor.confirm_preview_button.click()


def test_changed_skeleton_offers_update_mano_and_keeps_save_gate(editing, monkeypatch):
    from fingerspelling_asset_generator.joint_editor import JointComponent, JointRef

    from cv_experiment.schema3 import Vec3

    panel = editing
    editor, studio = panel.editor, panel.editor.studio
    before = sha(studio.preview_directory / "native-state.json")
    requests = []
    monkeypatch.setattr(studio, "update_preview", lambda: requests.append(studio.target()))
    editor.editor_session.move_by(JointRef(JointComponent.RIGHT_HAND, 8), Vec3(0.001, 0, 0))
    editor._refresh_confirmation()
    button = editor.confirm_preview_button
    assert button.isVisible() and button.isEnabled()
    assert button.text() == "Update MANO model"
    assert not panel.save.isEnabled()
    assert not panel.save_current()
    panel.tabs.setCurrentIndex(1)
    assert button.isHidden()
    panel.tabs.setCurrentIndex(0)
    assert button.isVisible()
    button.click()
    assert requests == [studio.target()]
    assert sha(studio.preview_directory / "native-state.json") == before
    assert not panel.save.isEnabled()  # Starting a fit is not a successful update.
    studio.preview_target = studio.target()  # Simulate the successful worker's readiness update.
    editor._refresh_confirmation()
    panel.tabs.setCurrentIndex(0)
    assert button.isHidden() and not button.isEnabled()


def test_first_mano_generation_stays_available_after_skeleton_review(editing, monkeypatch):
    panel = editing
    editor, studio = panel.editor, panel.editor.studio
    requests = []
    monkeypatch.setattr(studio, "update_preview", lambda: requests.append(studio.target()))
    with monkeypatch.context() as patch:
        patch.setattr(studio, "preview_directory", None)
        patch.setattr(studio, "preview_target", None)
        editor._refresh_confirmation()
        assert editor.confirm_preview_button.text() == "Generate MANO model"
        assert editor.confirm_preview_button.isVisible()
        assert editor.confirm_preview_button.isEnabled()
        editor.confirm_preview_button.click()
        assert requests == [studio.target()]
    editor._refresh_confirmation()


def test_no_skeleton_does_not_offer_mano_generation(editor):
    editor._refresh_confirmation()
    assert editor.final_action_panel.isHidden()
    assert editor.confirm_preview_button.isHidden()
    assert not editor.confirm_preview_button.isEnabled()


def test_generated_model_opens_without_ai_package_and_preserves_diagnostics(editing, tmp_path):
    panel = editing
    original = panel.editor.studio.preview_directory
    status = read(original / "status.json")
    status["geometry_accepted"] = False
    write(original / "status.json", status)
    frame = {"source_frame": 4, "time_s": 0.16, "sha256": sha(original / "photo.png"),
             "path": str(original / "photo.png")}
    before = {p: sha(p) for p in original.rglob("*") if p.is_file()}
    assert panel.open_preview(original, frame), panel.dialog.note.text()
    assert panel.package is None and panel.active
    assert panel.editor.editor_session is not None
    assert panel.editor.studio.preview_geometry_accepted is False
    assert "Surface findings recorded" in panel.note.text()
    panel.tabs.setCurrentIndex(1)
    assert not panel.editor.studio.view_pane.isHidden()
    panel.tabs.setCurrentIndex(0)
    assert not panel.editor.view.isHidden()
    assert not panel.update_animation.isEnabled()
    assert {p: sha(p) for p in before} == before


def test_old_review_job_displays_and_saves_existing_model_without_starting_a_job(
    editing, source_video, tmp_path
):
    from scripts.demo_d01.video_pipeline.video import extract_frame, import_video

    panel = editing
    folder = panel.editor.studio.preview_directory
    status = read(folder / "status.json")
    status["geometry_accepted"] = False
    write(folder / "status.json", status)
    session = tmp_path / "restored-session"
    import_video(source_video, session, "dynamic")
    frame = extract_frame(session, 0)
    # Automatic fitting records the source hash separately from its re-encoded photo.
    job = read(folder / "job.json")
    job["photo"]["original_sha256"] = frame["sha256"]
    write(folder / "job.json", job)
    panel.dialog.session, panel.dialog.package = session, None
    panel.dialog.job_finished(folder, {
        "status": "review_required", "blocked_preview": str(folder), "blocked_frame": frame,
    })
    assert panel.active and panel.package is None, panel.dialog.note.text()
    assert "Skeleton and MANO ready" in panel.dialog.note.text()
    assert not panel.editor.studio.preview_geometry_accepted
    key = read(session / "session.json")["keys"][0]
    assert key["source_frame"] == 0
    assert read(session / key["directory"] / "status.json")["geometry_accepted"] is False
