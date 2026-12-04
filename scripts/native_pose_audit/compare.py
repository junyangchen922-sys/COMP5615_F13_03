# ruff: noqa: E402
# Independent experiment imports the existing runtime from source.
"""Native -> extracted complete pose -> old B/C comparison. No production mutation."""

import json
import sys
import time
from pathlib import Path
from unittest.mock import patch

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
from native_pose_audit.render_native import VIEWS, render
from pose_phase0.metrics import stats
from pose_phase0.run import endpoints, make_skeleton
from pose_phase1 import solver
from pose_phase1.rig import load_rig
from pose_phase1.suite import verify_lock
from scipy.spatial.transform import Rotation


def corrected_specs(rig):
    # Isolated diagnostic: change ONLY the sign of finger flex bounds.
    result = []
    for i, bounds, prior in ORIGINAL_SPEC(rig):
        bounds = bounds.copy()
        if rig.names[i].startswith("f_"):
            bounds[0] = [-bounds[0, 1], -bounds[0, 0]]
        result.append((i, bounds, prior))
    return result


ORIGINAL_SPEC = solver.joint_spec


def main():
    source = Path(sys.argv[1])
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=False)
    verify_lock()
    asset = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
    spec = json.loads(
        (ROOT / "output/pose-phase0/native/extraction.json").read_text(encoding="utf8")
    )
    rigs = {
        s: load_rig(asset, s, ROOT / "output/pose-phase0/native/extraction.json")
        for s in ("left", "right")
    }
    lookup = {b.name: i for i, b in enumerate(asset.rig.bones)}
    summary = {}
    for name in [
        p.name
        for p in sorted(source.iterdir())
        if p.is_dir() and (p / "right.npz").exists() and "volume" not in p.name
    ]:
        dest = out / name
        dest.mkdir()
        ref = np.tile(np.eye(4), (len(lookup), 1, 1))
        natives = {}
        gs = {}
        poses = {}
        rec = {
            "publication_ready": False,
            "solver_source_lock": verify_lock(),
            "kind": "native-control-candidate-NOT-anatomical-ground-truth",
            "native_equivalence_mm": {},
            "full_pose_replay": {},
            "routes": {},
        }
        for side in rigs:
            data = np.load(source / name / (side + ".npz"))
            registration = np.linalg.inv(data["transforms"][1])
            g = np.eye(4)
            g[:3, :3] = np.diag([-1, 1, -1]) if side == "left" else np.eye(3)
            g[:3, 3] = [-0.11 if side == "left" else 0.11, 0.35, 0]
            gs[side] = g
            tr = g @ registration @ data["transforms"]
            for i, b in enumerate(spec[side]["bones"]):
                ref[lookup[b["name"]]] = tr[i]
            v = data["vertices"] @ registration[:3, :3].T + registration[:3, 3]
            natives[side] = v @ g[:3, :3].T + g[:3, 3]
        sk = make_skeleton(asset, ref)
        for side, rig in rigs.items():
            m = linear_blend_skin(getattr(asset, side + "_mesh"), ref)
            rec["native_equivalence_mm"][side] = stats(
                np.linalg.norm(m.vertices - natives[side], axis=1) * 1000
            )
            try:
                pose, diag = rig.import_skinning(ref[list(rig.asset_indices)])
                rec["full_pose_replay"][side] = diag
                (dest / (side + "-A-complete.json")).write_text(
                    json.dumps(pose.to_dict(rig), indent=2), encoding="utf8"
                )
            except ValueError as e:
                rec["full_pose_replay"][side] = {
                    "status": "rejected-native-authored-scale",
                    "reason": str(e),
                    "complete_native_pose_saved_at": str(source / name / "full-pose.json"),
                }
        poses["A_native"] = ref
        for route, fn in [("B_default", retarget_pose), ("B_structure", retarget_fidelity)]:
            poses[route] = fn(asset, sk).bone_transforms
        for route, probe in [("C_locked", False), ("C_axis_sign_probe", True)]:
            t = np.tile(np.eye(4), (len(lookup), 1, 1))
            solutions = {}
            for side, rig in rigs.items():
                obs = solver.Observations(
                    endpoints(asset, ref, side), provenance="native-control-audit"
                )
                if probe:
                    with patch.object(solver, "joint_spec", corrected_specs):
                        res = solver.solve_hand(rig, obs)
                else:
                    res = solver.solve_hand(rig, obs)
                solutions[side] = res.to_dict(rig)
                if res.pose is None:
                    raise ValueError("No finite C pose " + name + "/" + side)
                t[list(rig.asset_indices)] = rig.skinning(res.pose)
            (dest / (route + "-solutions.json")).write_text(
                json.dumps(solutions, indent=2), encoding="utf8"
            )
            poses[route] = t
            rec["routes"][route] = {
                "status": {s: r["status"] for s, r in solutions.items()},
                "solve_seconds": {
                    s: r["diagnostics"]["solve_seconds"] for s, r in solutions.items()
                },
            }
        for route, t in poses.items():
            folder = dest / route
            folder.mkdir()
            row = rec["routes"].setdefault(route, {})
            row["surface_against_native_mm"] = {}
            row["points_against_native_mm"] = {}
            row["bone_local_rotation_error_deg"] = {}
            saved = {"matrices": t}
            for side, rig in rigs.items():
                start = time.perf_counter()
                m = linear_blend_skin(getattr(asset, side + "_mesh"), t)
                row.setdefault("skin_seconds", {})[side] = time.perf_counter() - start
                saved[side + "_vertices"] = m.vertices
                row["surface_against_native_mm"][side] = stats(
                    np.linalg.norm(m.vertices - natives[side], axis=1) * 1000
                )
                row["points_against_native_mm"][side] = stats(
                    np.linalg.norm(endpoints(asset, t, side) - endpoints(asset, ref, side), axis=1)
                    * 1000
                )
                try:
                    localA = rig.import_skinning(ref[list(rig.asset_indices)])[0]
                    localB = rig.import_skinning(t[list(rig.asset_indices)])[0]
                    row["bone_local_rotation_error_deg"][side] = stats(
                        Rotation.from_matrix(
                            localA.local_rotations.transpose(0, 2, 1) @ localB.local_rotations
                        ).magnitude()
                        * 180
                        / np.pi
                    )
                except ValueError as e:
                    row["bone_local_rotation_error_deg"][side] = {"unavailable": str(e)}
                g = gs[side]
                v = (m.vertices - g[:3, 3]) @ g[:3, :3]
                imdir = folder / side
                imdir.mkdir()
                start = time.perf_counter()
                for view in VIEWS:
                    render(v, m.faces, imdir / (view + ".png"), view)
                row.setdefault("render_seconds", {})[side] = time.perf_counter() - start
            np.savez_compressed(folder / "pose.npz", **saved)
        (dest / "manifest.json").write_text(json.dumps(rec, indent=2), encoding="utf8")
        summary[name] = rec
        print(
            name,
            rec["routes"]["C_locked"]["status"],
            rec["routes"]["C_axis_sign_probe"]["status"],
            flush=True,
        )
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    verify_lock()


if __name__ == "__main__":
    main()
