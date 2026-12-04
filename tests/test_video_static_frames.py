"""Local frame selection, retained versions and UI; no provider or MANO calls."""

from zipfile import ZipFile

import pytest
from PIL import Image

from scripts.demo_d01.asset_bundle import bundle
from scripts.demo_d01.common import read, sha, write
from tests.test_asset_workspace import still as still
from tests.test_asset_workspace import workspace as workspace
from tests.test_video_assets import source_video as source_video
from tests.test_video_guidance import editor as editor
from tests.test_video_key_editor import package as package


@pytest.fixture
def movie(still, tmp_path):
    folder = tmp_path / "result"
    folder.mkdir()
    records = []
    for i, time in enumerate((0.0, 0.333333333, 0.8)):
        svg = folder / f"frame-{i}.svg"
        svg.write_text(
            still["svg"].read_text().replace("M2 2L30 2L30 30Z", f"M{i+2} 2L30 2L30 30Z")
        )
        records.append({"frame": i, "source_time_s": time, "svg": svg.name,
                        "svg_sha256": sha(svg), "key": 0 if i == 0 else None,
                        "key_source_time_s": 0.0 if i == 0 else None,
                        "method": "original_ai_svg" if i == 0 else "rife_traced_svg"})
    write(folder / "frame-checks.json", records)
    (folder / "movie.mp4").write_bytes(b"packaging-only-fixture-not-valid-MP4")
    (folder / "animated.svg").write_bytes(still["svg"].read_bytes())
    (folder / "poster.png").write_bytes(still["png"].read_bytes())
    write(folder / "manifest.json", {"schema": "ai-svg-keyframe-result/1", "status": "complete",
          "video": "movie.mp4", "svg": "animated.svg", "png": "poster.png",
          "settings": {"key_count": 5, "size": 128}, "duration_s": 1.0})
    return folder


def test_local_svg_selection_reuses_files_keeps_versions_and_zip_provenance(movie, tmp_path, qapp):
    from scripts.demo_d01.video_pipeline.static_frames import FrameStore

    before = {p: sha(p) for p in movie.iterdir()}
    store = FrameStore(tmp_path / "selections")
    first = store.select(movie, 1)
    record = store.load(first)
    assert (first / "static.svg").read_bytes() == (movie / "frame-1.svg").read_bytes()
    assert record["source"]["source_time_s"] == 0.333333333
    assert record["source"]["method"] == "rife_traced_svg" and record["model_frame"] is None
    assert record["ai_requests"] == 0
    with Image.open(first / "static.png") as png, Image.open(first / "static.jpeg") as jpeg:
        assert png.size == jpeg.size == (128, 128)
        assert png.format == "PNG" and jpeg.format == "JPEG"
    old = {p: sha(p) for p in first.iterdir()}
    second = store.select(movie, 2)
    assert second != first and len(store.history()) == 2
    assert store.select(movie, 1) == first and len(store.history()) == 2
    assert FrameStore(store.root).active() == first
    assert {p: sha(p) for p in old} == old and {p: sha(p) for p in before} == before
    target = tmp_path / "selected.zip"
    bundle(target, metadata={"static_selected": True}, static=store.pair(first), dynamic=movie)
    with ZipFile(target) as archive:
        svg = next(n for n in archive.namelist() if n.endswith("-static.svg"))
        assert archive.read(svg) == (first / "static.svg").read_bytes()
        provenance = read(first / "selection.json")["source"]
        source_path = next(n for n in archive.namelist() if n.endswith("source-manifest.json"))
        import json
        assert json.loads(archive.read(source_path))["static"]["selected_video_frame"] == provenance


@pytest.mark.parametrize("index", [-1, 3])
def test_invalid_frame_never_changes_selection(movie, tmp_path, qapp, index):
    from scripts.demo_d01.video_pipeline.static_frames import FrameStore

    store = FrameStore(tmp_path / "selections")
    with pytest.raises(ValueError):
        store.select(movie, index)
    assert store.active() is None


def test_changed_source_svg_and_saved_image_are_rejected(movie, tmp_path, qapp):
    from scripts.demo_d01.video_pipeline.static_frames import FrameStore

    store = FrameStore(tmp_path / "selections")
    old = store.select(movie, 0)
    (movie / "frame-1.svg").write_text("changed")
    with pytest.raises(ValueError, match="changed"):
        store.select(movie, 1)
    assert store.active() == old and len(store.history()) == 1
    (old / "static.png").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        store.pair(old)


