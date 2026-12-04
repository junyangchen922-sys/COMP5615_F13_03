"""Release gate; opt in with DEMO_REAL_IMAGE, DEMO_HAND_MODEL, DEMO_POSE_MODEL."""

import hashlib
import json
import os
from dataclasses import asdict
from pathlib import Path

import pytest
import pyvista as pv
from cv_experiment.processing import ComponentStatus, ProcessImageRequest, process_one_image
from cv_experiment.schema3 import load_sign_skeleton
from schema3_viewer.renderer import SkeletonRenderer


@pytest.mark.real_models
def test_real_photo_to_strict_sample_and_render(tmp_path, monkeypatch):
    names = ("DEMO_REAL_IMAGE", "DEMO_HAND_MODEL", "DEMO_POSE_MODEL")
    if not all(os.environ.get(name) for name in names):
        pytest.skip("real model gate requires explicit image and both model paths")
    image, hand, pose = (Path(os.environ[name]).resolve() for name in names)
    artifacts = Path(os.environ.get("DEMO_SMOKE_OUTPUT", str(tmp_path))) / "真实 输出"
    artifacts.mkdir(parents=True, exist_ok=True)
    # This also proves that strict Schema lookup does not depend on the launch cwd.
    monkeypatch.chdir(tmp_path)
    result = process_one_image(ProcessImageRequest(
        image, "BSL", "B", artifacts / "samples", hand, pose,
    ))
    assert result.components == ComponentStatus("detected", "detected", "detected")
    assert not result.completed_with_fallback
    assert {p.name for p in result.output_dir.iterdir()} == {
        "body.json", "left_hand.json", "right_hand.json"
    }
    assert load_sign_skeleton(result.output_dir / "body.json") == result.skeleton
    screenshot = artifacts / "real-model-preview.png"
    plotter = pv.Plotter(off_screen=True, window_size=[1000, 800])
    try:
        renderer = SkeletonRenderer(plotter)
        stats = renderer.render(result.skeleton)
        renderer.save_png(screenshot)
        assert stats.point_count == 50
        assert screenshot.stat().st_size > 1_000
    finally:
        plotter.close()
    report = {
        "image": str(image),
        "image_sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
        "components": asdict(result.components),
        "model_sha256": dict(result.model_sha256),
        "elapsed_ms": result.elapsed_ms,
        "output_dir": str(result.output_dir),
        "screenshot": str(screenshot),
    }
    (artifacts / "real-model-report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=True))
