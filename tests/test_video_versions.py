"""Persistent cache recovery. Synthetic fixtures do not establish MANO/AI acceptance."""

import shutil
from pathlib import Path

import pytest

from scripts.demo_d01.common import read, sha, write
from tests.test_video_assets import make_synthetic_package
from tests.test_video_assets import source_video as source_video
from tests.test_video_guidance import editor as editor


def test_restart_restores_existing_video_without_any_worker(
    qtbot, editor, source_video, monkeypatch, tmp_path
):
    from scripts.demo_d01.video_pipeline.dialog import VideoDialog
    from scripts.demo_d01.video_pipeline.render import render_package

    monkeypatch.setattr(
        "scripts.demo_d01.video_pipeline.dialog.config",
        lambda: {"output_root": str(tmp_path / "output")},
    )
    package = make_synthetic_package(source_video, tmp_path, monkeypatch, "dynamic")
    result = tmp_path / "result"
    render_package(package, result, None, interpolation="hold")
    original = sha(result / "asset.mp4")
    first = VideoDialog(editor)
    qtbot.addWidget(first)
    first.load_package(package)
    first.job_finished(tmp_path, {"status": "complete", "result": str(result)})
    first.close()
    monkeypatch.setattr(
        VideoDialog,
        "start",
        lambda *a, **kw: pytest.fail("Restoring a video must not start a worker"),
    )
    second = VideoDialog(editor)
    qtbot.addWidget(second)
    assert second.result == result
    assert second.package == package
    assert second.result_history.count() == 1
    assert second.visual.player.media.source().toLocalFile() == str(result / "asset.mp4")
    assert sha(result / "asset.mp4") == original
    second.close()


@pytest.fixture(scope="module")
def tiers(tmp_path_factory, qapp):
    import subprocess

    from scripts.demo_d01.video_pipeline.render import render_package

    root = tmp_path_factory.mktemp("version-assets")
    movie = root / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=128x128:rate=4:duration=4",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(movie),
        ],
        check=True,
        timeout=30,
    )
    directory = root / "fifteen"
    directory.mkdir()
    with pytest.MonkeyPatch.context() as patch:
        fifteen = make_synthetic_package(
            movie, directory, patch, "dynamic", key_times=[i / 4 for i in range(15)]
        )
    choices = {5: [0, 3, 6, 9, 14], 10: [0, 1, 3, 4, 6, 7, 9, 10, 12, 14], 15: list(range(15))}
    packages, results = {15: fifteen}, {}
    for count in (5, 10):
        package = root / str(count) / "package"
        shutil.copytree(fifteen, package)
        data = read(package / "manifest.json")
        data["keys"] = [data["keys"][i] for i in choices[count]]
        data["settings"]["key_count"] = count
        data["settings"]["label"] = f"fixture{count}"
        timeline = read(package / "timeline.json")
        timeline["key_times_s"] = [k["source_time_s"] for k in data["keys"]]
        write(package / "timeline.json", timeline)
        data["files"]["timeline.json"] = sha(package / "timeline.json")
        write(package / "manifest.json", data)
        packages[count] = package
    for lower, higher in ((5, 10), (10, 15)):
        prior, data = (
            read(packages[lower] / "manifest.json"),
            read(packages[higher] / "manifest.json"),
        )
        old = {key["source_time_s"] for key in prior["keys"]}
        for key in data["keys"]:
            if key["source_time_s"] in old:
                key["ai_provenance"]["reused_from"] = {"package": str(packages[lower])}
        write(packages[higher] / "manifest.json", data)
    for count, package in packages.items():
        result = package.parent / "result"
        render_package(package, result, None, interpolation="hold")
        results[count] = result
    return packages, results


def test_linked_legacy_versions_are_discovered_and_survive_restart(tiers, tmp_path):
    from scripts.demo_d01.video_pipeline.versions import VersionStore

    packages, results = tiers
    before = {
        count: sha(path / read(path / "manifest.json")["video"]) for count, path in results.items()
    }
    # Simulate exports made before input digests existed, without changing shared originals.
    legacy = tmp_path / "legacy"
    shutil.copytree(packages[15], legacy / "package")
    shutil.copytree(results[15], legacy / "result")
    manifest = read(legacy / "result/manifest.json")
    manifest.pop("input_identity")
    write(legacy / "result/manifest.json", manifest)
    store = VersionStore(tmp_path / "output")
    store.discover(legacy / "package")
    for count in (5, 10, 15):
        package = store.package_for(legacy / "package", count)
        assert package is not None
        assert store.result_for(package, "hold") is not None
    store.activate(legacy / "package", legacy / "result")
    restored = VersionStore(tmp_path / "output")
    assert restored.resume() == legacy / "package"
    assert {
        read(Path(entry["result"]) / "manifest.json")["settings"]["key_count"]
        for entry in restored.history(legacy / "package")
    } == {5, 10, 15}
    assert before == {
        count: sha(path / read(path / "manifest.json")["video"]) for count, path in results.items()
    }


