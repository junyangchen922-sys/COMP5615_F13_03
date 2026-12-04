# ruff: noqa: E402
# Explicit source paths for an independent, uninstalled experiment.
"""Fixed-condition A/B/C evaluation; C receives no labels or reference rotations."""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "scripts"),
    str(ROOT / "src"),
    str(ROOT / "fingerspelling-asset-generator/src"),
]
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.illustration_fidelity import retarget_fidelity
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.pose_retarget import retarget_pose
from fingerspelling_asset_generator.svg_asset import CameraSnapshot
from pose_phase0.metrics import contact_metrics, pose_metrics, stats, surface_metrics
from pose_phase0.run import endpoints, make_skeleton, native_case, verify_freeze

from cv_experiment.pipeline import write_schema3_sample
from cv_experiment.schema3 import Vec3, documents_from_skeleton, load_sign_skeleton
from pose_phase1.rig import digest, load_rig
from pose_phase1.solver import Observations, UserTarget, solve_hand

P0 = ROOT / "output/pose-phase0"
P1 = ROOT / "output/pose-phase1"
SIDES = ("left", "right")
NATIVE = (
    "open",
    "flex25",
    "flex45",
    "fist",
    "opposition",
    "side",
    "twist30",
    "contact-E",
    "contact-F",
    "contact-M",
)
HELDOUT = ("heldout-asymmetric", "heldout-pinch")
ADVERSE = ("outlier", "overlong", "near-collinear", "noise-1mm", "contradictory-target")
REAL = ("E_05", "F_05", "M_05")


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf8")


def hand_points(sk, side):
    return np.array([[v.x, v.y, v.z] for v in getattr(sk, side + "_hand").landmarks])


def changed(sk, side, points):
    return replace(
        sk,
        **{
            side + "_hand": replace(
                getattr(sk, side + "_hand"), landmarks=tuple(Vec3(*p) for p in points)
            )
        },
    )


def heldout_case(asset, name):
    spec = json.loads((P1 / "heldout-native/extraction.json").read_text(encoding="utf8"))
    lookup = {b.name: i for i, b in enumerate(asset.rig.bones)}
    t = np.tile(np.eye(4), (len(lookup), 1, 1))
    native = {}
    for side in SIDES:
        data = np.load(P1 / "heldout-native" / f"{side}-{name}.npz")
        g = np.eye(4)
        g[:3, :3] = np.diag([-1, 1, -1]) if side == "left" else np.eye(3)
        g[:3, 3] = [-0.11 if side == "left" else 0.11, 0.35, 0]
        for i, b in enumerate(spec[side]["bones"]):
            t[lookup[b["name"]]] = g @ data["transforms"][i]
        native[side] = data["vertices"] @ g[:3, :3].T + g[:3, 3]
    camera = CameraSnapshot((0, 0, -3), (0, 0, 0), (0, 1, 0), (0, 0, 1))
    return make_skeleton(asset, t), t, camera, native


def case_input(asset, name):
    if name in NATIVE:
        sk, t, _, native, cam, provenance = native_case(P0, asset, name)
        return sk, t, cam, [], {"kind": "native-synthetic", **provenance}, native
    if name in HELDOUT:
        sk, t, cam, native = heldout_case(asset, name)
        return sk, t, cam, [], {"kind": "held-out-native", "recipe_used_by_solver": False}, native
    if name in ADVERSE:
        sk, t, _, native, cam, _ = native_case(P0, asset, "open")
        p = hand_points(sk, "right")
        targets = []
        if name == "outlier":
            p[8] += [0.07, 0.035, -0.05]
        elif name == "overlong":
            p[6:9] = p[5] + 2.5 * (p[6:9] - p[5])
        elif name == "near-collinear":
            p = np.array([p[0] + [0, 0.007 * i, 1e-6 * np.sin(i)] for i in range(21)])
        elif name == "noise-1mm":
            p += np.random.default_rng(943).normal(0, 0.001, p.shape)
        elif name == "contradictory-target":
            targets = [UserTarget(8, tuple(p[8] + [0.07, 0, 0]))]
        return (
            changed(sk, "right", p),
            t,
            cam,
            targets,
            {
                "kind": "corrupted-native-observations",
                "affected_side": "right",
                "A_semantics": "clean original pose, not ground truth for an intended user edit",
                "B_user_targets": "unsupported-separate-channel" if targets else "none",
            },
            native,
        )
    folder = (
        P0 / "frozen/fingerspelling-asset-generator/tests/fixtures/illustration_golden/v2" / name
    )
    sk = load_sign_skeleton(folder / "source")
    cam = CameraSnapshot(**json.loads((folder / "camera.json").read_text(encoding="utf8")))
    return (
        sk,
        None,
        cam,
        [],
        {"kind": "real-image-derived", "A_absent": "no independent full pose truth"},
        None,
    )


