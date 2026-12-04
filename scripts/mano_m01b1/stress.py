# ruff: noqa: E402
"""Saved import targets, held-out seeds, resumed edits and initialization ablation."""

import argparse
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
from audit import MODELS, OLD, OUT, dump, read
from candidate import Candidate
from core import Solver
from experiment import execute
from stability import rotation_change, with_targets


def base_path(case, arm):
    if arm == "frozen":
        return OLD / case
    root = "target-v01" if case in ["E_05/01_left", "F_05/01_right"] else "sidechecks-v01"
    return OUT / root / arm / case


def run_one(s, dest, obs, common, x0, baseline, **tags):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not (dest.parent / "observation.json").exists():
        dump(dest.parent / "observation.json", obs)
        dump(dest.parent / "common.json", common)
    rec = execute(s, dest, obs, common, x0)
    d = np.load(dest / "solved.npz")
    b = np.load(baseline)
    rec.update(tags)
    rec["folder"] = str(dest.parent.relative_to(OUT))
    rec["pose_change"] = rotation_change(d["hand_pose"], b["hand_pose"])
    rec["root_change"] = rotation_change(d["global_orient"], b["global_orient"])
    rec["surface_rms_native"] = float(
        np.sqrt(np.mean(np.sum((d["raw_vertices"] - b["raw_vertices"]) ** 2, axis=1)))
    )
    rec["tips_displacement_native"] = np.linalg.norm(
        d["points21"][[4, 8, 12, 16, 20]] - b["points21"][[4, 8, 12, 16, 20]], axis=1
    ).tolist()
    dump(dest / "run.json", rec)
    return rec


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--arm", required=True)
    a = p.parse_args()
    arm = a.arm
    cfg = read(OUT / "candidate-protocol.json")
    s = Candidate(MODELS, cfg, arm in ["stability", "combined"], arm in ["collision", "combined"])
    if arm == "frozen":
        s.solve = lambda x, o, c: Solver.solve(s, x, o, c)
    out = OUT / f"stability-{arm}-v01"
    out.mkdir(exist_ok=False)
    dump(out / "protocol.json", cfg)
    rows = []
    for case in ["E_05/00_right", "E_05/01_left"]:
        base = read(OLD / case / "observation.json")
        common = read(OLD / case / "common.json")
        orig = base_path(case, arm)
        variants = []
        for seed in [9109, 9110, 9111, 9211, 9212]:
            source = ROOT / "output/mano-m01b/stability-v01" / case / f"noise_{seed}"
            if source.exists() and arm == "frozen":
                continue
            if source.exists():
                obs = read(source / "observation.json")
                c = read(source / "common.json")
                xs = {r: np.load(source / r / "initial.npz")["x"] for r in ["B-P", "B-H"]}
                kind = "saved_noise"
            else:
                obs = with_targets(
                    base,
                    np.array(base["xy_original_pixels"])
                    + np.random.default_rng(seed).normal(0, 1, (21, 2)),
                    {"kind": "heldout_import_noise", "sigma_px": 1, "seed": seed},
                )
                c = s.common(obs)
                P, _ = s.seed_p(obs, c)
                H = np.load(Path(base["ah_source"]) / "prediction.npz")["hand_pose"]
                xs = {r: s.pack(rot, c) for r, rot in [("B-P", P), ("B-H", H)]}
                kind = "heldout_noise"
            variants.append((f"noise_{seed}", obs, c, xs, kind))
        for name, obs, c, xs, kind in variants:
            for r, x0 in xs.items():
                rec = run_one(
                    s,
                    out / case / name / r,
                    obs,
                    c,
                    x0,
                    orig / r / "solved.npz",
                    case=case,
                    arm=arm,
                    route=r,
                    kind=kind,
                    variant=name,
                )
                initial = np.load(out / case / name / r / "initial.npz")
                uninit = np.load(OLD / case / r / "initial.npz")
                rec["initial_change"] = rotation_change(initial["hand_pose"], uninit["hand_pose"])
                rows.append(rec)
                dump(out / "results.json", rows)
                print(arm, case, name, r, round(rec["pose_change"]["joint_max_deg"], 1), flush=True)
        current = {r: np.load(orig / r / "solved.npz")["x"].copy() for r in ["B-P", "B-H"]}
        for step in [] if arm == "frozen" else [1, 2]:
            name = f"drag_{step}"
            obs = read(ROOT / "output/mano-m01b/stability-v01" / case / name / "observation.json")
            for r in current:
                rec = run_one(
                    s,
                    out / case / name / r,
                    obs,
                    common,
                    current[r],
                    orig / r / "solved.npz",
                    case=case,
                    arm=arm,
                    route=r,
                    kind="saved_sequential_edit",
                    variant=name,
                )
                # Restore full pose; preserve the explicit candidate quality status.
                current[r] = np.array(read(out / case / name / r / "solved.json")["x"])
                rec["continuation_policy"] = "raw experimental candidate; not auto-accepted into UI"
                rows.append(rec)
                dump(out / "results.json", rows)
    # Supplemental fixed initial pose and common camera; perturb observations only.
    case = "E_05/01_left"
    obs = read(ROOT / "output/mano-m01b/stability-v01" / case / "noise_9110/observation.json")
    common = read(OLD / case / "common.json")
    for r in ["B-P", "B-H"]:
        x0 = np.load(OLD / case / r / "initial.npz")["x"]
        rec = run_one(
            s,
            out / case / "fixed_init_noise_9110" / r,
            obs,
            common,
            x0,
            base_path(case, arm) / r / "solved.npz",
            case=case,
            arm=arm,
            route=r,
            kind="supplemental_fixed_init_and_camera",
            variant="fixed_init_noise_9110",
        )
        rows.append(rec)
        dump(out / "results.json", rows)
    if arm == "frozen":
        return
    # Reuse held-out asymmetric synthetic. Known-pose perturbation is NOT HaMeR.
    source = ROOT / "output/mano-m01b/synthetic-v01/right_asymmetric"
    obs = read(source / "observation.json")
    c = read(source / "common.json")
    for r in ["P", "FullPosePerturbed"]:
        x0 = np.load(source / f"{r}_initial.npz")["x"]
        rec = run_one(
            s,
            out / "synthetic/right_asymmetric" / r,
            obs,
            c,
            x0,
            source / f"{r}_solved.npz",
            case="right_asymmetric",
            arm=arm,
            route=r,
            kind="heldout_synthetic",
            variant="synthetic",
        )
        rows.append(rec)
        dump(out / "results.json", rows)
    # Intentional large unreachable edit; must report residual, no bone scaling.
    case = "E_05/01_left"
    base = read(OLD / case / "observation.json")
    xy = np.array(base["xy_original_pixels"])
    xy[8] += [250, 0]
    obs = with_targets(base, xy, {"kind": "unreachable_intentional_edit", "delta_px": [250, 0]})
    c = read(OLD / case / "common.json")
    for r in ["B-P", "B-H"]:
        source = base_path(case, arm) / r / "solved.npz"
        rec = run_one(
            s,
            out / case / "unreachable" / r,
            obs,
            c,
            np.load(source)["x"],
            source,
            case=case,
            arm=arm,
            route=r,
            kind="unreachable_edit",
            variant="unreachable",
        )
        assert not rec["solved"]["fit_gate"]
        rows.append(rec)
        dump(out / "results.json", rows)


if __name__ == "__main__":
    main()