def test_all_three_buttons_reuse_cached_videos_after_restart(
    qtbot, editor, tiers, monkeypatch, tmp_path
):
    from scripts.demo_d01.video_pipeline.dialog import VideoDialog

    packages, results = tiers
    monkeypatch.setattr(
        "scripts.demo_d01.video_pipeline.dialog.config",
        lambda: {"output_root": str(tmp_path / "output")},
    )
    monkeypatch.setattr(
        VideoDialog, "start", lambda *a, **kw: pytest.fail("A saved tier must not start a worker")
    )
    first = VideoDialog(editor)
    qtbot.addWidget(first)
    first.load_package(packages[15])
    for count in (5, 10, 15, 10, 5):
        first.visual.tiers[count].click()
        assert first.target_keys.currentData() == count
        assert first.visual.grid.count() == count
        assert first.result == results[count]
        assert "0 AI requests" in first.note.text()
    first.close()
    second = VideoDialog(editor)
    qtbot.addWidget(second)
    assert second.target_keys.currentData() == 5 and second.result == results[5]
    for count in (15, 10, 5):
        second.visual.tiers[count].click()
        assert second.result == results[count]
    second.close()


def test_fifteen_only_can_make_nested_five_and_ten_without_losing_mano(tiers, tmp_path):
    from scripts.demo_d01.video_pipeline.config import load_package
    from scripts.demo_d01.video_pipeline.render import render_package
    from scripts.demo_d01.video_pipeline.versions import VersionStore

    packages, _ = tiers
    store = VersionStore(tmp_path / "output")
    # No discovery: this library has only a fifteen-key package, no five/ten snapshot.
    store.remember(packages[15])
    ten = store.subset(packages[15], 10)
    five = store.package_for(ten, 5)
    original = load_package(packages[15])
    for path, count in ((five, 5), (ten, 10)):
        data = load_package(path, require_ai=True)
        assert len(data["keys"]) == count
        assert sha(path / "motion.json") == sha(packages[15] / "motion.json")
        assert data["camera"] == original["camera"] and data["models"] == original["models"]
        assert data["settings"]["diagnostic"] == original["settings"]["diagnostic"]
        assert all(sha(path / key["ai"]) == key["ai_sha256"] for key in data["keys"])
    a, b = load_package(five), load_package(ten)
    assert {k["source_time_s"] for k in a["keys"]} <= {k["source_time_s"] for k in b["keys"]}
    result = render_package(ten, tmp_path / "ten-result", None, interpolation="hold")
    assert result["settings"]["key_count"] == 10
    assert result["verification"]["decoded_frames"] == 16
    assert result["verification"]["source_timestamps_preserved"]
    assert result["ai_requests_during_render"] == 0


def test_partial_higher_tier_reuses_every_available_image_before_budgeting_new_ones(
    tiers, tmp_path
):
    from scripts.demo_d01.video_pipeline.usage import generation_plan
    from scripts.demo_d01.video_pipeline.versions import VersionStore

    packages, _ = tiers
    package = tmp_path / "partial"
    shutil.copytree(packages[15], package)
    data = read(package / "manifest.json")
    ready = {0, 1, 2, 3, 6, 9, 14}
    for index, key in enumerate(data["keys"]):
        if index not in ready:
            for name in ("ai", "ai_sha256", "ai_provenance", "alignment"):
                key.pop(name, None)
    write(package / "manifest.json", data)
    store = VersionStore(tmp_path / "output")
    store.remember(package)
    ten = store.subset(package, 10)
    plan = generation_plan(ten)
    assert (plan["total"], plan["reusable"], plan["new_images"]) == (10, 7, 3)