def test_picker_confirm_clears_photo_but_cancel_and_saved_files_are_preserved(
    workspace, movie, still, monkeypatch, tmp_path
):
    from scripts.demo_d01.video_pipeline.static_frames import FrameStore

    editor = workspace.editor
    editor.select_image(still["png"])
    workspace.open_static_studio()
    for suffix, path in still.items():
        editor.studio.add_record(path, suffix, path.parent, None)
    old_records = list(editor.studio.records)
    photo = editor.controller.state.image_path
    saved_files = {p: sha(p) for p in still.values()}
    workspace.open_video()
    dialog = workspace.video
    monkeypatch.setattr(dialog, "start", lambda *a, **k: pytest.fail("Selection ran a worker"))
    dialog.result = movie
    player = dialog.visual.player
    player.result = movie
    player.svg_records = read(movie / "frame-checks.json")
    player.svg_times = [r["source_time_s"] for r in player.svg_records]
    picker = dialog.visual.static_picker
    picker.sync(False)
    assert picker.begin.isEnabled()
    picker.begin.click()
    assert picker.controls.isVisible() and player.static_selection
    assert not dialog.visual.gallery_scroll.isVisible()
    picker.next.click()
    assert picker.index == 1 and player.svg_index == 1
    assert "0.333" in picker.position.text()
    picker.cancel.click()
    assert workspace.frame_store.active() is None and not player.static_selection
    assert editor.controller.state.image_path == photo and editor.studio.records == old_records
    assert dialog.visual.gallery_scroll.isVisible()
    picker.begin.click()
    picker.choose(1)
    picker.use.click()
    active = workspace.frame_store.active()
    assert active is not None and not picker.controls.isVisible()
    # Confirm applies and opens the exact static result.
    assert workspace.tabs.currentIndex() == workspace.STATIC
    assert workspace.static_tabs.currentIndex() == 1
    picker.view_static.click()
    assert workspace.tabs.currentIndex() == workspace.STATIC
    assert workspace.static_tabs.currentIndex() == 1
    assert workspace.static_frame_panel.isVisible() and not editor.studio.isVisible()
    assert workspace.selected_static()["svg"] == active / "static.svg"
    assert editor.controller.state.image_path is None and editor.studio.records == []
    assert editor.editor_session is None and editor.view.skeleton is None
    assert editor.preview._original.isNull()
    assert editor.studio.preview_directory is None
    assert {p: sha(p) for p in saved_files} == saved_files
    # Interpolated frames must not borrow a neighbouring key's MANO.
    assert not workspace.static_frame_panel.edit_model.isEnabled()
    for kind in ("svg", "png", "jpeg"):
        target = tmp_path / ("selected." + kind)
        monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getSaveFileName",
                            lambda *a, target=target, **k: (str(target), ""))
        workspace.save_static(kind)
        assert target.exists()
    workspace.static_sources.setCurrentIndex(0)
    assert editor.studio.isVisible() and editor.studio.records == []
    workspace.static_sources.setCurrentIndex(workspace.static_sources.findData(str(active)))
    assert workspace.static_frame_panel.isVisible()
    # Restart restoration uses persisted selection, not an in-memory result or AI request.
    assert FrameStore(workspace.frame_store.root).active() == active
    old_source = workspace.frame_store.load(active)["source"]
    dialog.result = tmp_path / "another-result"
    picker.sync(False)
    assert "different" in picker.summary.text().lower()
    assert workspace.frame_store.active() == active
    assert workspace.frame_store.load(active)["source"] == old_source
    picker.sync(True)
    assert not picker.begin.isEnabled()
    player.media.stop()


def test_completed_key_frame_retains_exact_model_link(movie, tmp_path, qapp):
    from scripts.demo_d01.video_pipeline.static_frames import FrameStore

    package = tmp_path / "package"
    write(package / "manifest.json", {"keys": [{"frame": 42}]})
    store = FrameStore(tmp_path / "selections")
    exact = store.select(movie, 0, package)
    assert store.load(exact)["model_frame"] == 42
    intermediate = store.select(movie, 1, package)
    assert store.load(intermediate)["model_frame"] is None


def test_workspace_restart_restores_static_without_any_photo_or_studio(editor, movie, tmp_path):
    from scripts.demo_d01.video_pipeline.static_frames import FrameStore
    from scripts.demo_d01.workspace import AssetWorkspace

    store = FrameStore(editor._output_root.parent / "video-static-assets")
    saved = store.select(movie, 1)
    editor.workspace = panel = AssetWorkspace(editor)
    editor.show()
    assert editor.studio is None and editor.controller.state.image_path is None
    assert panel.tabs.tabText(0) == "Dynamic video"
    assert panel.tabs.tabText(1) == "Static image"
    assert panel.tabs.currentIndex() == panel.DYNAMIC
    assert panel.dynamic_editor.isVisible() and panel.upload_video.isVisible()
    assert panel.dynamic_editor.key_editor.tabs.isVisible()
    assert panel.frame_store.active() == saved  # Default video must not erase saved static assets.
    panel.tabs.setCurrentIndex(panel.STATIC)
    panel.static_tabs.setCurrentIndex(1)
    assert panel.static_frame_panel.isVisible() and editor.studio is None
    assert panel.selected_static()["svg"] == saved / "static.svg"
    assert panel.frame_store.active() == saved


