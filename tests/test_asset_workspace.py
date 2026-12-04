"""Panel isolation and delivery integrity; no live AI requests."""

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import pytest
from PIL import Image
from PySide6.QtWidgets import QToolButton

from scripts.demo_d01.asset_bundle import bundle
from scripts.demo_d01.common import read, sha, write
from scripts.demo_d01.workspace import AssetWorkspace
from tests.test_video_assets import source_video as source_video
from tests.test_video_guidance import editor as editor
from tests.test_video_key_editor import package as package


@pytest.fixture
def workspace(editor):
    editor.workspace = AssetWorkspace(editor)
    editor.show()
    editor.workspace.tabs.setCurrentIndex(editor.workspace.STATIC)
    yield editor.workspace


@pytest.fixture
def still(tmp_path):
    folder = tmp_path / "still"
    folder.mkdir()
    Image.new("RGB", (48, 48), "white").save(folder / "ai.png")
    (folder / "ai.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">'
        '<path fill="currentColor" d="M2 2L30 2L30 30Z"/></svg>'
    )
    return {"svg": folder / "ai.svg", "png": folder / "ai.png"}


@pytest.fixture
def animation(still, tmp_path):
    # Export packaging fixture only; the MP4 bytes here do not claim video validity.
    folder = tmp_path / "movie"
    folder.mkdir()
    for name, source in (
        ("last.svg", still["svg"]),
        ("poster.png", still["png"]),
        ("animated.svg", still["svg"]),
    ):
        (folder / name).write_bytes(source.read_bytes())
    (folder / "video.mp4").write_bytes(b"synthetic-MP4-packaging-fixture")
    write(
        folder / "manifest.json",
        {
            "schema": "ai-svg-keyframe-result/1",
            "status": "complete",
            "svg": "animated.svg",
            "png": "poster.png",
            "video": "video.mp4",
            "duration_s": 1.32,
            "settings": {"key_count": 15, "diagnostic": True},
        },
    )
    write(
        folder / "frame-checks.json", [{"svg": "last.svg", "svg_sha256": sha(folder / "last.svg")}]
    )
    return folder


def test_panels_restore_selected_key_and_keep_static_photo(workspace, package, monkeypatch):
    static_editor = workspace.editor
    original_parent = static_editor.view.parentWidget()
    first = read(package / "manifest.json")["keys"][0]
    static_editor.select_image(package / first["directory"] / "photo.png")
    static_photo = static_editor.controller.state.image_path
    workspace.open_video()
    assert workspace.video.isVisible()
    assert workspace.video.mode.currentData() == "dynamic"
    child = workspace.dynamic_editor
    monkeypatch.setattr(workspace.video, "start", lambda *a, **k: pytest.fail("Browsing ran a job"))
    workspace.video.load_package(package)
    workspace.video.visual.findChild(QToolButton, f"editKey{first['frame']}").click()
    assert workspace.dynamic_tabs.currentIndex() == workspace.MODELS
    assert child.key_editor.active and child.isVisible() and not workspace.video.isVisible()
    child.key_editor.tabs.setCurrentIndex(1)
    assert child.studio.view_pane.isVisible()
    workspace.tabs.setCurrentIndex(workspace.STATIC)
    assert static_editor.controller.state.image_path == static_photo
    assert static_editor.view.parentWidget() is original_parent
    assert static_editor.studio is None
    workspace.tabs.setCurrentIndex(workspace.DYNAMIC)
    assert child.key_editor.active and child.studio.view_pane.isVisible()
    workspace.dynamic_tabs.setCurrentIndex(workspace.KEYFRAMES)
    assert workspace.video.isVisible() and not child.isVisible()
    assert child.key_editor.active  # A tab change does not discard edits.
    workspace.video.visual.player.media.stop()