def phase0_reference(name, route):
    if name in NATIVE:
        group = (
            "hands"
            if name in ("open", "flex25", "flex45", "fist", "opposition")
            else "hands-continuation"
        )
        return P0 / group / name / "hands" / route
    if name in REAL:
        return P0 / "hands-continuation/real" / name / "hands" / route
    return None


def verify_lock():
    lock = json.loads((P1 / "solver-lock.json").read_text(encoding="utf8"))
    for n, h in lock["code_sha256"].items():
        if digest(Path(__file__).parent / n) != h:
            raise RuntimeError("Solver changed after held-out lock: " + n)
    return lock


def evaluate_case(asset, rigs, output, name):
    sk, reference, cam, targets, provenance, native = case_input(asset, name)
    dest = output / name
    dest.mkdir()
    write_schema3_sample(
        documents_from_skeleton(sk, metadata={"phase1": provenance}), dest / "observations"
    )
    write(dest / "user-targets.json", [asdict(x) for x in targets])
    rec = {
        "case": name,
        "provenance": provenance,
        "camera": asdict(cam),
        "canvas": [512, 512],
        "normalization": (
            "frozen shoulders/camera/scale; fixed canonical shape; no per-pose size fitting"
        ),
        "asset": asset.asset_version,
        "routes": {},
        "publication_ready": False,
        "default_changed": False,
        "contact_policy": "independent single hands; no contact constraints applied",
    }
    poses = {}
    solve_time = {}
    if reference is not None:
        poses["A_full"] = reference
        solve_time["A_full"] = 0.0
    for route, fn in [("B_default", retarget_pose), ("B_structure", retarget_fidelity)]:
        if targets:
            rec["routes"][route] = {
                "status": "not-evaluated",
                "reason": "legacy has no separate conflicting-target channel",
            }
            continue
        start = time.perf_counter()
        try:
            poses[route] = fn(asset, sk).bone_transforms
            solve_time[route] = time.perf_counter() - start
        except (ValueError, FloatingPointError) as e:
            rec["routes"][route] = {"status": "reconstruction-failed", "error": str(e)}
    matrices = np.tile(np.eye(4), (len(asset.rig.bones), 1, 1))
    solutions = {}
    for side in SIDES:
        # This is the only call boundary into C: rig, observations, user targets.
        result = solve_hand(
            rigs[side],
            Observations(hand_points(sk, side), provenance=provenance["kind"]),
            targets if side == "right" else (),
        )
        solutions[side] = result.to_dict(rigs[side])
        if result.pose is None:
            raise RuntimeError("No pose for finite evaluation input " + name + "/" + side)
        matrices[list(rigs[side].asset_indices)] = rigs[side].skinning(result.pose)
    poses["C"] = matrices
    solve_time["C"] = sum(s["diagnostics"]["solve_seconds"] for s in solutions.values())
    write(dest / "C-solutions.json", solutions)
    axes = {n: r.bind_world[i, :3, :3] for r in rigs.values() for i, n in enumerate(r.names)}
    a_meshes = None
    if reference is not None:
        a_meshes = [linear_blend_skin(m, reference) for m in (asset.left_mesh, asset.right_mesh)]
        if native is not None:
            rec["native_A_equivalence_mm"] = {
                s: stats(np.linalg.norm(m.vertices - native[s], axis=1) * 1000)
                for s, m in zip(SIDES, a_meshes, strict=True)
            }
    for route, t in poses.items():
        print(name, route, flush=True)
        folder = dest / route
        folder.mkdir()
        start = time.perf_counter()
        meshes = [linear_blend_skin(m, t) for m in (asset.left_mesh, asset.right_mesh)]
        deformation = time.perf_counter() - start
        np.savez_compressed(
            folder / "pose.npz",
            matrices=t,
            **{s + "_vertices": m.vertices for s, m in zip(SIDES, meshes, strict=True)},
        )
        row = {
            "status": "pose-evaluated",
            "timing_s": {
                "pose_reconstruction_or_solve": solve_time[route],
                "mesh_deformation": deformation,
            },
            "keypoints": {},
            "scale_singular_values": np.linalg.svd(t[:, :3, :3], compute_uv=False).tolist(),
        }
        if route == "C":
            row["solve_status"] = {s: solutions[s]["status"] for s in SIDES}
        start = time.perf_counter()
        for side in SIDES:
            row["keypoints"][side] = stats(
                np.linalg.norm(endpoints(asset, t, side) - hand_points(sk, side), axis=1) * 1000
            )
        row["contact"] = contact_metrics(meshes, asset)
        if reference is not None and route != "A_full":
            row["against_A"] = {
                "pose": pose_metrics(asset, reference, t, axes),
                "surface": {
                    s: surface_metrics(a.vertices, b.vertices, a.faces)
                    for s, a, b in zip(SIDES, a_meshes, meshes, strict=True)
                },
            }
        else:
            row["against_A"] = None
        if route == "C" and "B_structure" in poses:
            bmeshes = [
                linear_blend_skin(m, poses["B_structure"])
                for m in (asset.left_mesh, asset.right_mesh)
            ]
            row["difference_from_B_structure_surface_mm"] = {
                s: stats(np.linalg.norm(a.vertices - b.vertices, axis=1) * 1000)
                for s, a, b in zip(SIDES, bmeshes, meshes, strict=True)
            }
        row["timing_s"]["metrics_and_contacts"] = time.perf_counter() - start
        old = phase0_reference(name, route) if route != "C" else None
        if old is not None:
            old_t = np.load(old / "pose.npz")["matrices"]
            row["phase0_matrices_byte_equal"] = bool(np.array_equal(old_t, t))
            if not np.array_equal(old_t, t):
                raise RuntimeError("Baseline changed " + name + "/" + route)
            row["existing_visuals"] = str(old.relative_to(ROOT)).replace("\\", "/")
        rec["routes"][route] = row
        write(folder / "metrics.json", row)
    write(dest / "manifest.json", rec)
    return rec


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--cases", nargs="+", default=[*NATIVE, *HELDOUT, *ADVERSE, *REAL])
    args = p.parse_args()
    verify_freeze(P0)
    lock = verify_lock()
    args.output.mkdir(parents=True, exist_ok=False)
    asset = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
    rigs = {s: load_rig(asset, s, P0 / "native/extraction.json") for s in SIDES}
    for s, r in rigs.items():
        write(args.output / f"rig-{s}.json", r.to_dict())
    results = [evaluate_case(asset, rigs, args.output, name) for name in args.cases]
    write(
        args.output / "suite.json",
        {
            "cases": results,
            "solver_lock": lock,
            "argv": sys.argv,
            "default_changed": False,
            "publication_ready": False,
        },
    )
    verify_lock()
    verify_freeze(P0)


if __name__ == "__main__":
    main()
