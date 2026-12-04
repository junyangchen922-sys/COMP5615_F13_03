# ruff: noqa: E402
"""Four-arm experiments from saved B inputs, same budget and explicit decisions."""

import argparse
import shutil
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
from audit import MODELS, OLD, OUT, dump, read, sha
from candidate import Candidate
from run import save_state


def execute(s, folder, obs, common, x0, reference_npz=None):
    folder.mkdir(parents=True, exist_ok=False)
    initial = save_state(s, folder, "initial", x0, obs, common)
    t = time.perf_counter()
    before = s.surface.diagnose(np.load(folder / "initial.npz")["raw_vertices"])
    before["seconds"] = time.perf_counter() - t
    x, info = s.solve(x0, obs, common)
    final = save_state(s, folder, "solved", x, obs, common)
    t = time.perf_counter()
    after = s.surface.diagnose(np.load(folder / "solved.npz")["raw_vertices"])
    after["seconds"] = time.perf_counter() - t
    restored = read(folder / "solved.json")
    arr, _ = s.snapshot(np.array(restored["x"]), obs, common)
    assert np.max(abs(arr["raw_vertices"] - np.load(folder / "solved.npz")["raw_vertices"])) < 1e-12
    reasons = []
    if not final["fit_gate"]:
        reasons.append("unmet_observation_targets")
    if not final["range_gate"]:
        reasons.append("joint_range_violation")
    if not info["numerical_converged"]:
        reasons.append("budget_or_numerical_stop")
    if after["crossing_pairs"] > 0:
        reasons.append("actual_cross_finger_surface_crossing_requires_review")
    if (
        after["max_escape_native"] > before["max_escape_native"] + 1e-4
        and after["crossing_pairs"] > before["crossing_pairs"]
    ):
        reasons.append("new_or_worsened_cross_finger_structure_reject")
    decision = {
        "automatic_acceptance": False,
        "status": "failed_or_review_required"
        if reasons
        else "computational_candidate_visual_review_required",
        "reasons": reasons,
        "fallback_success": False,
        "raw_candidate_preserved": True,
        "initial_qualified": bool(
            initial["fit_gate"] and initial["range_gate"] and before["crossing_pairs"] == 0
        ),
        "publication_ready": False,
    }
    rec = {
        "initial": initial,
        "solved": final,
        "solve": info,
        "surface_initial": before,
        "surface_solved": after,
        "decision": decision,
    }
    dump(folder / "run.json", rec)
    return rec


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", required=True)
    p.add_argument("--cases", nargs="*", default=["E_05/01_left", "F_05/01_right"])
    p.add_argument("--arms", nargs="*", default=["stability", "collision", "combined"])
    a = p.parse_args()
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    cfg = read(OUT / "candidate-protocol.json")
    dump(out / "protocol.json", cfg)
    snapshot = out / "code_snapshot"
    snapshot.mkdir()
    for n in ["candidate.py", "surface.py", "experiment.py"]:
        shutil.copy2(Path(__file__).with_name(n), snapshot / n)
    dump(
        out / "preregister.json",
        {
            "protocol_sha256": sha(OUT / "candidate-protocol.json"),
            "sources": {
                n: sha(snapshot / n) for n in ["candidate.py", "surface.py", "experiment.py"]
            },
            "parameters_fixed_before_run": True,
            "old_outputs_referenced_not_overwritten": str(OLD),
            "model_sha256": sha(Path(MODELS) / "MANO_RIGHT.pkl"),
            "HaMeR_calls": 0,
        },
    )
    results = []
    for arm in a.arms:
        s = Candidate(
            MODELS, cfg, arm in ["stability", "combined"], arm in ["collision", "combined"]
        )
        for case in a.cases:
            source = OLD / case
            obs = read(source / "observation.json")
            common = read(source / "common.json")
            dest = out / arm / case
            dest.mkdir(parents=True)
            dump(dest / "observation.json", obs)
            dump(dest / "common.json", common)
            for route in ["B-P", "B-H"]:
                t = time.perf_counter()
                x0 = np.load(source / route / "initial.npz")["x"].copy()
                secs = time.perf_counter() - t
                rec = execute(s, dest / route, obs, common, x0)
                rec.update(
                    folder=f"{arm}/{case}",
                    case=case,
                    arm=arm,
                    route=route,
                    initial_state_read_seconds=secs,
                    protocol_sha256=sha(OUT / "candidate-protocol.json"),
                )
                results.append(rec)
                dump(out / "results.json", results)
                print(
                    arm,
                    case,
                    route,
                    "RMS",
                    round(rec["solved"]["rms_pixels"], 2),
                    "cross",
                    rec["surface_solved"]["crossing_pairs"],
                    "time",
                    round(rec["solve"]["seconds"], 1),
                    flush=True,
                )


if __name__ == "__main__":
    main()