def test_static_model_tabs_do_not_generate_or_reparent_skeleton(workspace):
    editor = workspace.editor
    parent = editor.view.parentWidget()
    assert workspace.static_model_tabs.tabText(0) == "MediaPipe 3D Skeleton"
    assert workspace.static_model_tabs.tabText(1) == "MANO Hand Model"
    assert workspace.static_model_tabs.height() >= 48
    workspace.static_model_tabs.setCurrentIndex(1)
    assert workspace.static_model_empty.isVisible() and not editor.view.isVisible()
    assert editor.studio is None  # Browsing an empty tab does not create a job or renderer.
    assert not editor.editor_panel.isEnabled()
    workspace.static_model_tabs.setCurrentIndex(0)
    assert editor.view.isVisible() and editor.view.parentWidget() is parent


def test_static_studio_is_embedded_without_reparenting_skeleton(workspace, monkeypatch):
    editor = workspace.editor
    parent = editor.view.parentWidget()
    editor.open_studio()
    studio = editor.studio
    assert workspace.static_tabs.currentIndex() == 0
    assert workspace.static_model_tabs.currentIndex() == 1
    assert not workspace.static_studio.isVisible()
    assert not workspace.static_studio.isWindow()
    assert workspace.scene.indexOf(studio.view_pane) >= 0
    assert editor.view.parentWidget() is parent
    monkeypatch.setattr(studio, "update_preview", lambda: pytest.fail("Browsing ran MANO"))
    monkeypatch.setattr(studio, "generate_ai", lambda: pytest.fail("Browsing ran AI"))
    workspace.open_static_studio()
    assert workspace.static_tabs.currentIndex() == 1 and studio.isVisible()
    assert studio.view_pane.isHidden() and not workspace.static_model_tabs.isVisible()
    workspace.static_tabs.setCurrentIndex(0)
    assert workspace.static_model_tabs.currentIndex() == 1
    assert workspace.static_model_empty.isVisible() and not studio.isVisible()
    workspace.static_model_tabs.setCurrentIndex(0)
    assert editor.view.isVisible()


def test_static_current_mano_switches_without_generation_and_stale_model_is_hidden(
    workspace, still, tmp_path, monkeypatch
):
    from fingerspelling_asset_generator.joint_editor import JointComponent, JointRef

    from cv_experiment.processing import ComponentStatus, ProcessImageResult
    from cv_experiment.schema3 import Vec3, default_sign_skeleton

    editor = workspace.editor
    editor.select_image(still["png"])
    editor.language_input.setText("ASL")
    editor.symbol_input.setText("J")
    editor._on_success(editor.controller.start(), ProcessImageResult(
        sample_id="static-ui", output_dir=tmp_path / "targets",
        skeleton=default_sign_skeleton("ASL", "J"),
        components=ComponentStatus("default", "default", "default"),
        backend="synthetic-ui-fixture", model_sha256={}, elapsed_ms=0,
        completed_with_fallback=True,
    ))
    workspace.ensure_static_studio()
    studio = editor.studio
    calls = []
    monkeypatch.setattr(studio, "update_preview", lambda: calls.append(studio.target()))
    editor._refresh_confirmation()
    assert editor.confirm_preview_button.isVisible()
    assert editor.confirm_preview_button.text() == "Generate MANO model"
    editor.confirm_preview_button.click()
    assert calls == [studio.target()] and workspace.static_model_tabs.currentIndex() == 1
    studio.preview_directory = tmp_path  # Simulate successful worker readiness, not native fitting.
    studio.preview_target = studio.target()
    editor._refresh_confirmation()
    assert studio.view_pane.isVisible() and workspace.static_model_empty.isHidden()
    assert editor.confirm_preview_button.isHidden()
    reset = []
    monkeypatch.setattr(studio, "reset_camera", lambda: reset.append(True))
    editor.reset_camera()
    assert reset == [True]
    workspace.static_model_tabs.setCurrentIndex(0)
    assert editor.editor_panel.isEnabled()
    assert "Drag to pan" in editor.editor_panel.mode_hint.text()
    editor.editor_session.move_by(JointRef(JointComponent.RIGHT_HAND, 8), Vec3(0.001, 0, 0))
    editor._sync_editor()
    editor._refresh_confirmation()
    assert editor.confirm_preview_button.isVisible()
    assert editor.confirm_preview_button.text() == "Update MANO model"
    workspace.static_model_tabs.setCurrentIndex(1)
    assert studio.view_pane.isHidden() and workspace.static_model_empty.isVisible()
    assert "updated" in workspace.static_model_empty.text()
    workspace.open_static_studio()
    workspace.static_tabs.setCurrentIndex(0)
    workspace.static_model_tabs.setCurrentIndex(0)
    assert calls == [studio.preview_target]  # Tab changes never refit or call AI.
    editor.editor_session.mark_saved()