def test_changed_or_missing_movie_never_reuses_stale_cache(tiers, tmp_path):
    from scripts.demo_d01.video_pipeline.versions import VersionStore

    packages, results = tiers
    result = tmp_path / "copied-result"
    shutil.copytree(results[10], result)
    store = VersionStore(tmp_path / "output")
    store.remember_result(packages[10], result)
    assert store.result_for(packages[10], "hold") == result
    (result / read(result / "manifest.json")["video"]).write_bytes(b"broken video")
    assert store.result_for(packages[10], "hold") is None
    (result / read(result / "manifest.json")["video"]).unlink()
    assert store.result_for(packages[10], "hold") is None


def test_changed_reference_or_other_source_cannot_rebind_an_existing_result(tiers, tmp_path):
    from scripts.demo_d01.video_pipeline.versions import VersionStore

    packages, results = tiers
    package, result = tmp_path / "package", tmp_path / "result"
    shutil.copytree(packages[10], package)
    shutil.copytree(results[10], result)
    store = VersionStore(tmp_path / "output")
    store.remember_result(package, result)
    data = read(package / "manifest.json")
    key = data["keys"][0]
    ref = key["directory"] + "/photo.png"
    (package / ref).write_bytes(b"changed frozen reference")
    data["files"][ref] = key["references"]["photo.png"] = sha(package / ref)
    write(package / "manifest.json", data)
    assert store.result_for(package, "hold") is None
    store.discover(package)
    assert store.result_for(package, "hold") is None
    data["source_video_sha256"] = "another source"
    write(package / "manifest.json", data)
    assert store.package_for(packages[15], 10) is None


def test_missing_movie_rebuilds_locally_and_does_not_generate_images(
    qtbot, editor, tiers, monkeypatch, tmp_path
):
    from scripts.demo_d01.video_pipeline.dialog import VideoDialog

    packages, results = tiers
    package, result = tmp_path / "local/package", tmp_path / "local/result"
    shutil.copytree(packages[10], package)
    shutil.copytree(results[10], result)
    data = read(package / "manifest.json")
    for key in data["keys"]:
        key["ai_provenance"].pop("reused_from", None)
    write(package / "manifest.json", data)
    monkeypatch.setattr(
        "scripts.demo_d01.video_pipeline.dialog.config",
        lambda: {"output_root": str(tmp_path / "output")},
    )
    view = VideoDialog(editor)
    qtbot.addWidget(view)
    view.load_package(package)
    (result / read(result / "manifest.json")["video"]).unlink()
    calls = []
    monkeypatch.setattr(view, "start", lambda action, **args: calls.append((action, args)))
    view.request_count(10)
    assert len(calls) == 1 and calls[0][0] == "render"
    assert not view.generate_missing.isEnabled()
    view.close()


def test_reselecting_the_same_video_restores_five_without_native_or_ai_jobs(
    qtbot, editor, tiers, monkeypatch, tmp_path
):
    from scripts.demo_d01.video_pipeline.dialog import VideoDialog

    packages, results = tiers
    monkeypatch.setattr(
        "scripts.demo_d01.video_pipeline.dialog.config",
        lambda: {"output_root": str(tmp_path / "output")},
    )
    monkeypatch.setattr(
        VideoDialog, "start", lambda *a, **kw: pytest.fail("This video already has saved previews")
    )
    view = VideoDialog(editor)
    qtbot.addWidget(view)
    view.load_package(packages[15])
    source = read(Path(read(packages[15] / "manifest.json")["source_session"]) / "session.json")
    monkeypatch.setattr(
        "PySide6.QtWidgets.QFileDialog.getOpenFileName",
        lambda *a, **kw: (source["video"]["path"], ""),
    )
    view.choose_video()
    assert view.result == results[5] and view.target_keys.currentData() == 5
    view.close()


def test_corrupt_index_does_not_start_generation_or_overwrite_saved_metadata(
    qtbot, editor, monkeypatch, tmp_path
):
    from scripts.demo_d01.video_pipeline.dialog import VideoDialog

    root = tmp_path / "output"
    path = root / "video-assets/versions.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"{interrupted metadata")
    monkeypatch.setattr(
        "scripts.demo_d01.video_pipeline.dialog.config", lambda: {"output_root": str(root)}
    )
    monkeypatch.setattr(
        VideoDialog,
        "start",
        lambda *a, **kw: pytest.fail("Cannot generate while recovery is unavailable"),
    )
    view = VideoDialog(editor)
    qtbot.addWidget(view)
    view.request_count(10)
    assert "Saved versions are unavailable" in view.note.text()
    assert path.read_bytes() == b"{interrupted metadata"
    view.close()
