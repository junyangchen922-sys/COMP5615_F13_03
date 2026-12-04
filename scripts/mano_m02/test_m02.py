# ruff: noqa: E402
"""M02 contract tests; synthetic marks are tests, never experiment candidates."""

import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import OUT, ROOT, read, sha
from curves import fit
from line_readability.freeze import raster_faces
from smooth_trace import trace

from scripts.g01b.client import GateError, build_request, preflight
from scripts.g01b.trace import inspect_svg


def test_closed_curve_is_real_cubic_and_bounded():
    t = np.linspace(0, 2 * np.pi, 160)
    p = np.column_stack([50 + 30 * np.cos(t), 50 + 20 * np.sin(t)])
    command, info, samples = fit(p, error=0.6, sigma=0.25)
    assert "C" in command and command.endswith(" Z") and not info["fallback"]
    assert info["max_sampled_error"] <= 0.6 and np.linalg.norm(samples[0] - samples[-1]) < 1e-8


def test_frontmost_triangles_do_not_use_static_face_order():
    q = np.array([[10, 10], [400, 10], [10, 400]] * 2, float)
    v = np.column_stack([q, np.r_[np.ones(3) * 2, np.ones(3)]])
    f = np.array([[0, 1, 2], [3, 4, 5]])
    z, owner = raster_faces(q, v, f, np.array([0, 0, 1]), 64)
    assert owner[5, 5] == 1 and abs(z[5, 5] - 1) < 1e-9
    z, owner = raster_faces(q, v, f[::-1], np.array([0, 0, 1]), 64)
    assert owner[5, 5] == 0


def test_frozen_complete_pose_and_projection():
    for c in read(OUT / "frozen-v01/protocol.json")["cases"]:
        p = OUT / "frozen-v01" / c["id"]
        m = read(p / "manifest.json")
        d = np.load(p / "input.npz")
        old = np.load(ROOT / c["source"])
        for k in ["hand_pose", "global_orient", "raw_vertices", "faces", "betas"]:
            np.testing.assert_array_equal(d[k], old[k])
        assert np.all(d["betas"] == 0) and d["hand_pose"].shape == (15, 3, 3)
        crop = m["photo_crop"]
        np.testing.assert_allclose(
            d["projected"],
            (old["projected_vertices"] - crop["original_origin"]) * crop["canvas_scale"],
        )
        assert sha(p / "input.npz") == m["frozen_arrays_sha256"]


def test_references_are_current_MANO_not_old_model():
    for c in ["open", "point", "stress"]:
        p = OUT / "references-v02" / c
        m = read(p / "prepared.json")
        build_request(p, read(p / "config.json"))
        assert sha(p / "shaded.png") == sha(OUT / "direct-v03" / c / "shaded.png")
        assert sha(p / "structure.png") == sha(OUT / "direct-v03" / c / "02-structure.png")
        assert m["generate_allowed"] == (c != "stress")


def test_free_gate_never_infers_account_entitlement():
    cfg = read(ROOT / "scripts/g01b/config.json")
    with pytest.raises(GateError):
        preflight(
            cfg,
            None,
            {"DASHSCOPE_API_KEY": "unit-test-placeholder", "DASHSCOPE_REGION": "singapore"},
        )


def test_sparse_ink_and_no_bitmap_contract(tmp_path):
    im = Image.new("RGB", (1024, 1024), "white")
    d = ImageDraw.Draw(im)
    d.ellipse((150, 150, 310, 350), outline="black", width=7)
    d.line((360, 180, 365, 470), fill="black", width=4)
    d.line((375, 180, 390, 450), fill="black", width=3)
    source = tmp_path / "fixture.png"
    im.save(source)
    trace(source, tmp_path / "result", read(HERE / "trace-v04.json"), {"synthetic_fixture": True})
    result = read(tmp_path / "result/manifest.json")
    assert result["attempts"][-1]["topology_pass"]
    assert not result["attempts"][-1]["merged_component_ids"]
    check = inspect_svg((tmp_path / "result/final.svg").read_text())
    assert check["currentColor"] and not check["embedded_raster"]


def test_blank_rejected_without_final(tmp_path):
    src = tmp_path / "blank.png"
    Image.new("RGB", (1024, 1024), "white").save(src)
    with pytest.raises(ValueError):
        trace(src, tmp_path / "out", read(HERE / "trace-v04.json"), {"synthetic_fixture": True})
    assert not (tmp_path / "out/final.svg").exists()


def test_no_details_disguised_as_validated_assets():
    for c in ["open", "point", "stress"]:
        p = OUT / "direct-v03" / c
        m = read(p / "manifest.json")
        assert (
            not m["details_fallback"]
            and m["details_status"] == "not_available_MANO_validated_anchors"
        )
        assert (p / "03-details-unavailable.svg").read_bytes() == (p / "04-final.svg").read_bytes()
        assert inspect_svg((p / "04-final.svg").read_text())["publication_ready"] is False


def test_true_collision_lines_not_anatomical_structure():
    d = read(OUT / "direct-v03/point/boundary-diagnostics.json")
    assert d["classification_counts"]["actual-intersection-not-anatomical-boundary"] > 0
    assert read(OUT / "direct-v03/point/manifest.json")["intersections_not_repaired"] is True
