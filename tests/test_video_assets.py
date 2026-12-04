"""Video input and export requirements; synthetic fixtures are not MANO/AI acceptance."""

from xml.etree import ElementTree as ET

import pytest

from scripts.demo_d01.video_pipeline.config import Settings
from scripts.demo_d01.video_pipeline.svg_animation import write_animation
from scripts.demo_d01.video_pipeline.video import validate_selection


def test_static_needs_exactly_one_frame_and_dynamic_needs_ordered_times():
    assert validate_selection([1.2], "static", 3) == [1.2]
    assert validate_selection([0, 1, 2], "dynamic", 3) == [0, 1, 2]
    for values, mode in [
        ([], "static"),
        ([0, 1], "static"),
        ([1], "dynamic"),
        ([1, 1], "dynamic"),
        ([2, 1], "dynamic"),
        ([float("nan")], "static"),
        ([-1], "static"),
        ([3], "static"),
    ]:
        with pytest.raises(ValueError):
            validate_selection(values, mode, 3)


def test_static_settings_do_not_require_multiple_ai_keys():
    assert Settings().key_count == 5
    assert Settings(mode="static", key_count=1).key_count == 1
    with pytest.raises(ValueError):
        Settings(mode="static", key_count=3)


def test_ai_keys_keep_turn_times_and_full_source_timeline():
    from scripts.demo_d01.video_pipeline.config import frame_times, key_schedule

    assert Settings(key_count=6).key_count == 6
    assert key_schedule([0.08, 0.4, 0.56, 0.64, 0.72, 1.08], 1.32) == [
        0, 0.4, 0.56, 0.64, 0.72, 1.08
    ]
    for times in ([0.2, 0.2], [0.4, 0.2], [0, 1.32], [float("nan"), 1]):
        with pytest.raises(ValueError):
            key_schedule(times, 1.32)
    assert {0, 0.16, 0.24, 0.32, 0.68} <= set(
        frame_times(0.68, 12, [0, 0.16, 0.24, 0.32, 0.68])
    )


def test_motion_suggestions_include_the_turn_instead_of_only_endpoints():
    import numpy as np

    from scripts.demo_d01.video_pipeline.video import turning_keys

    times = [0, 0.1, 0.2, 0.3, 0.4]
    points = np.array([[0, 0], [1, 0], [1, 2], [0, 2], [0, 1]], dtype=float)
    keys = turning_keys(times, points, [0, 4], 3)
    assert set(keys) == {1, 2, 3}


def test_default_five_keys_cover_endpoints_turns_and_straight_motion():
    import numpy as np

    from scripts.demo_d01.video_pipeline.video import planned_keys

    times = np.arange(9) / 25
    straight = np.column_stack([times, times * 0])
    keys = planned_keys(times, straight)
    assert keys == [0, 2, 4, 6, 8]
    turn = straight.copy()
    turn[3, 1] = 2
    keys = planned_keys(times, turn, [1])
    assert len(keys) == 5 and {0, 1, 3, 8} <= set(keys)
    assert planned_keys(times[:3], straight[:3]) == [0, 1, 2]
    assert set(planned_keys(times, straight, [1, 2, 3, 5])) >= {1, 2, 3, 5}


def test_manual_key_count_can_exceed_eight_without_discarding_existing_keys():
    import numpy as np

    from scripts.demo_d01.video_pipeline.video import planned_keys

    times = np.arange(33) / 25
    points = np.column_stack([times, times * 0])
    existing = [0, 4, 8, 12, 16, 20, 24, 28, 32]
    assert Settings(key_count=13).key_count == 13
    assert validate_selection(times.tolist(), "dynamic", 1.32) == times.tolist()
    keys = planned_keys(times, points, existing, count=13)
    assert len(keys) == 13 and set(existing) <= set(keys)
    assert planned_keys(times, points, existing) == existing


def test_five_ten_fifteen_presets_add_only_missing_keys_and_never_delete_on_downgrade():
    import numpy as np

    from scripts.demo_d01.video_pipeline.video import planned_keys

    times = np.arange(33) / 25
    points = np.column_stack([np.sin(times * 4), np.cos(times * 4)])
    saved = []
    for count in (5, 10, 15):
        expanded = planned_keys(times, points, saved, count)
        assert len(expanded) == count and set(saved) <= set(expanded)
        assert len(set(expanded) - set(saved)) == 5
        saved = expanded
    assert planned_keys(times, points, saved, 5) == saved
    manual = list(range(1, 16))  # Lowering the target must not add endpoints either.
    assert planned_keys(times, points, manual, 5) == manual
    assert len(planned_keys(times[:8], points[:8], count=15)) == 8


