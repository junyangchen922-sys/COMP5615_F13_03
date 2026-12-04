"""Run both local-pose initializations with the exact same objective and budget."""

import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
from core import DT, Solver, dump, sha


def save_state(solver, folder, label, x, obs, common):
    arrays, metrics = solver.snapshot(x, obs, common)
    np.savez_compressed(folder / f"{label}.npz", **arrays)
    state = {
        "schema": "mano-m01b-complete-v1",
        "x": x.tolist(),
        "global_orient": arrays["global_orient"].tolist(),
        "hand_pose": arrays["hand_pose"].tolist(),
        "betas": arrays["betas"].tolist(),
        "camera": {
            "model": "scaled orthographic",
            "scale_pixels_per_native": common["scale_pixels_per_native"] * float(np.exp(x[48])),
            "translation_pixels": (
                np.array(common["translation_pixels"]) + common["span_pixels"] * x[49:51]
            ).tolist(),
            "depth_translation": "not a variable",
        },
        "common": common,
        "side": obs["side"],
        "local_rotation_definition": "asset A Rx Ry Rz A^T",
        "display": "fixed COMMON initial root frame, not recentered separately for each result",
        "metrics": metrics,
        "publication_ready": False,
    }
    dump(folder / f"{label}.json", state)
    return metrics


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--observations", required=True)
    p.add_argument("--models", required=True)
    p.add_argument("--protocol", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    observations = Path(a.observations)
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    cfg = json.loads(Path(a.protocol).read_text(encoding="utf-8-sig"))
    dump(out / "protocol.json", cfg)
    dump(
        out / "preregister.json",
        {
            "protocol_source_sha256": sha(a.protocol),
            "core_sha256": sha(Path(__file__).with_name("core.py")),
            "change_factor": (
                "local rotation initialization only; same observation-derived "
                "common root/camera initialization"
            ),
            "asset_sha256": sha(Path(a.models) / "MANO_RIGHT.pkl"),
            "HaMeR_forward_calls": 0,
        },
    )
    solver = Solver(a.models, cfg)
    dump(out / "axes.json", solver.axis_records)
    rows = []
    for row in json.loads((observations / "index.json").read_text()):
        obs = json.loads((observations / row["folder"] / "observation.json").read_text())
        common = solver.common(obs)
        dest = out / row["folder"]
        dest.mkdir(parents=True)
        dump(dest / "observation.json", obs)
        dump(dest / "common.json", common)
        P, psecs = solver.seed_p(obs, common)
        t = time.perf_counter()
        with np.load(Path(obs["ah_source"]) / "prediction.npz") as raw:
            H = raw["hand_pose"].copy()
        hsecs = time.perf_counter() - t
        seeds = {"B-P": P, "B-H": H}
        packed = {route: solver.pack(seed, common) for route, seed in seeds.items()}
        np.testing.assert_array_equal(packed["B-P"][45:], packed["B-H"][45:])
        retention = {
            route: float(
                abs(
                    solver.rotations(torch.tensor(x[:45].reshape(15, 3), dtype=DT)).numpy()
                    - seeds[route]
                ).max()
            )
            for route, x in packed.items()
        }
        assert max(retention.values()) < 1e-6
        for route, x0 in packed.items():
            rf = dest / route
            rf.mkdir()
            initial = save_state(solver, rf, "initial", x0, obs, common)
            x, info = solver.solve(x0, obs, common)
            solved = save_state(solver, rf, "solved", x, obs, common)
            dump(
                rf / "run.json",
                {
                    "route": route,
                    "initialization_seconds": psecs if route == "B-P" else hsecs,
                    "initialization_cost_note": (
                        "B-H timing is cached parameter load only; original HaMeR "
                        "forward cost is separate"
                    ),
                    "shared_protocol_sha256": sha(a.protocol),
                    "initial_matrix_retention_max_abs": retention[route],
                    "prior": "shared fixed neutral, no route-specific HaMeR anchor",
                    "solve": info,
                    "fit_and_range_gate": bool(
                        info["numerical_converged"] and solved["fit_gate"] and solved["range_gate"]
                    ),
                    "visual_acceptance": "pending independent mesh and image review",
                },
            )
            rows.append(
                {
                    "folder": row["folder"],
                    "route": route,
                    "initial": initial,
                    "solved": solved,
                    "solve": info,
                    "initialization_seconds": psecs if route == "B-P" else hsecs,
                }
            )
            print(
                row["folder"],
                route,
                info["status"],
                round(info["seconds"], 3),
                round(initial["rms_pixels"], 3),
                "->",
                round(solved["rms_pixels"], 3),
                "ROM",
                round(solved["rom_max_violation_degrees"], 2),
                flush=True,
            )
            dump(out / "results.json", rows)


if __name__ == "__main__":
    main()
