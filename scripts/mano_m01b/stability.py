"""Seeded import perturbations and editing resumed from saved complete poses."""

import argparse
import copy
import json
from pathlib import Path

import numpy as np
from core import Solver, dump
from run import save_state
from scipy.spatial.transform import Rotation


def with_targets(base, xy, kind):
    obs = copy.deepcopy(base)
    xy = np.asarray(xy, float)
    canon = xy.copy()
    if obs["side"] == "left":
        canon[:, 0] = obs["width"] - 1 - canon[:, 0]
    obs["raw_observation_xy_original_pixels"] = base["xy_original_pixels"]
    obs["xy_original_pixels"] = xy.tolist()
    obs["xy_canonical_pixels"] = canon.tolist()
    seed = np.array(base["seed_xyz_width_units"])
    seed[:, :2] = canon / obs["width"]
    obs["seed_xyz_width_units"] = seed.tolist()
    obs["target_source"] = kind
    return obs


def rotation_change(a, b):
    angles = Rotation.from_matrix(a @ b.transpose(0, 2, 1)).magnitude() * 180 / np.pi
    return {
        "joint_max_deg": float(angles.max()),
        "joint_rms_deg": float(np.sqrt(np.mean(angles**2))),
        "per_joint_deg": angles.tolist(),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True)
    p.add_argument("--models", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    run = Path(a.run)
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    cfg = json.loads((run / "protocol.json").read_text())
    solver = Solver(a.models, cfg)
    dump(out / "protocol.json", cfg)
    records = []
    for name in cfg["stability"]["samples"]:
        base = json.loads((run / name / "observation.json").read_text())
        shared = json.loads((run / name / "common.json").read_text())
        xy = np.array(base["xy_original_pixels"])
        original = {r: np.load(run / name / r / "solved.npz") for r in ["B-P", "B-H"]}
        with np.load(Path(base["ah_source"]) / "prediction.npz") as prediction:
            H = prediction["hand_pose"].copy()
        variants = []
        for seed in cfg["stability"]["noise_seeds"]:
            delta = np.random.default_rng(seed).normal(
                0, cfg["stability"]["noise_sigma_pixels"], (21, 2)
            )
            obs = with_targets(
                base,
                xy + delta,
                {
                    "kind": "import_noise",
                    "seed": seed,
                    "sigma_px": cfg["stability"]["noise_sigma_pixels"],
                    "delta": delta.tolist(),
                },
            )
            common = solver.common(obs)
            P, _ = solver.seed_p(obs, common)
            variants.append(
                (
                    f"noise_{seed}",
                    obs,
                    common,
                    {r: solver.pack(rot, common) for r, rot in [("B-P", P), ("B-H", H)]},
                    "reinitialize",
                )
            )
        current = {
            r: np.array(json.loads((run / name / r / "solved.json").read_text())["x"])
            for r in ["B-P", "B-H"]
        }
        for r in current:
            restored, _ = solver.snapshot(current[r], base, shared)
            np.testing.assert_allclose(
                restored["raw_vertices"], original[r]["raw_vertices"], atol=1e-12
            )
            np.testing.assert_allclose(restored["hand_pose"], original[r]["hand_pose"], atol=1e-12)
        target = xy.copy()
        # Import runs are independent, editing is sequential and restores each just-saved state.
        for variant, obs, common, seeds, mode in variants:
            folder = out / name / variant
            folder.mkdir(parents=True)
            dump(folder / "observation.json", obs)
            dump(folder / "common.json", common)
            for route, x0 in seeds.items():
                dest = folder / route
                dest.mkdir()
                initial = save_state(solver, dest, "initial", x0, obs, common)
                x, info = solver.solve(x0, obs, common)
                metrics = save_state(solver, dest, "solved", x, obs, common)
                saved = np.load(dest / "solved.npz")
                change = rotation_change(saved["hand_pose"], original[route]["hand_pose"])
                rec = {
                    "folder": f"{name}/{variant}",
                    "route": route,
                    "mode": mode,
                    "solve": info,
                    "initial": initial,
                    "solved": metrics,
                    "pose_change_vs_unperturbed": change,
                    "large_joint_change_flag": change["joint_max_deg"]
                    > cfg["evaluation"]["noise_pose_change_degrees_flag"],
                }
                records.append(rec)
                dump(out / "results.json", records)
                print(
                    rec["folder"],
                    route,
                    info["status"],
                    round(change["joint_max_deg"], 1),
                    flush=True,
                )
        for n, edit in enumerate(cfg["stability"]["drag_sequence"], 1):
            target[edit["landmark"]] += edit["delta_pixels"]
            obs = with_targets(base, target, {"kind": "sequential_drag", "step": n, "edit": edit})
            folder = out / name / f"drag_{n}"
            folder.mkdir(parents=True)
            dump(folder / "observation.json", obs)
            dump(folder / "common.json", shared)
            for route in current:
                dest = folder / route
                dest.mkdir()
                x0 = current[route]
                initial = save_state(solver, dest, "initial", x0, obs, shared)
                x, info = solver.solve(x0, obs, shared)
                metrics = save_state(solver, dest, "solved", x, obs, shared)
                restored = json.loads((dest / "solved.json").read_text())
                current[route] = np.array(restored["x"])
                recovered, _ = solver.snapshot(current[route], obs, shared)
                saved = np.load(dest / "solved.npz")
                np.testing.assert_allclose(
                    recovered["raw_vertices"], saved["raw_vertices"], atol=1e-12
                )
                change = rotation_change(saved["hand_pose"], original[route]["hand_pose"])
                rec = {
                    "folder": f"{name}/drag_{n}",
                    "route": route,
                    "mode": "resume_full_pose",
                    "solve": info,
                    "initial": initial,
                    "solved": metrics,
                    "pose_change_vs_unedited": change,
                    "complete_pose_restore_exact": True,
                    "HaMeR_calls": 0,
                    "edit": edit,
                }
                records.append(rec)
                dump(out / "results.json", records)
                print(
                    rec["folder"],
                    route,
                    info["status"],
                    round(change["joint_max_deg"], 1),
                    flush=True,
                )


if __name__ == "__main__":
    main()