def test_selection_at_end_starts_from_last_visible_frame(workspace, movie, monkeypatch):
    workspace.open_video()
    dialog = workspace.video
    dialog.result = movie
    player = dialog.visual.player
    player.result = movie
    player.svg_records = read(movie / "frame-checks.json")
    player.svg_times = [r["source_time_s"] for r in player.svg_records]
    monkeypatch.setattr(player.media, "mediaStatus", lambda: player.media.MediaStatus.EndOfMedia)
    picker = dialog.visual.static_picker
    picker.start()
    assert picker.index == 2 and player.svg_index == 2
    picker.finish()
    player.media.stop()


def test_static_model_link_opens_frozen_package_pose_not_latest_revision(
    workspace, movie, package, monkeypatch
):
    selected = workspace.frame_store.select(movie, 0, package)
    workspace.refresh_static_sources(selected)
    workspace.open_video()
    calls = []
    monkeypatch.setattr(workspace.video, "edit_key",
                        lambda frame, **kwargs: calls.append((frame, kwargs)))
    workspace.edit_static_frame_model()
    first = read(package / "manifest.json")["keys"][0]["frame"]
    assert calls == [(first, {"revision": None})]
    assert workspace.frame_store.active() == selected
    workspace.video.visual.player.media.stop()


@pytest.mark.parametrize("apply", [False, True])
def test_pending_frame_is_explicit_on_static_page_and_confirm_opens_matching_result(
    workspace, movie, apply
):
    old = workspace.frame_store.select(movie, 0)
    workspace.refresh_static_sources(old)
    workspace.open_video()
    dialog = workspace.video
    dialog.result = movie
    player = dialog.visual.player
    player.result = movie
    player.svg_records = read(movie / "frame-checks.json")
    player.svg_times = [r["source_time_s"] for r in player.svg_records]
    picker = dialog.visual.static_picker
    picker.start()
    picker.choose(1)
    workspace.tabs.setCurrentIndex(workspace.STATIC)
    workspace.static_tabs.setCurrentIndex(1)
    assert workspace.pending_static.isVisible()
    assert "0.333" in workspace.pending_static_note.text()
    assert "not applied" in workspace.pending_static_note.text().lower()
    assert workspace.selected_static()["svg"] == old / "static.svg"
    if apply:
        workspace.apply_pending_static.click()
        active = workspace.frame_store.active()
        assert active != old
        assert workspace.frame_store.load(active)["source"]["source_time_s"] == 0.333333333
        assert workspace.static_frame_panel.folder == active
        assert workspace.tabs.currentIndex() == workspace.STATIC
        assert workspace.static_tabs.currentIndex() == 1
        assert workspace.selected_static()["svg"] == active / "static.svg"
    else:
        picker.finish()
        assert workspace.frame_store.active() == old
    assert not workspace.pending_static.isVisible()
    assert (old / "static.svg").exists()
    player.media.stop()



def test_original_photo_upload_page_and_video_source_clear_current_photo(
    workspace, movie, still, monkeypatch
):
    editor = workspace.editor
    monkeypatch.setattr(editor, "_file_chooser", lambda: still["png"])
    editor.choose_button.click()
    assert editor.controller.state.image_path == still["png"]
    saved = workspace.frame_store.select(movie, 1)
    workspace.refresh_static_sources(saved)
    # Browsing alone does not discard the current photo.
    assert editor.controller.state.image_path == still["png"]
    workspace.static_sources.setCurrentIndex(0)
    workspace.static_tabs.setCurrentIndex(0)
    assert editor.choose_button.isVisible()
    assert not hasattr(workspace, "upload_photo")
    monkeypatch.setattr(editor, "_resolve_unsaved_changes", lambda: False)
    workspace.static_sources.setCurrentIndex(workspace.static_sources.findData(str(saved)))
    assert workspace.static_sources.currentData() is None
    assert editor.controller.state.image_path == still["png"]
    monkeypatch.setattr(editor, "_resolve_unsaved_changes", lambda: True)
    before = {p: sha(p) for p in saved.iterdir()}
    workspace.static_sources.setCurrentIndex(workspace.static_sources.findData(str(saved)))
    assert editor.controller.state.image_path is None
    assert workspace.selected_static()["svg"] == saved / "static.svg"
    workspace.static_sources.setCurrentIndex(0)
    assert editor.choose_button.isVisible() and editor.choose_button.text() == "Choose image"
    assert editor.preview._original.isNull()
    assert editor.editor_session is None and editor.view.skeleton is None
    assert not editor.generate_button.isEnabled()
    assert {p: sha(p) for p in before} == before
    # The original upload control still works after clearing the video source.
    editor.choose_button.click()
    assert editor.controller.state.image_path == still["png"]