def test_video_encoding_preserves_irregular_pts_and_last_frame_duration(tmp_path):
    import json
    import shutil
    import subprocess

    from PIL import Image

    from scripts.demo_d01.video_pipeline.encoding import encode_timed

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("Timestamp test requires ffmpeg and ffprobe")
    for i in range(4):
        Image.new("RGB", (128, 128), (i * 60, 30, 150)).save(tmp_path / f"frame-{i:06d}.png")
    movie = tmp_path / "timed.mp4"
    times, duration = [0, 0.040123, 0.120234, 0.200345], 0.280456
    encode_timed(tmp_path, movie, times, duration)
    probe = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_frames",
        "-show_format", "-show_entries", "frame=best_effort_timestamp_time:format=duration",
        "-of", "json", str(movie),
    ]))
    assert [float(f["best_effort_timestamp_time"]) for f in probe["frames"]] == pytest.approx(
        times, abs=0.000002
    )
    assert float(probe["format"]["duration"]) == pytest.approx(duration, abs=0.000002)


def test_svg_animation_contains_vectors_and_original_frame_timing(tmp_path):
    frames = []
    for i in range(3):
        path = tmp_path / f"{i}.svg"
        path.write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
            f'<path d="M {i} 0 L 1 1" stroke="currentColor"/></svg>'
        )
        frames.append(path)
    output = tmp_path / "motion.svg"
    write_animation(frames, [0, 0.1, 0.2], 0.3, output)
    root = ET.parse(output).getroot()
    assert not any(e.tag.endswith(("image", "script")) for e in root.iter())
    assert len(list(root.iter("{http://www.w3.org/2000/svg}path"))) == 3
    assert len(list(root.iter("{http://www.w3.org/2000/svg}animate"))) == 3
    assert "currentColor" in output.read_text()
    with pytest.raises(ValueError):
        write_animation(frames, [0, 0.1, 0.1], 0.3, tmp_path / "bad.svg")


def test_mano_rotation_interpolation_keeps_complete_rotations():
    import numpy as np
    from scipy.spatial.transform import Rotation

    from scripts.demo_d01.video_pipeline.mano_native import rotation_at

    a = np.tile(np.eye(3), (16, 1, 1))
    b = np.tile(Rotation.from_euler("z", 90, degrees=True).as_matrix(), (16, 1, 1))
    middle = rotation_at([0, 1], np.stack([a, b]), 0.5)
    np.testing.assert_allclose(
        middle @ middle.swapaxes(-1, -2), np.eye(3)[None].repeat(16, 0), atol=1e-12
    )
    np.testing.assert_allclose(
        middle[0], Rotation.from_euler("z", 45, degrees=True).as_matrix(), atol=1e-12
    )
    np.testing.assert_allclose(rotation_at([0], a[None], 0), a)


def test_mano_identity_survives_detector_hand_order_changes():
    import numpy as np

    from scripts.demo_d01.video_pipeline.motion import validate_state

    hands = [
        {
            "side": side,
            "betas": [0] * 10,
            "hand_pose": np.tile(np.eye(3), (15, 1, 1)).tolist(),
            "global_orient": np.eye(3)[None].tolist(),
        }
        for side in ("left", "right")
    ]
    state = {
        "schema": "demo-mano-edit-v1",
        "scene_convention": "schema3-signer-right-up-away",
        "asset_sha256": "fixture-model",
        "hands": hands,
    }
    assert validate_state(state) == ["right", "left"]
    state["hands"] = hands[::-1]
    assert validate_state(state) == ["right", "left"]
    state["hands"][0]["global_orient"][0][0][0] = 2
    with pytest.raises(ValueError, match="rotation"):
        validate_state(state)


def test_dynamic_export_rejects_identical_geometry(tmp_path, monkeypatch):
    from types import SimpleNamespace

    import numpy as np

    from scripts.demo_d01.video_pipeline.pipeline import check_motion

    scene = SimpleNamespace(
        snapshot=lambda: 0,
        rollback=lambda index: None,
        to_dict=lambda: {"same": True},
        vertices=lambda hand: np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]]),
        hands=[SimpleNamespace(hand=SimpleNamespace(mesh=SimpleNamespace(faces=[[0, 1, 2]])))],
        arrays={},
    )
    monkeypatch.setattr(
        "scripts.demo_d01.mano_bridge.collision_report",
        lambda arrays: {"hands": {}, "interhand": {"strict_count": 0}},
    )
    with pytest.raises(ValueError, match="No pose or placement change"):
        check_motion(scene, [0, 1], [0], tmp_path / "checks.json")


