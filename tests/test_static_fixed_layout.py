"""Static source switching must preserve an obvious upload route and real source imagery."""

import pytest

from scripts.demo_d01.common import read, sha, write
from tests.test_asset_workspace import still as still
from tests.test_asset_workspace import workspace as workspace
from tests.test_static_model_preview import model_result as model_result
from tests.test_video_assets import source_video as source_video
from tests.test_video_guidance import editor as editor
from tests.test_video_key_editor import package as package


@pytest.mark.parametrize("frame", [0, 1])
def test_upload_stays_left_of_saved_models_and_exports(workspace, model_result, package, frame):
    editor = workspace.editor
    parent = editor.view.parentWidget()
    saved = workspace.frame_store.select(model_result, frame, package)
    workspace.refresh_static_sources(saved)
    for tab in (0, 1):
        workspace.static_tabs.setCurrentIndex(tab)
        assert editor.choose_button.isVisible()
        assert editor.preview.isVisible()
        assert workspace.static_frame_panel.isVisible()
        assert workspace.static_frame_panel.parentWidget() is workspace.photo_splitter
        assert editor.choose_button.mapToGlobal(editor.choose_button.rect().center()).x() < (
            workspace.static_frame_panel.mapToGlobal(
                workspace.static_frame_panel.rect().center()
            ).x()
        )
        assert not editor.generate_button.isEnabled()
    assert editor.view.parentWidget() is parent
    if frame == 1:
        assert not workspace.static_frame_panel.edit_model.isEnabled()


@pytest.mark.parametrize("tab", [0, 1])
def test_upload_cancel_rejection_and_success_do_not_delete_video_results(
    workspace, model_result, package, still, monkeypatch, tab
):
    editor = workspace.editor
    saved = workspace.frame_store.select(model_result, 0, package)
    workspace.refresh_static_sources(saved)
    workspace.static_tabs.setCurrentIndex(tab)
    old = {p: sha(p) for p in saved.iterdir()}
    monkeypatch.setattr(editor, "_file_chooser", lambda: None)
    editor.choose_button.click()
    assert workspace.static_sources.currentData() == str(saved)
    monkeypatch.setattr(editor, "_file_chooser", lambda: still["png"])
    monkeypatch.setattr(editor, "_resolve_unsaved_changes", lambda: False)
    editor.choose_button.click()
    assert workspace.static_sources.currentData() == str(saved)
    monkeypatch.setattr(editor, "_resolve_unsaved_changes", lambda: True)
    editor.choose_button.click()
    assert workspace.static_sources.currentData() is None
    assert workspace.frame_store.active() is None
    assert workspace.static_tabs.currentIndex() == 0
    assert editor.controller.state.image_path == still["png"]
    assert editor.choose_button.isVisible() and editor.view.isVisible()
    assert editor.studio is None
    assert {p: sha(p) for p in old} == old
    workspace.static_sources.setCurrentIndex(workspace.static_sources.findData(str(saved)))
    assert workspace.selected_static()["svg"] == saved / "static.svg"
    assert editor.controller.state.image_path is None


def test_interpolated_source_preview_uses_original_video_and_survives_registry_reload(
    workspace, model_result, package, source_video
):
    from scripts.demo_d01.video_pipeline.versions import VersionStore

    manifest = read(package / "manifest.json")
    manifest.pop("source_session", None)
    write(package / "manifest.json", manifest)
    saved = workspace.frame_store.select(model_result, 1, package)
    workspace.refresh_static_sources(saved)
    assert workspace.editor.preview._original.isNull()
    workspace.video.library.remember_source(source_video)
    workspace.video.library = VersionStore(workspace.video.root)
    workspace.show_static(0)
    assert not workspace.editor.preview._original.isNull()
    assert "0.250s" in workspace.editor.image_path_label.text()
    assert "Original video" in workspace.editor.image_path_label.text()
    assert not workspace.static_frame_panel.edit_model.isEnabled()
    assert workspace.editor.controller.state.image_path is None
    assert read(package / "manifest.json")["source_video_sha256"] == sha(source_video)


def test_changed_original_video_clears_preview_and_keeps_upload_visible(
    workspace, model_result, package, source_video
):
    workspace.video.library.remember_source(source_video)
    saved = workspace.frame_store.select(model_result, 1, package)
    workspace.refresh_static_sources(saved)
    assert not workspace.editor.preview._original.isNull()
    source_video.write_bytes(b"changed source video")
    workspace.show_static(0)
    assert workspace.editor.preview._original.isNull()
    assert "unavailable" in workspace.editor.image_path_label.text().lower()
    assert workspace.editor.choose_button.isVisible()
    assert workspace.static_frame_panel.isVisible()
