"""Interpolation timing contracts; real RIFE inference is verified separately in Linux."""

import pytest

from tests.test_video_assets import source_video as source_video


def test_rife_plan_uses_source_times_and_keeps_exact_keys_and_endpoint_holds():
    from scripts.demo_d01.video_pipeline.rife import frame_plan

    plan = frame_plan([0, 0.04, 0.08, 0.2, 0.4, 0.64, 1.08, 1.28], [0.08, 0.4, 0.64, 1.08])
    assert plan[:3] == [(0, 0, 0.0)] * 3
    assert plan[3] == (0, 1, pytest.approx(0.375))
    assert plan[4] == (1, 1, 0.0)
    assert plan[5] == (2, 2, 0.0)
    assert plan[-2:] == [(3, 3, 0.0)] * 2
    with pytest.raises(ValueError):
        frame_plan([0, 0.3, 0.2], [0, 0.2])


def test_missing_rife_runtime_fails_without_using_hold_or_blend(tmp_path):
    from scripts.demo_d01.video_pipeline.rife import Rife

    with pytest.raises(ValueError, match="Configure rife_binary and rife_model"):
        Rife({"rife_binary": str(tmp_path / "missing"), "rife_model": str(tmp_path)})


def test_changed_rife_weights_are_rejected_before_execution(tmp_path):
    from scripts.demo_d01.video_pipeline.rife import Rife

    binary = tmp_path / "rife"
    binary.touch()
    for name in ("flownet.bin", "flownet.param"):
        (tmp_path / name).write_bytes(b"changed model")
    with pytest.raises(ValueError, match="pinned official v4.6"):
        Rife({"rife_binary": str(binary), "rife_model": str(tmp_path)})


def test_real_rife_and_svg_encoding_preserve_exact_key_paths_and_timestamps(
    source_video, tmp_path, monkeypatch, qapp
):
    from pathlib import Path
    from xml.etree import ElementTree as ET

    from scripts.demo_d01.common import config, read
    from scripts.demo_d01.video_pipeline.render import render_package
    from tests.test_video_assets import make_synthetic_package

    if not Path(config().get("rife_binary", "MISSING_RIFE")).is_file():
        pytest.skip("Real RIFE runtime is not configured")
    package = make_synthetic_package(source_video, tmp_path, monkeypatch, "dynamic")
    output = tmp_path / "rife-result"
    result = render_package(package, output, None, interpolation="rife")
    assert result["verification"]["decoded_frames"] == 4 and result["duration_s"] == 1
    assert read(output / "interpolation.json")["interpolated_frames"] == 1
    records = read(output / "frame-checks.json")
    assert [r["source_time_s"] for r in records] == [0, 0.25, 0.5, 0.75]
    assert records[1]["weight"] == 0.5 and records[1]["method"] == "rife_traced_svg"
    ns = "{http://www.w3.org/2000/svg}"
    root = ET.parse(output / result["svg"]).getroot()
    groups = [g for g in root if "motion-frame" in g.get("class", "")]
    assert len(groups) == 4 and not list(root.iter(ns + "image"))
    for index in (0, 2, 3):
        source = ET.parse(output / records[index]["svg"]).getroot()
        assert [p.attrib for p in groups[index].iter(ns + "path")] == [
            p.attrib for p in source.iter(ns + "path")
        ]
