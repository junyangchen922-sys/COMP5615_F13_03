"""Read-only model previews are not new detection, fitting or geometry acceptance."""

from dataclasses import fields, replace

import pytest
from PIL import Image

from scripts.demo_d01.common import read, sha, write
from tests.test_asset_workspace import workspace as workspace
from tests.test_video_assets import source_video as source_video
from tests.test_video_guidance import editor as editor
from tests.test_video_key_editor import package as package


@pytest.fixture
def model_result(package, tmp_path):
    result = tmp_path / "model-result"
    result.mkdir()
    vector = result / "frame.svg"
    vector.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">'
                      '<path d="M10 10L80 40" stroke="currentColor"/></svg>')
    Image.new("RGB", (128, 128), "white").save(result / "poster.png")
    write(result / "manifest.json", {
        "schema": "ai-svg-keyframe-result/1", "status": "complete", "video": "fixture.mp4",
        "settings": {"key_count": 2, "size": 128}, "duration_s": 0.6,
    })
    write(result / "frame-checks.json", [
        {"frame": i, "source_time_s": t, "svg": vector.name, "svg_sha256": sha(vector),
         "key": (0 if i == 0 else 1) if i != 1 else None,
         "key_source_time_s": t if i != 1 else None,
         "method": "original_ai_svg" if i != 1 else "rife_traced_svg"}
        for i, t in enumerate((0.0, 0.25, 0.5))
    ])
    return result


def test_derived_skeleton_interpolates_every_target_without_marking_detection():
    from cv_experiment.schema3 import DataStatus, Vec3, default_sign_skeleton
    from scripts.demo_d01.video_pipeline.static_models import interpolate_targets

    first = default_sign_skeleton("ASL", "J")
    def shifted(point):
        return Vec3(point.x + 0.04, point.y + 0.08, point.z - 0.02)
    body = replace(first.body, **{f.name: shifted(getattr(first.body, f.name))
                                for f in fields(first.body) if f.name != "data_status"})
    second = replace(first, body=body, **{
        side: replace(getattr(first, side), landmarks=tuple(
            shifted(p) for p in getattr(first, side).landmarks))
        for side in ("left_hand", "right_hand")
    })
    middle = interpolate_targets(first, second, 0.5)
    for a, b in zip(first.all_points(), middle.all_points(), strict=True):
        assert (b.x-a.x, b.y-a.y, b.z-a.z) == pytest.approx((0.02, 0.04, -0.01))
    assert all(p.data_status == DataStatus.DEFAULT
               for p in (middle.body, middle.left_hand, middle.right_hand))


def test_original_key_and_interpolated_frame_have_distinct_editability(
    workspace, model_result, package
):
    from scripts.demo_d01.video_pipeline.static_models import load_model_preview

    store = workspace.frame_store
    original = store.select(model_result, 0, package)
    derived = store.select(model_result, 1, package)
    key = load_model_preview(store.load(original))
    middle = load_model_preview(store.load(derived))
    assert key["kind"] == "original" and key["can_edit"] and key["photo"].is_file()
    assert middle["kind"] == "interpolated" and not middle["can_edit"]
    assert middle["photo"] is None and middle["time_s"] == 0.25
    motion = read(package / "motion.json")
    assert sha(middle["mesh"]) == motion["frames"][1]["sha256"]
    assert "not re-detected" in middle["description"].lower()
    assert "not refitted" in middle["description"].lower()
    assert "fallback" in middle["description"].lower()


def test_incomplete_pose_remains_viewable_but_cannot_edit(workspace, model_result, package):
    from scripts.demo_d01.video_pipeline.static_models import load_model_preview

    folder = workspace.frame_store.select(model_result, 0, package)
    manifest = read(package / "manifest.json")
    state_path = package / manifest["keys"][0]["directory"] / "native-state.json"
    state = read(state_path)
    del state["hands"][0]["hand_pose"]
    write(state_path, state)
    manifest["files"][state_path.relative_to(package).as_posix()] = sha(state_path)
    write(package / "manifest.json", manifest)
    info = load_model_preview(workspace.frame_store.load(folder))
    assert info["kind"] == "original" and info["mesh"].is_file()
    assert not info["can_edit"]


def test_unavailable_timestamp_does_not_borrow_nearest_mesh(workspace, model_result, package):
    from scripts.demo_d01.video_pipeline.static_models import load_model_preview

    folder = workspace.frame_store.select(model_result, 1, package)
    data = workspace.frame_store.load(folder)
    data["source"]["source_time_s"] = 0.24
    with pytest.raises(ValueError, match="exact timestamp"):
        load_model_preview(data)


def test_static_model_tabs_are_readonly_and_photo_session_is_preserved(
    workspace, model_result, package, monkeypatch
):
    original = workspace.frame_store.select(model_result, 0, package)
    derived = workspace.frame_store.select(model_result, 1, package)
    before = {p: sha(p) for p in package.rglob("*") if p.is_file()}
    photo = workspace.editor.controller.state.image_path
    workspace.refresh_static_sources(derived)
    workspace.static_tabs.setCurrentIndex(1)
    panel = workspace.static_frame_panel
    panel.preview_models.click()
    assert workspace.static_tabs.currentIndex() == 0
    assert panel.models.isVisible() and panel.models.kind.text().startswith("Interpolated")
    assert not panel.edit_model.isEnabled()
    assert "Interpolated" in panel.models.tabs.tabText(0)
    assert "Interpolated" in panel.models.tabs.tabText(1)
    assert not panel.models.skeleton._edit_mode
    assert panel.models.mano.renderer.lights  # clear() must not leave a flat silhouette.
    panel.models.tabs.setCurrentIndex(1)
    assert panel.models.stack.currentWidget() is panel.models.mano
    monkeypatch.setattr(
        workspace, "open_video", lambda: pytest.fail("Read-only frame opened editor")
    )
    workspace.edit_static_frame_model()
    panel.edit_model.setEnabled(True)  # The handler enforces the gate independently of the UI.
    panel.edit_model.click()
    workspace.refresh_static_sources(original)
    assert panel.models.kind.text().startswith("Original") and panel.edit_model.isEnabled()
    assert panel.models.mano.renderer.lights
    assert "Saved" in panel.models.tabs.tabText(0)
    assert workspace.editor.controller.state.image_path == photo
    assert workspace.editor.studio is None  # Preview never opens an editable/fitting session.
    assert before == {p: sha(p) for p in before}


def test_corrupt_mesh_hides_old_model_and_disables_editing(workspace, model_result, package):
    folder = workspace.frame_store.select(model_result, 0, package)
    workspace.refresh_static_sources(folder)
    workspace.static_tabs.setCurrentIndex(0)
    workspace.show_static(0)
    panel = workspace.static_frame_panel
    assert panel.models.isVisible()
    mesh = package / read(package / "motion.json")["frames"][0]["file"]
    mesh.write_bytes(b"changed")
    panel.load(folder)
    panel.show_models()
    assert panel.stack.currentWidget() is panel.model_error
    assert not panel.edit_model.isEnabled() and "changed" in panel.model_error.text().lower()