def test_static_mano_failure_keeps_the_reason_visible(workspace, tmp_path):
    workspace.editor.open_studio()
    write(tmp_path / "job.json", {"kind": "preview"})
    message = "Photo/root orientation incompatible; previous model retained."
    workspace.editor.studio.task_note.setText(message)
    workspace.static_model_finished(tmp_path, {"status": "adjustment_rejected"})
    assert workspace.editor.status_label.isVisible()
    assert workspace.editor.status_label.text() == message
    assert workspace.static_model_empty.isVisible()


def test_zip_uses_existing_tree_hashes_and_unknown_metadata(still, animation, tmp_path):
    before = {p: sha(p) for p in [*still.values(), *animation.iterdir()]}
    target = tmp_path / "delivery.zip"
    metadata = {
        "language": "ase",
        "letter": "J",
        "hand_dominance": "left",
        "asset_version": "v002",
        "static_selected": True,
    }
    bundle(target, metadata=metadata, static=still, dynamic=animation)
    with ZipFile(target) as archive:
        assert archive.testzip() is None
        base = "fingerspelling-assets/"
        asset = base + "deliverables/ase/j/left/v002/"
        manifest = json.loads(archive.read(asset + "manifest.json"))
        assert manifest["publication_ready"] is False
        assert manifest["review"]["consultant"]["status"] == "pending"
        for entry in manifest["files"]:
            assert (
                hashlib.sha256(archive.read(asset + entry["path"])).hexdigest() == entry["sha256"]
            )
            assert entry["license_spdx"] is None
        assert archive.read(asset + "svg/ase-j-left-static.svg") == still["svg"].read_bytes()
        assert (
            archive.read(asset + "png/original/ase-j-left-static.png") == still["png"].read_bytes()
        )
        assert (
            archive.read(asset + "mp4/ase-j-left-video.mp4")
            == (animation / "video.mp4").read_bytes()
        )
        for line in archive.read(base + "SHA256SUMS.txt").decode().splitlines():
            checksum, path = line.split("  ", 1)
            assert hashlib.sha256(archive.read(base + path)).hexdigest() == checksum
        assert not any("native-state" in n or "config" in n for n in archive.namelist())
    assert before == {p: sha(p) for p in before}
    with pytest.raises(ValueError, match="existing packages"):
        bundle(target, metadata=metadata, static=still)


@pytest.mark.parametrize(
    "field,value",
    [
        ("language", "../escape"),
        ("letter", "/absolute"),
        ("asset_version", "v001/../v002"),
        ("hand_dominance", "imagined"),
    ],
)
def test_zip_rejects_unsafe_identity(still, tmp_path, field, value):
    with pytest.raises(ValueError):
        bundle(tmp_path / "unsafe.zip", metadata={field: value}, static=still)
    assert not (tmp_path / "unsafe.zip").exists()


def test_video_only_zip_preserves_last_svg_and_poster(animation, tmp_path):
    target = tmp_path / "video.zip"
    bundle(target, metadata={}, dynamic=animation)
    with ZipFile(target) as archive:
        manifest_path = next(
            n for n in archive.namelist() if "/deliverables/" in n and n.endswith("manifest.json")
        )
        data = json.loads(archive.read(manifest_path))
        assert data["language"] is None and data["hand_dominance"] is None
        folder = str(Path(manifest_path).parent)
        static = next(e for e in data["files"] if e["role"] == "static_master")
        assert archive.read(folder + "/" + static["path"]) == (animation / "last.svg").read_bytes()


