"""Focused regression tests; visual acceptance is deliberately not automated."""

import sys, json
from pathlib import Path
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/pose_depth_illustration"))
from depth import RelativeProblem, Experiment, solve, read, sha, load_case, load_rig, SIDES
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from pose_phase1.rig import CompletePose

P = ROOT / "output/pose-depth-illustration"


@pytest.fixture(scope="module")
def setup():
    a = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
    r = load_rig(a, "left", ROOT / "output/pose-phase0/native/extraction.json")
    pts = load_case(a, "E_05")[2]["left"]
    return a, r, pts


def test_relative_z_gauge_and_analytic_jacobian(setup):
    _, r, p = setup
    c = p - p[0]
    pr = RelativeProblem(r, c, np.tile([1, 1, 0.1], (21, 1)), None, Experiment())
    x = pr.initial_parameters()
    j = pr.jacobian(x)
    eps = 1e-6
    numeric = np.column_stack(
        [
            (pr.residual(x + np.eye(pr.n)[i] * eps) - pr.residual(x - np.eye(pr.n)[i] * eps))
            / (2 * eps)
            for i in range(pr.n)
        ]
    )
    assert np.max(abs(j - numeric)) < 2e-4
    y = x.copy()
    y[2] += 91
    assert np.max(abs(pr.residual(x) - pr.residual(y))) < 1e-8
    assert np.max(abs(j[:, 2])) < 1e-10


def test_absolute_wrist_depth_cannot_change_pose(setup):
    _, r, p = setup
    a, da = solve(r, p, 1.0879283135)
    q = p.copy()
    q[:, 2] += 0.4321
    b, db = solve(r, q, 1.0879283135)
    assert np.max(abs(a - b)) < 1e-6
    assert not da["absolute_wrist_z_used"] and not db["absolute_wrist_z_used"]


@pytest.mark.parametrize("side", SIDES)
def test_bound_resource_has_no_anatomical_fallback(setup, side):
    a, _, _ = setup
    m = getattr(a, side + "_mesh")
    data = read(P / "standard-curves.json")
    rows = data["hands"][side]
    for c in rows:
        for pt in c["anchors"]:
            assert m.face_regions[pt["triangle"]] == c["region"]
            b = np.array(pt["barycentric"])
            assert min(b) >= -1e-10 and max(b) <= 1 + 1e-10 and abs(b.sum() - 1) < 1e-10
        assert c["max_bind_step_m"] <= 0.009
    assert data["fallback"].startswith("none")
    assert any(c["kind"] == "nail" for c in rows)


def test_native_fixed_pose_not_reconstructed():
    ref = np.load(ROOT / "output/pose-phase1b/comparison/index-coordinated-40/A_native/pose.npz")[
        "matrices"
    ]
    for v in ["palm", "oblique", "back"]:
        assert np.array_equal(ref, np.load(P / "fixed" / v / "pose.npz")["matrices"])


def test_real_full_pose_replays_without_scale_distortion(setup):
    a, _, _ = setup
    for case in ["E_05", "F_05", "M_05"]:
        row = read(P / "real" / case / "observed.json")["solutions"]
        mat = np.load(P / "real" / case / "observed.npz")["matrices"]
        for side in SIDES:
            r = load_rig(a, side, ROOT / "output/pose-phase0/native/extraction.json")
            pose = CompletePose.from_dict(r, row[side]["complete_pose"])
            shape = np.array(row[side]["shape_to_scene"])
            t = shape @ r.skinning(pose)
            assert np.max(abs(t - mat[list(r.asset_indices)])) < 1e-10
            assert np.max(abs(np.linalg.svd(t[:, :3, :3], compute_uv=False) - shape[0, 0])) < 1e-9


def test_depth_order_is_interval_not_contact_success():
    d = read(P / "real/F_05/ordinal-depth.json")
    assert d["relative_right_z_interval_m"][0] is None
    assert not d["adopted"] and d["not_a_contact_measurement"]
    assert d["xy_change_max_m"] == 0
    j = read(P / "real/F_05/joint-depth.json")
    assert not j["adopted"] and j["unknown_outside_annotated_rays"]
    assert max(j["xy_change_rms_px"].values()) < 0.01


def test_actual_exports_and_unchanged_baseline():
    from xml.etree import ElementTree as ET

    files = list(P.glob("fixed/*/final.svg")) + list(P.glob("real/*/render-only/final.svg"))
    assert len(files) == 6
    for p in files:
        s = p.read_text(encoding="utf8")
        root = ET.fromstring(s)
        d = json.loads(next(e for e in root.iter() if e.tag.endswith("metadata")).text)
        assert "currentColor" in s and "clipPath" not in s and d["publication_ready"] is False
        assert p.with_suffix(".png").exists()
    for name, h in read(P / "baseline-lock.json").items():
        assert sha(ROOT / name) == h, name


def test_curve_resource_is_reproducible_from_bind_geometry(setup):
    from curves import bind_curves

    assert bind_curves(setup[0]) == read(P / "standard-curves.json")