@pytest.fixture
def source_video(tmp_path):
    import shutil
    import subprocess

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("Real video decode test requires ffmpeg and ffprobe")
    target = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=128x128:rate=4:duration=1",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(target),
        ],
        check=True,
        timeout=30,
    )
    return target


def test_real_video_import_extract_and_source_mutation(source_video, tmp_path):
    from PIL import Image

    from scripts.demo_d01.video_pipeline.video import extract_frame, import_video

    session = tmp_path / "session"
    data = import_video(source_video, session, "static")
    assert data["video"]["frame_times"] == [0, 0.25, 0.5, 0.75]
    frame = extract_frame(session, 0.51)
    assert frame["time_s"] == 0.5 and frame["source_frame"] == 2
    with Image.open(frame["path"]) as im:
        assert im.size == (128, 128) and im.format == "PNG"
    source_video.write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        extract_frame(session, 0)


def test_incomplete_mano_preview_cannot_be_saved_as_video_key(source_video, tmp_path):
    from scripts.demo_d01.common import read, write
    from scripts.demo_d01.video_pipeline.motion import save_key
    from scripts.demo_d01.video_pipeline.video import extract_frame, import_video

    session, preview = tmp_path / "session", tmp_path / "preview"
    import_video(source_video, session, "static")
    frame = extract_frame(session, 0)
    write(preview / "job.json", {"photo": {"original_sha256": frame["sha256"]}})
    write(preview / "status.json", {"status": "adjustment_rejected", "geometry_accepted": False})
    with pytest.raises(ValueError, match="complete MANO preview"):
        save_key(session, frame, preview)
    assert read(session / "session.json")["keys"] == []


def test_missing_native_environment_cannot_fake_a_prepared_package(tmp_path, monkeypatch):
    from scripts.demo_d01.common import write
    from scripts.demo_d01.video_pipeline.motion import bake_session

    monkeypatch.setattr("scripts.demo_d01.video_pipeline.motion.config", lambda: {})
    session = tmp_path / "session"
    write(
        session / "session.json",
        {"mode": "static", "keys": [{"time_s": 0, "files": {}}], "video": {"duration_s": 1}},
    )
    with pytest.raises(ValueError, match="licensed mano_models"):
        bake_session(session, tmp_path / "bake", 24)
    assert not (tmp_path / "bake" / "motion.json").exists()


def make_synthetic_package(source_video, tmp_path, monkeypatch, mode, key_times=None):
    """Only native geometry is injected. Decode, prepare, rasterize and encode are real."""
    import numpy as np
    from PIL import Image, ImageDraw
    from PySide6.QtWidgets import QApplication

    from scripts.demo_d01.common import read, sha, write
    from scripts.demo_d01.video_pipeline import pipeline
    from scripts.demo_d01.video_pipeline.video import extract_frame, import_video

    app = QApplication.instance() or QApplication([])
    assert app is not None
    session = tmp_path / "session"
    import_video(source_video, session, mode)
    data = read(session / "session.json")
    times = key_times if key_times is not None else ([0] if mode == "static" else [0, 0.5])
    for i, time in enumerate(times):
        frame = extract_frame(session, time)
        folder = session / f"synthetic-key-{i}"
        folder.mkdir()
        # Clearly labelled synthetic geometry, never a substitute in application code.
        write(folder / "native-state.json", {"synthetic_test_fixture": True})
        import shutil

        shutil.copyfile(frame["path"], folder / "photo.png")
        data["keys"].append({"time_s": time, "directory": folder.name})
    write(session / "session.json", data)

    def synthetic_bake(_session, output, fps, *, calibration_time_s=None):
        output.mkdir()
        (output / "geometry").mkdir()
        vertices = np.array(
            [[-0.035, -0.035, 0], [0.035, -0.035, 0], [0.035, 0.035, 0], [-0.035, 0.035, 0]]
        )
        faces = np.array([[0, 1, 2], [0, 2, 3]])
        weights = np.zeros((4, 16))
        weights[:, 0] = 1
        records = []
        sampled = [0] if mode == "static" else sorted({
            0, 0.25, 0.5, *[k["time_s"] for k in read(_session / "session.json")["keys"]]
        })
        for index, time_s in enumerate(sampled):
            v = vertices + [time_s * 0.02, 0, 0]
            path = output / "geometry" / f"{index}.npz"
            np.savez_compressed(
                path, vertices_0=v, raw_vertices_0=v, faces_0=faces, weights_0=weights
            )
            records.append(
                {"file": path.relative_to(output).as_posix(), "sha256": sha(path), "time_s": time_s}
            )
        motion = {
            "schema": "mano-mesh-motion/1",
            "sides": ["right"],
            "frames": records,
            "model_sha256": "synthetic-test-fixture-not-MANO",
            "mode": mode,
            "key_frames": [int(k["time_s"] * 4) for k in read(_session / "session.json")["keys"]],
            "synthetic_test_fixture": True,
            "calibration_source_time_s": calibration_time_s,
        }
        write(output / "motion.json", motion)
        return motion

    monkeypatch.setattr(pipeline, "bake_session", synthetic_bake)
    package = tmp_path / "package"
    camera = {
        "position": [0.0, 0.0, 3.0],
        "focal_point": [0.0, 0.0, 0.0],
        "view_up": [0.0, 1.0, 0.0],
        "parallel_scale": 0.1,
    }
    prepared = pipeline.prepare_package(
        package,
        session,
        camera,
        settings=Settings(
            mode=mode, key_count=len(times), fps=4, size=128, working_size=128,
            interpolation="hold",
        ),
    )
    for key in prepared["keys"]:
        image = Image.new("RGB", (128, 128), "white")
        draw = ImageDraw.Draw(image)
        draw.line((55 + key["frame"] * 3, 55, 70, 65), fill="black", width=2)
        path = tmp_path / f"illustration-{key['frame']}.png"
        image.save(path)
        pipeline.attach_image(
            package,
            key["frame"],
            path,
            aligned_interiors=True,
            provenance={"kind": "synthetic_test_ink", "real_ai_requests": 0},
        )
    return package


