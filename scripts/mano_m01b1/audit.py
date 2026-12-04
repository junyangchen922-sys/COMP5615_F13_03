# ruff: noqa: E402
"""Audit old evidence and quantify causal counterfactuals before B1 changes."""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/mano_m01b"))
from core import DT, Solver, dump, sha

OUT = Path(os.environ.get("MANO_B1_OUTPUT", ROOT / "output/mano-m01b1"))
OLD = ROOT / "output/mano-m01b/real-v01"
MODELS = os.environ.get("MANO_MODEL_DIR", "D:/Code/mano_v1_2/mano_v1_2/models")


def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if (OUT / "protected-before.json").exists():
        raise FileExistsError("Use a fresh MANO_B1_OUTPUT; do not overwrite evidence")
    protected = {}
    for prefix in [
        "scripts/mano_m01a",
        "scripts/mano_m01ah",
        "scripts/mano_m01b",
        "output/mano-m01a",
        "output/mano-m01ah",
        "output/mano-m01b",
    ]:
        for p in (ROOT / prefix).rglob("*"):
            if p.is_file():
                protected[str(p.relative_to(ROOT))] = sha(p)
    for name in subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines():
        p = ROOT / name
        if p.is_file():
            protected[name] = sha(p)
    for p in (ROOT / "docs/demo").glob("MANO_M01*.md"):
        protected[str(p.relative_to(ROOT))] = sha(p)
    dump(OUT / "protected-before.json", protected)
    cfg = read(OLD / "protocol.json")
    s = Solver(MODELS, cfg)
    spec = importlib.util.spec_from_file_location("frozen_core", OLD / "code_snapshot/core.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    old = mod.Solver(MODELS, cfg)
    evidence = {
        "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "frozen_core_sha": sha(OLD / "code_snapshot/core.py"),
        "current_core_sha": sha(ROOT / "scripts/mano_m01b/core.py"),
        "cases": [],
    }
    for case in ["E_05/01_left", "F_05/01_right"]:
        folder = OLD / case
        obs = read(folder / "observation.json")
        common = read(folder / "common.json")
        for route in ["B-P", "B-H"]:
            initial = np.load(folder / route / "initial.npz")
            solved = np.load(folder / route / "solved.npz")
            xi = initial["x"]
            xs = solved["x"]
            arr, _ = s.snapshot(xs, obs, common)
            xt = torch.tensor(xs, dtype=DT)
            row = {
                "case": case,
                "route": route,
                "recovery_max": float(abs(arr["raw_vertices"] - solved["raw_vertices"]).max()),
                "objective_difference": float(
                    abs(s.residual(xt, obs, common) - old.residual(xt, obs, common)).max()
                ),
                "counterfactuals": {},
            }
            for name, x in [
                ("initial", xi),
                ("solved", xs),
                ("camera_only", np.r_[xi[:45], xs[45:]]),
                ("pose_only", np.r_[xs[:45], xi[45:]]),
            ]:
                _, m = s.snapshot(x, obs, common)
                r = s.residual(torch.tensor(x, dtype=DT), obs, common).detach().numpy()
                row["counterfactuals"][name] = {
                    "rms": m["rms_pixels"],
                    "per_point_squared_px": (np.array(m["per_landmark_residual_pixels"]) ** 2)
                    .sum(1)
                    .tolist(),
                    "objective_squared_parts": {
                        k: float((r[a:b] ** 2).sum())
                        for k, a, b in [
                            ("xy", 0, 42),
                            ("neutral", 42, 87),
                            ("rom", 87, 177),
                            ("root", 177, 186),
                            ("scale", 186, 187),
                            ("proxy", 187, len(r)),
                        ]
                    },
                }
            row["initial_angles_deg"] = np.rad2deg(xi[:45].reshape(15, 3)).tolist()
            row["solved_angles_deg"] = np.rad2deg(xs[:45].reshape(15, 3)).tolist()
            row["restore_single_joint"] = []
            for j in range(15):
                x = xs.copy()
                x[3 * j : 3 * j + 3] = xi[3 * j : 3 * j + 3]
                _, m = s.snapshot(x, obs, common)
                row["restore_single_joint"].append(
                    {
                        "joint": j + 1,
                        "rms": m["rms_pixels"],
                        "per_point_residual": m["per_landmark_residual_pixels"],
                    }
                )
            # Same initial parameters and protocol, repeat full optimization.
            x, info = s.solve(xi, obs, common)
            row["rerun"] = {"x_max_difference": float(abs(x - xs).max()), "info": info}
            evidence["cases"].append(row)
            dump(OUT / "diagnosis.json", evidence)
            print(case, route, row["rerun"]["x_max_difference"], flush=True)
    # Validate original noise targets exactly, not regenerated approximately.
    noise = []
    for p in (ROOT / "output/mano-m01b/stability-v01").glob("*/*/noise_*/observation.json"):
        ob = read(p)
        delta = np.array(ob["target_source"]["delta"])
        seed = ob["target_source"]["seed"]
        noise.append(
            {
                "file": str(p.relative_to(ROOT)),
                "sha": sha(p),
                "exact_seed_delta": bool(
                    np.array_equal(delta, np.random.default_rng(seed).normal(0, 1, (21, 2)))
                ),
            }
        )
    dump(OUT / "noise-target-audit.json", noise)


if __name__ == "__main__":
    main()
