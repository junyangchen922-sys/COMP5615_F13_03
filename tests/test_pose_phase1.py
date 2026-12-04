# ruff: noqa: E402
# Local, uninstalled experiment packages require explicit source paths.
"""Behavioural checks for FK integrity, ambiguity, soft targets and numerical IK."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [
    str(ROOT / "scripts"),
    str(ROOT / "src"),
    str(ROOT / "fingerspelling-asset-generator/src"),
]
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from pose_phase0.run import native_case
from pose_phase1.rig import CanonicalRig, CompletePose, load_rig
from pose_phase1.solver import HandProblem, Observations, SolverConfig, UserTarget, solve_hand


@pytest.fixture(scope="module")
def asset():
    return load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")


@pytest.fixture(scope="module")
def rig(asset):
    return load_rig(asset, "right", ROOT / "output/pose-phase0/native/extraction.json")


def test_bind_and_random_fk_preserve_authored_offsets_lengths(rig):
    assert np.max(abs(rig.skinning(rig.bind_pose()) - np.eye(4))) < 1e-12
    rng = np.random.default_rng(731)
    rotations = Rotation.from_rotvec(rng.normal(0, 0.4, (len(rig.names), 3))).as_matrix()
    rotations[rig.forearm] = np.eye(3)
    pose = CompletePose(rig.bind_world[rig.palm], rotations)
    world = rig.fk(pose)
    for i, p in enumerate(rig.parents):
        if p >= 0:
            relative = np.linalg.inv(world[p]) @ world[i]
            assert np.linalg.norm(relative[:3, 3] - rig.bind_local[i, :3, 3]) < 1e-12
    lengths = np.linalg.norm(np.einsum("nij,nj->ni", world[:, :3, :3], rig.tails_local), axis=1)
    assert max(abs(lengths - rig.lengths)) < 1e-12
    roots = [i for i, n in enumerate(rig.names) if n.startswith("palm_")]
    assert min(np.linalg.norm(world[i, :3, 3] - world[rig.palm, :3, 3]) for i in roots) > 0.01
    assert (
        max(abs(np.linalg.svd(rig.skinning(pose)[:, :3, :3], compute_uv=False).ravel() - 1)) < 1e-12
    )


@pytest.mark.parametrize("case", ["open", "fist", "opposition", "twist30"])
def test_native_complete_replay_without_observations(asset, rig, case, monkeypatch):
    _, matrices, *_ = native_case(ROOT / "output/pose-phase0", asset, case)
    # If any complete-pose path compresses to observations, this test must fail.
    monkeypatch.setattr(
        CanonicalRig,
        "points",
        lambda *a: (_ for _ in ()).throw(AssertionError("21-point compression")),
    )
    pose, diag = rig.import_skinning(matrices[list(rig.asset_indices)])
    saved_rig = CanonicalRig.from_dict(json.loads(json.dumps(rig.to_dict())))
    replay = CompletePose.from_dict(saved_rig, json.loads(json.dumps(pose.to_dict(rig))))
    assert saved_rig.fingerprint == rig.fingerprint
    t = matrices.copy()
    t[list(rig.asset_indices)] = saved_rig.skinning(replay)
    a = linear_blend_skin(asset.right_mesh, matrices).vertices
    b = linear_blend_skin(asset.right_mesh, t).vertices
    assert np.linalg.norm(a - b, axis=1).max() * 1000 < 0.005
    assert diag["observations_used"] is False


def test_complete_input_rejects_scale_or_changed_parent_offsets(rig):
    t = rig.skinning(rig.bind_pose())
    t[3, :3, :3] *= 1.1
    with pytest.raises(ValueError):
        rig.import_skinning(t)
    t = rig.skinning(rig.bind_pose())
    t[3, :3, 3] += [0.01, 0, 0]
    with pytest.raises(ValueError):
        rig.import_skinning(t)
    d = rig.to_dict()
    d["bones"][3]["bind_local"][0][3] += 0.01
    with pytest.raises(ValueError):
        CanonicalRig.from_dict(d)


def test_analytic_jacobian_includes_thumb_gauge(rig):
    points = rig.points(rig.bind_world)
    problem = HandProblem(
        rig, points, np.ones((21, 3)), [UserTarget(8, tuple(points[8]))], SolverConfig()
    )
    x = problem.initial_parameters()
    x[6:] += 0.015
    eps = 1e-6
    eye = np.eye(len(x)) * eps
    numeric = np.column_stack(
        [(problem.residual(x + v) - problem.residual(x - v)) / (2 * eps) for v in eye]
    )
    assert np.max(abs(problem.jacobian(x) - numeric)) < 2e-6


def test_open_does_not_collapse_or_move(rig):
    p = rig.points(rig.bind_world)
    r = solve_hand(rig, Observations(p))
    assert r.status == "accepted_with_ambiguity"
    assert r.diagnostics["raw_observation_max_mm"] < 0.001
    assert np.max(abs(rig.skinning(r.pose) - np.eye(4))) < 1e-5


@pytest.mark.parametrize("kind", ["drag", "long", "collinear", "noise", "contradiction", "missing"])
def test_adverse_inputs_never_change_shape_and_report_residuals(rig, kind):
    original = rig.points(rig.bind_world)
    p = original.copy()
    targets = []
    weights = None
    if kind == "drag":
        p[8] += [0.07, 0.035, -0.05]
    elif kind == "long":
        p[6:9] = p[5] + 2.5 * (p[6:9] - p[5])
    elif kind == "collinear":
        p = np.array([[0, 0.007 * i, 0] for i in range(21)])
    elif kind == "noise":
        p += np.random.default_rng(943).normal(0, 0.001, p.shape)
    elif kind == "contradiction":
        targets = [UserTarget(8, tuple(p[8] + [0.07, 0, 0]))]
    elif kind == "missing":
        weights = np.zeros(21)
    snapshot = p.copy()
    r = solve_hand(rig, Observations(p, weights), targets)
    assert np.array_equal(snapshot, p)
    assert r.pose is not None and np.isfinite(r.pose.palm_world).all()
    assert r.diagnostics["max_skinning_scale_deviation"] < 1e-12
    assert r.diagnostics["max_bone_length_change_mm"] < 1e-10
    if kind == "noise":
        assert r.status == "accepted_with_ambiguity"
    else:
        assert not r.diagnostics["pose_fit_accepted"]
    if kind in ("collinear", "missing"):
        assert r.diagnostics["ambiguity"]["palm_degenerate"]
    if kind == "contradiction":
        assert r.diagnostics["user_target_residual_mm"][0] > 15
        assert r.original_observations["points_m"] == original.tolist()
        assert len(r.user_targets) == 1


def test_invalid_input_is_not_reported_as_success(rig):
    p = rig.points(rig.bind_world)
    p[8, 0] = np.nan
    r = solve_hand(rig, Observations(p))
    assert r.pose is None and r.status == "invalid_input"


def test_roll_unobservable_and_provenance_is_not_pose_lookup(asset, rig):
    sk, a, *_ = native_case(ROOT / "output/pose-phase0", asset, "open")
    sk2, b, *_ = native_case(ROOT / "output/pose-phase0", asset, "twist30")
    points = np.array([[v.x, v.y, v.z] for v in sk.right_hand.landmarks])
    other = np.array([[v.x, v.y, v.z] for v in sk2.right_hand.landmarks])
    assert np.linalg.norm(points - other, axis=1).max() < 1e-7
    r = solve_hand(rig, Observations(points, provenance="open"))
    q = solve_hand(rig, Observations(points, provenance="twist30 or arbitrary user label"))
    assert np.array_equal(r.pose.local_rotations, q.pose.local_rotations)
    assert r.diagnostics["ambiguity"]["unique_pose_claimed"] is False
    assert r.diagnostics["ambiguity"]["distal_roll_observed"] is False
    i = rig.names.index("f_index.03.R")
    assert abs(Rotation.from_matrix(r.pose.local_rotations[i]).as_euler("XYZ")[1]) < 0.01
    assert np.max(abs(a - b)) > 0.1


def test_missing_authored_axes_explicitly_marked():
    asset = load_rigged_hand_asset(ROOT / "hand-assets/opengameart-fps-arms-cc0-v2")
    rig = load_rig(asset, "right")
    assert "NOT-authored" in rig.axes_source
    assert rig.source["native_extraction_sha256"] is None
    assert np.max(abs(rig.skinning(rig.bind_pose()) - np.eye(4))) < 1e-12