@pytest.mark.parametrize("change_reference", [False, True])
def test_adding_key_reuses_only_unchanged_illustrations(
    source_video, tmp_path, monkeypatch, qapp, change_reference
):
    import shutil

    from PIL import Image

    from scripts.demo_d01.common import read, sha, write
    from scripts.demo_d01.video_pipeline.pipeline import prepare_package
    from scripts.demo_d01.video_pipeline.video import extract_frame

    previous = make_synthetic_package(source_video, tmp_path, monkeypatch, "dynamic")
    old = read(previous / "manifest.json")
    old_hashes = {k["source_time_s"]: sha(previous / k["ai"]) for k in old["keys"]}
    session = tmp_path / "session"
    data = read(session / "session.json")
    extra = session / "extra-key"
    extra.mkdir()
    write(extra / "native-state.json", {"synthetic_test_fixture": True})
    frame = extract_frame(session, 0.25)
    shutil.copyfile(frame["path"], extra / "photo.png")
    data["keys"].insert(1, {"time_s": 0.25, "directory": extra.name})
    if change_reference:
        photo = session / data["keys"][0]["directory"] / "photo.png"
        Image.new("RGB", (128, 128), "red").save(photo)
    write(session / "session.json", data)
    result = prepare_package(
        tmp_path / "expanded", session, old["camera"],
        settings=Settings(key_count=3, fps=4, size=128, working_size=128),
        reuse_package=previous,
    )
    assert result["reused_ai_keys"] == (1 if change_reference else 2)
    assert not result["keys"][1].get("ai")
    for key in result["keys"]:
        if key.get("ai"):
            assert sha(tmp_path / "expanded" / key["ai"]) == old_hashes[key["source_time_s"]]
            assert key["ai_provenance"]["reused_from"]["ai_sha256"] == key["ai_sha256"]
    assert {k["source_time_s"]: sha(previous / k["ai"]) for k in old["keys"]} == old_hashes


def test_successive_upgrades_keep_original_scale_anchor_when_adding_earlier_frame(
    source_video, tmp_path, monkeypatch, qapp
):
    import shutil

    from scripts.demo_d01.common import read, sha, write
    from scripts.demo_d01.video_pipeline.pipeline import attach_image, prepare_package
    from scripts.demo_d01.video_pipeline.video import extract_frame

    previous = make_synthetic_package(
        source_video, tmp_path, monkeypatch, "dynamic", key_times=[0.25, 0.5]
    )
    data = read(previous / "manifest.json")
    original_hashes = {k["source_time_s"]: sha(previous / k["ai"]) for k in data["keys"]}
    session = tmp_path / "session"
    for count, timestamp in ((3, 0), (4, 0.75)):
        state = read(session / "session.json")
        folder = session / f"extra-{count}"
        folder.mkdir()
        write(folder / "native-state.json", {"synthetic_test_fixture": True})
        frame = extract_frame(session, timestamp)
        shutil.copyfile(frame["path"], folder / "photo.png")
        state["keys"].append({"time_s": timestamp, "directory": folder.name})
        state["keys"].sort(key=lambda k: k["time_s"])
        write(session / "session.json", state)
        target = tmp_path / f"upgrade-{count}"
        result = prepare_package(
            target, session, data["camera"],
            settings=Settings(key_count=count, fps=4, size=128, working_size=128),
            reuse_package=previous,
        )
        assert result["reused_ai_keys"] == count - 1
        assert read(target / "motion.json")["calibration_source_time_s"] == 0.25
        for key in result["keys"]:
            if key["source_time_s"] in original_hashes:
                assert sha(target / key["ai"]) == original_hashes[key["source_time_s"]]
        missing = next(k for k in result["keys"] if not k.get("ai"))
        attach_image(target, missing["frame"], previous / data["keys"][0]["ai"])
        previous, data = target, read(target / "manifest.json")


