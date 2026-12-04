# ruff: noqa: E402
"""Supplemental intentional, feasible open-to-bent editing; no truth rotations input."""

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
from audit import MODELS, OUT, dump, read
from candidate import Candidate
from experiment import execute
from stability import rotation_change, with_targets


def main():
    out = OUT / "large-edit-v01"
    out.mkdir(exist_ok=False)
    source = ROOT / "output/mano-m01b/synthetic-v01"
    base = read(source / "right_open/observation.json")
    target = read(source / "right_index_medium/observation.json")
    common = read(source / "right_open/common.json")
    obs = with_targets(
        base,
        np.array(target["xy_original_pixels"]),
        {
            "kind": "known_feasible_synthetic_edit",
            "source": "saved right_index_medium XY only; no pose truth supplied",
        },
    )
    delta = np.array(target["xy_original_pixels"]) - np.array(base["xy_original_pixels"])
    records = []
    for arm in ["frozen", "stability", "combined"]:
        s = Candidate(
            MODELS, read(OUT / "candidate-protocol.json"), arm != "frozen", arm == "combined"
        )
        dest = out / arm
        dest.mkdir()
        dump(dest / "observation.json", obs)
        dump(dest / "common.json", common)
        for route in ["P", "FullPosePerturbed"]:
            src = source / "right_open" / f"{route}_solved.npz"
            x = np.load(src)["x"]
            r = execute(s, dest / route, obs, common, x)
            r.update(
                arm=arm,
                route=route,
                target_tip_shift_px=float(np.linalg.norm(delta[8])),
                target_max_shift_px=float(np.linalg.norm(delta, axis=1).max()),
                pose_change=rotation_change(
                    np.load(dest / route / "solved.npz")["hand_pose"], np.load(src)["hand_pose"]
                ),
            )
            records.append(r)
            dump(out / "results.json", records)
            print(
                arm,
                route,
                round(r["target_tip_shift_px"], 1),
                round(r["solved"]["max_pixels"], 2),
                round(r["pose_change"]["joint_max_deg"], 1),
                flush=True,
            )


if __name__ == "__main__":
    main()
