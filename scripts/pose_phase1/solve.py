# ruff: noqa: E402
# Independent CLI; no Demo entrypoint is modified.
"""Solve a single hand from saved rig and soft observations; never accepts A truth."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "scripts"),
    str(ROOT / "src"),
    str(ROOT / "fingerspelling-asset-generator/src"),
]
from pose_phase1.rig import CanonicalRig
from pose_phase1.solver import Observations, UserTarget, solve_hand


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rig", type=Path, required=True)
    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="JSON: observations {points_m, confidence?, provenance?}, user_targets?",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rig = CanonicalRig.from_dict(json.loads(args.rig.read_text(encoding="utf-8-sig")))
    packet = json.loads(args.input.read_text(encoding="utf-8-sig"))
    if set(packet) - {"observations", "user_targets"}:
        raise ValueError(
            "Unexpected input fields; pose truth and case labels are not solver inputs"
        )
    obs = packet["observations"]
    targets = tuple(
        UserTarget(x["index"], tuple(x["position"]), x.get("weight", 1.0))
        for x in packet.get("user_targets", [])
    )
    result = solve_hand(
        rig,
        Observations(
            np.asarray(obs["points_m"]),
            obs.get("confidence"),
            obs.get("provenance", "standalone-input"),
        ),
        targets,
    )
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "input-original.json").write_bytes(args.input.read_bytes())
    (args.output / "rig.json").write_text(json.dumps(rig.to_dict(), indent=2), encoding="utf8")
    (args.output / "result.json").write_text(
        json.dumps(result.to_dict(rig), indent=2, allow_nan=False), encoding="utf8"
    )
    if result.pose is not None:
        (args.output / "complete-pose.json").write_text(
            json.dumps(result.pose.to_dict(rig), indent=2), encoding="utf8"
        )
        np.savez_compressed(
            args.output / "transforms.npz",
            posed_world=rig.fk(result.pose),
            skinning=rig.skinning(result.pose),
        )
    print(result.status, "saved to", args.output)
    return 0 if result.status == "accepted_with_ambiguity" else 2


if __name__ == "__main__":
    raise SystemExit(main())