@pytest.mark.parametrize("mode", ["static", "dynamic"])
def test_synthetic_geometry_real_video_to_required_files(
    source_video, tmp_path, monkeypatch, mode, qapp
):
    import numpy as np
    from PIL import Image

    from scripts.demo_d01.common import read
    from scripts.demo_d01.video_pipeline.pipeline import freeze_package
    from scripts.demo_d01.video_pipeline.render import render_package

    package = make_synthetic_package(source_video, tmp_path, monkeypatch, mode)
    snapshot = tmp_path / "snapshot"
    freeze_package(package, snapshot)
    output = tmp_path / "result"
    result = render_package(snapshot, output, None)
    assert result["publication_ready"] is False and result["ai_requests_during_render"] == 0
    with Image.open(output / result["jpeg"]) as image:
        assert image.format == "JPEG" and image.size == (128, 128)
        assert np.asarray(image).min() < 100
    assert (output / result["svg"]).is_file()
    assert list((output / "keyframes").glob("*/final.svg"))
    if mode == "static":
        assert result["video"] is None and not list(output.glob("*.mp4"))
        from scripts.demo_d01.common import sha

        key_svg = next((output / "keyframes").glob("*/final.svg"))
        assert sha(output / result["svg"]) == sha(key_svg)
    else:
        assert (output / result["video"]).is_file()
        assert result["verification"]["decoded_frames"] == 4
        assert result["verification"]["fps"] == 4
        root = ET.parse(output / result["svg"]).getroot()
        assert len(list(root.iter("{http://www.w3.org/2000/svg}animate"))) == 2
        assert result["duration_s"] == 1
        ns = "{http://www.w3.org/2000/svg}"
        groups = [g for g in root if "motion-frame" in g.get("class", "")]
        traced_keys = sorted((output / "keyframes").glob("*/final.svg"))
        for group, key_svg in zip(groups, traced_keys, strict=True):
            traced = ET.parse(key_svg).getroot()
            assert [p.attrib for p in group.iter(ns + "path")] == [
                p.attrib for p in traced.iter(ns + "path")
            ]
        assert read(output / "verification.json")["last_frame_png_mae"] < 4
    with pytest.raises(FileExistsError):
        render_package(snapshot, output, None)


def test_tampered_baked_frame_and_reference_block_export(source_video, tmp_path, monkeypatch, qapp):
    from scripts.demo_d01.common import read
    from scripts.demo_d01.video_pipeline.config import load_package
    from scripts.demo_d01.video_pipeline.motion import ManoScene

    package = make_synthetic_package(source_video, tmp_path, monkeypatch, "static")
    motion = read(package / "motion.json")
    frame = package / motion["frames"][0]["file"]
    frame.write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="changed"):
        ManoScene(package)
    with pytest.raises(ValueError, match="changed"):
        load_package(package)


def test_collapsed_surface_still_fails_with_nonblocking_intersection_diagnostics(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import numpy as np
    from scripts.demo_d01.video_pipeline.pipeline import check_motion

    scene = SimpleNamespace(
        snapshot=lambda: 0, rollback=lambda index: None,
        to_dict=lambda: {"same": True}, vertices=lambda hand: np.zeros((3, 3)),
        hands=[SimpleNamespace(hand=SimpleNamespace(mesh=SimpleNamespace(faces=[[0, 1, 2]])))],
        arrays={},
    )
    monkeypatch.setattr("scripts.demo_d01.mano_bridge.collision_report", lambda arrays: {
        "hands": {}, "interhand": {"strict_count": 0},
    })
    with pytest.raises(ValueError, match="collapsed surface"):
        check_motion(scene, [0], [0], tmp_path / "checks.json", diagnostic=True)