def test_incomplete_static_pair_cannot_be_silently_exported(still, tmp_path):
    with pytest.raises(KeyError):
        bundle(tmp_path / "incomplete.zip", metadata={}, static={"png": still["png"]})
    assert not (tmp_path / "incomplete.zip").exists()


@pytest.mark.parametrize("kind", ["svg", "png", "jpeg"])
def test_static_save_buttons_export_locally(workspace, still, tmp_path, monkeypatch, kind):
    from PySide6.QtWidgets import QFileDialog

    workspace.open_static_studio()
    studio = workspace.editor.studio
    for suffix, path in still.items():
        studio.add_record(path, "Existing illustration " + suffix, path.parent, None)
    target = tmp_path / ("saved." + kind)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(target), ""))
    button = studio.findChild(type(workspace.export), "saveStatic" + kind.upper())
    assert button is not None
    button.click()
    assert target.is_file()
    if kind == "svg":
        assert target.read_bytes() == still[kind].read_bytes()
    elif kind == "png":
        with Image.open(target) as image:
            assert image.mode == "RGBA" and image.getchannel("A").getextrema() == (0, 255)
    else:
        with Image.open(target) as image:
            assert image.format == "JPEG" and image.mode == "RGB"
    assert "0 AI" in studio.task_note.text()


@pytest.mark.parametrize("reuse", [False, True])
def test_video_input_upload_then_gallery_then_selected_model(
    workspace, package, source_video, monkeypatch, reuse
):
    workspace.tabs.setCurrentIndex(workspace.DYNAMIC)
    assert workspace.dynamic_tabs.tabText(0) == "Video input / 3D models"
    assert workspace.dynamic_tabs.tabText(1) == "Video keyframes"
    assert workspace.dynamic_tabs.currentIndex() == workspace.MODELS
    child = workspace.dynamic_editor
    assert child.isVisible() and workspace.upload_video.isVisible()
    assert not workspace.video.isVisible() and child.choose_button.isHidden()
    assert child.key_editor.tabs.isVisible()
    assert child.key_editor.tabs.height() >= 48
    child.key_editor.tabs.setCurrentIndex(1)
    assert child.key_editor.empty_model.isVisible() and not child.view.isVisible()
    assert child.studio is None  # Empty model tabs never fit or generate.
    child.key_editor.tabs.setCurrentIndex(0)
    assert child.view.isVisible() and child.key_editor.empty_model.isHidden()
    monkeypatch.setattr(
        "PySide6.QtWidgets.QFileDialog.getOpenFileName", lambda *a, **k: ("", "")
    )
    workspace.upload_video.click()
    assert workspace.dynamic_tabs.currentIndex() == workspace.MODELS
    calls = []
    monkeypatch.setattr(
        workspace.video.library, "video_package", lambda *a: package if reuse else None
    )
    monkeypatch.setattr(workspace.video, "start", lambda action, **kw: calls.append(action))
    monkeypatch.setattr(workspace.video, "request_count", lambda count: calls.append(count))
    monkeypatch.setattr(
        "PySide6.QtWidgets.QFileDialog.getOpenFileName", lambda *a, **k: (str(source_video), "")
    )
    workspace.upload_video.click()
    assert workspace.dynamic_tabs.currentIndex() == workspace.KEYFRAMES
    assert workspace.video.isVisible() and not child.isVisible()
    assert calls == ([5] if reuse else ["import"])
    first = read(package / "manifest.json")["keys"][0]
    if not reuse:
        # The existing advanced extraction path must remain editable before a package exists.
        photo = package / first["directory"] / "photo.png"
        workspace.dynamic_editor.select_image(photo)
        workspace.video.frame = {"path": str(photo), "time_s": 0.0}
        workspace.open_dynamic_model()
        assert workspace.dynamic_editor.isVisible()
        workspace.open_video()
        workspace.video.load_package(package)
    workspace.video.visual.findChild(QToolButton, f"editKey{first['frame']}").click()
    assert workspace.dynamic_tabs.currentIndex() == workspace.MODELS
    assert workspace.dynamic_editor.key_editor.frame == first["frame"]
    assert workspace.dynamic_editor.isVisible() and workspace.upload_video.isVisible()
    assert not workspace.video.isVisible() and child.key_editor.empty_model.isHidden()
    child.key_editor.tabs.setCurrentIndex(1)
    model = child.studio.preview_directory
    child.key_editor.back.click()
    assert workspace.dynamic_tabs.currentIndex() == workspace.KEYFRAMES
    assert workspace.video.isVisible() and child.key_editor.active
    workspace.dynamic_tabs.setCurrentIndex(workspace.MODELS)
    assert child.isVisible() and child.studio.view_pane.isVisible()
    assert child.studio.preview_directory == model
    assert child.key_editor.frame == first["frame"]


