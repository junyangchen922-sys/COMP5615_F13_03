"""Collate unselected outcomes without treating counts as visual acceptance."""

import json
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(os.environ.get("MANO_B1_OUTPUT", ROOT / "output/mano-m01b1"))
OLD = ROOT / "output/mano-m01b"


def read(p):
    return json.loads(Path(p).read_text())


def main():
    rows = read(OUT / "target-v01/results.json") + read(OUT / "sidechecks-v01/results.json")
    baseline = read(OLD / "real-v01/results.json")
    summary = {
        "primary": rows,
        "frozen_primary": baseline,
        "noise": {},
        "edit": {},
        "synthetic": {},
        "timing": {},
    }
    oldnoise = read(OLD / "stability-v01/results.json")
    for arm in ["frozen", "stability", "collision", "combined"]:
        rs = read(OUT / f"stability-{arm}-v01/results.json")
        if arm == "frozen":
            rs = rs + [
                dict(
                    r,
                    case="/".join(r["folder"].split("/")[:2]),
                    kind="saved_noise" if "/noise_" in r["folder"] else "saved_sequential_edit",
                    pose_change=r.get(
                        "pose_change_vs_unperturbed", r.get("pose_change_vs_unedited")
                    ),
                )
                for r in oldnoise
            ]
        for case in ["E_05/00_right", "E_05/01_left"]:
            for kind in [
                "saved_noise",
                "heldout_noise",
                "supplemental_fixed_init_and_camera",
                "saved_sequential_edit",
            ]:
                for route in ["B-P", "B-H"]:
                    matches = [
                        r
                        for r in rs
                        if r["case"] == case and r["kind"] == kind and r["route"] == route
                    ]
                    if not matches:
                        continue
                    key = f"{arm}|{case}|{kind}|{route}"
                    summary["noise"][key] = {
                        "n": len(matches),
                        "joint_max_deg": max(r["pose_change"]["joint_max_deg"] for r in matches),
                        "joint_rms_mean_deg": float(
                            np.mean([r["pose_change"]["joint_rms_deg"] for r in matches])
                        ),
                        "over25": sum(r["pose_change"]["joint_max_deg"] > 25 for r in matches),
                        "max_point_residual_px": max(r["solved"]["max_pixels"] for r in matches),
                        "budget_hits": sum(r["solve"]["nfev"] >= 100 for r in matches),
                        "max_rms_px": max(r["solved"]["rms_pixels"] for r in matches),
                    }
        summary["synthetic"][arm] = [
            r for r in rs if r["kind"] in ["heldout_synthetic", "unreachable_edit"]
        ]
        timed = baseline if arm == "frozen" else [r for r in rows if r["arm"] == arm]
        vals = [r["solve"]["seconds"] for r in timed]
        summary["timing"][arm] = {
            "solve_range_s": [min(vals), max(vals)],
            "solve_mean_s": float(np.mean(vals)),
            "budget_hits": sum(r["solve"]["nfev"] >= 100 for r in timed),
            "n": len(timed),
        }
        if arm != "frozen":
            summary["timing"][arm]["mesh_check_range_s"] = [
                min(r["surface_solved"]["seconds"] for r in timed),
                max(r["surface_solved"]["seconds"] for r in timed),
            ]
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps({"noise": summary["noise"], "timing": summary["timing"]}, indent=2))


if __name__ == "__main__":
    main()
