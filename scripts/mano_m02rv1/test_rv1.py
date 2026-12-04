"""Focused fixtures and regression checks, never anatomical validation."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bootstrap import OUT, ROOT, read, sha
from repair import grouped_fallback, parse_paths, white_closures
from smooth_trace import make_svg


def fixtures():
    g = np.full((64, 64), 255, np.uint8)
    g[8:56, 8:56] = 0
    g[20:44, 20:44] = 255
    return g


def test_clear_open_gap_closure_detected():
    g = fixtures()
    g[8:22, 30:33] = 255
    b = g.copy()
    b[15:17, 30:33] = 0
    assert white_closures(g, g, b)
    assert not white_closures(g, g, g)


def test_clear_closed_hole_not_opened():
    g = fixtures()
    assert not white_closures(g, g, g, association=1.5)


def test_diagonal_gray_connection_is_not_assumed_semantic_truth():
    g = np.full((32, 32), 255, np.uint8)
    g[8:24, 8:24] = 0
    g[12:20, 12:20] = 255
    for i in range(8, 13):
        g[i, i] = 190
    import cv2

    a = (g >= 200).astype("uint8")
    b = (g >= 160).astype("uint8")
    assert (
        cv2.connectedComponents(a, connectivity=8)[0]
        != cv2.connectedComponents(b, connectivity=8)[0]
    )
    assert not white_closures(g, g, g)


def test_separate_short_lines_unchanged_without_trigger():
    g = np.full((32, 32), 255, np.uint8)
    g[10:12, 8:14] = 0
    g[10:12, 16:22] = 0
    assert not white_closures(g, g, g)
    svg = make_svg(
        "M 8,10 L 14,10 L 14,12 L 8,12 Z M 16,10 L 22,10 L 22,12 L 16,12 Z",
        {"publication_ready": False},
    )
    parsed = parse_paths(svg, 1)
    source = [np.array([start] + [q[-1].tolist() for _, q in seg]) for start, seg in parsed]
    result, rec = grouped_fallback(svg, source, [], 512)
    a, b = parse_paths(svg, 1), parse_paths(result, 1)
    for (_, x), (_, y) in zip(a, b, strict=True):
        for (op, p), (op2, q) in zip(x, y, strict=True):
            assert op == op2 and np.array_equal(p, q)
    assert not any(rec["modified_segments"])


def test_detection_translation_equivariance():
    g = fixtures()
    g[8:22, 30:33] = 255
    b = g.copy()
    b[15:17, 30:33] = 0
    e = white_closures(g, g, b)[0]
    shifted = np.pad(g, ((3, 4), (5, 6)), constant_values=255)
    f = np.pad(b, ((3, 4), (5, 6)), constant_values=255)
    e2 = white_closures(shifted, shifted, f)[0]
    assert np.allclose(np.array(e2["center"]) - e["center"], [5, 3])


def test_actual_locality_and_movement_budget():
    m = read(OUT / "candidate-2/manifest.json")
    old = parse_paths((OUT / "replay-B/candidate-0.svg").read_text(encoding="utf8"), 4)
    new = parse_paths((OUT / "candidate-2/candidate.svg").read_text(encoding="utf8"), 4)
    for i, changes in enumerate(m["modified_segments"]):
        if not changes:
            for (op, p), (op2, q) in zip(old[i][1], new[i][1], strict=True):
                assert op == op2 and np.array_equal(p, q)
    assert m["nodes_after"] <= m["nodes_before"] * 1.5
    assert all(x["sampled_displacement_px"] <= 1 for x in m["changes"] if x["fallback_applied"])
    assert any(not x["fallback_applied"] for x in m["changes"])


def test_frozen_png_and_no_roi_in_repair():
    p = read(ROOT / "scripts/mano_m02rv1/protocol.json")
    assert sha(ROOT / p["input"]) == p["input_sha256"]
    source = (ROOT / "scripts/mano_m02rv1/repair.py").read_text(encoding="utf8")
    assert "targets_diagnostic_only" not in source and "844" not in source and "1172" not in source