def test_zip_renders_transparent_pngs_from_svg_and_keeps_independent_sources(
    still, animation, tmp_path, qapp
):
    import io

    # Different static and motion poses are intentional and must remain independent.
    (animation / "last.svg").write_text(still["svg"].read_text().replace(
        "M2 2L30 2L30 30Z", "M8 8L40 8L40 40Z"
    ))
    write(animation / "frame-checks.json", [{"svg": "last.svg",
          "svg_sha256": sha(animation / "last.svg"), "source_time_s": 0.8}])
    source = {p: sha(p) for p in [*still.values(), *animation.iterdir()]}
    target = tmp_path / "transparent.zip"
    bundle(target, metadata={"static_selected": True}, static=still, dynamic=animation)
    with ZipFile(target) as archive:
        root = "fingerspelling-assets/deliverables/unspecified/unlabelled/unspecified/v001/"
        stem = "unspecified-unlabelled-unspecified"
        for size in (256, 512, 1024):
            with Image.open(io.BytesIO(archive.read(root + f"png/{size}/{stem}-static.png"))) as image:
                assert image.size == (size, size)
                assert image.getpixel((0, 0))[3] == 0
                assert image.getpixel((size // 3, size // 6))[3] == 255
                # Vector geometry scales to the requested resolution, not padded 48px.
                assert image.getchannel("A").getbbox()[2] > size // 2
        with Image.open(io.BytesIO(archive.read(root + f"poster/{stem}-poster.png"))) as poster:
            assert poster.getpixel((3, 3))[3] == 0
            assert poster.getpixel((25, 12))[3] == 255
        with Image.open(io.BytesIO(archive.read(root + f"jpeg/{stem}-preview.jpg"))) as jpeg:
            assert jpeg.mode == "RGB" and min(jpeg.getpixel((0, 0))) > 240
            assert max(jpeg.getpixel((16, 8))) < 30  # SVG, not the all-white source PNG.
        assert archive.read(root + f"png/original/{stem}-static.png") == still["png"].read_bytes()
        assert archive.read(root + f"mp4/{stem}-video.mp4") == (animation / "video.mp4").read_bytes()
        provenance = json.loads(archive.read(next(n for n in archive.namelist()
                                                 if n.endswith("source-manifest.json"))))
        assert provenance["static"]["svg_sha256"] == sha(still["svg"])
        assert provenance["dynamic"]["poster"]["svg_sha256"] == sha(animation / "last.svg")
    assert source == {p: sha(p) for p in source}


def test_save_png_renders_transparency_for_an_existing_white_result(
    workspace, still, tmp_path, monkeypatch
):
    workspace.open_static_studio()
    for suffix, path in still.items():
        workspace.editor.studio.add_record(path, suffix, path.parent, None)
    target = tmp_path / "transparent.png"
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getSaveFileName",
                        lambda *a, **k: (str(target), ""))
    before = {p: sha(p) for p in still.values()}
    workspace.save_static("png")
    with Image.open(target) as image:
        assert image.getpixel((0, 0))[3] == 0
        assert image.getpixel((16, 8))[3] == 255
    assert before == {p: sha(p) for p in before}
