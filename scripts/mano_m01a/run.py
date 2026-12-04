"""Evaluate full native poses with official smplx LBS and corrective blend shapes."""

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np
import torch
from actions import calibrate, closure_candidates, recipes, scans
from native import FINGERS, TIPS, canonical, evaluate, model_for, sha, write_json


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--models", default=os.environ.get("MANO_MODEL_DIR"))
    p.add_argument("--output", required=True)
    p.add_argument("--mode", choices=["scan", "actions", "closure", "local"], required=True)
    args = p.parse_args()
    root = Path(args.models or "MISSING_MODEL_DIR")
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(1)
    summary = []
    for side in ("right", "left"):
        model = model_for(root, side)
        v0, j0, _ = evaluate(model)
        basis = canonical(j0)
        axes, palm = calibrate(v0, j0, basis, side)
        write_json(
            out / f"{side}_axes.json",
            {
                "palm_native": palm.tolist(),
                "bind_rotations": (
                    "identity; translations from shaped joint regressor, parents preserved"
                ),
                "axes": axes,
            },
        )
        if args.mode == "scan":
            cases = [
                (
                    name,
                    pose,
                    {"joint": idx, "angle_degrees": deg, "kind": "independent +/- native scan"},
                )
                for name, pose, idx, deg in scans(axes)
            ]
        elif args.mode == "local":
            cases = []
            for degree in (45, 65, 85):
                pose = np.zeros((15, 3))
                pose[1] = np.array(axes["2"]["flexion_native"]) * np.deg2rad(degree)
                cases.append(
                    (
                        f"index_PIP_only_{degree}",
                        pose,
                        {
                            "kind": "isolated PIP diagnostic; no other finger moves",
                            "degrees": degree,
                        },
                    )
                )
            mean_axis = model_for(root, side, True).hand_mean.numpy().reshape(15, 3)[1]
            mean_axis = mean_axis / np.linalg.norm(mean_axis)
            pose = np.zeros((15, 3))
            pose[1] = mean_axis * np.deg2rad(85)
            cases.append(
                (
                    "index_PIP_mean_axis_85",
                    pose,
                    {
                        "kind": (
                            "axis sensitivity using native mean vector direction, not a certified "
                            "hinge"
                        ),
                        "degrees": 85,
                    },
                )
            )
            pose = np.zeros((15, 3))
            for idx, deg in zip(FINGERS["index"], (65, 85, 45), strict=True):
                pose[idx - 1] = np.array(axes[str(idx)]["flexion_native"]) * np.deg2rad(deg)
            cases.append(
                (
                    "index_fist_angles_alone",
                    pose,
                    {
                        "kind": "same index rotations as initial fist, other fingers neutral",
                        "degrees": [65, 85, 45],
                    },
                )
            )
        elif args.mode == "closure":
            cases = list(closure_candidates(axes, basis))
        else:
            cases = list(recipes(axes, basis))
        for name, pose, description in cases:
            start = time.perf_counter()
            v, j, full = evaluate(model, pose)
            seconds = time.perf_counter() - start
            prefix = f"{side}_{name}"
            dest = out / f"{prefix}.npz"
            np.savez_compressed(
                dest,
                vertices=v,
                joints=j,
                faces=model.faces,
                parents=model.parents.numpy(),
                basis=basis,
                origin=j0[0],
                pose=full,
            )
            record = {
                "schema": "mano-m01a-full-pose-v1",
                "name": prefix,
                "side": side,
                "asset_sha256": sha(root / f"MANO_{side.upper()}.pkl"),
                "betas": [0.0] * 10,
                "global_orient_axis_angle_rad": [0.0] * 3,
                "translation_native": [0.0] * 3,
                "hand_pose_axis_angle_rad": pose.reshape(45).tolist(),
                "use_pca": False,
                "flat_hand_mean": True,
                "unit_note": (
                    "native units; metre interpretation is a convention, numeric geometry preserved"
                ),
                "description": description,
                "geometry_sha256": sha(dest),
                "evaluation_seconds": seconds,
                "publication_ready": False,
            }
            if args.mode == "scan":
                idx = description["joint"]
                finger = axes[str(idx)]["finger"]
                tip = TIPS[finger]
                record["tip_displacement_palmward_native"] = float(np.dot(v[tip] - v0[tip], palm))
                # Independent joint endpoint displacement does not include pose blend shapes.
                ids = FINGERS[finger]
                end = ids[ids.index(idx) + 1] if idx != ids[-1] else None
                record["child_joint_palmward_native"] = (
                    None if end is None else float(np.dot(j[end] - j0[end], palm))
                )
            lengths0 = np.linalg.norm(j0[1:] - j0[model.parents.numpy()[1:]], axis=1)
            lengths = np.linalg.norm(j[1:] - j[model.parents.numpy()[1:]], axis=1)
            record["max_bone_length_delta_native"] = float(np.abs(lengths - lengths0).max())
            record["all_finite"] = bool(np.isfinite(v).all() and np.isfinite(j).all())
            write_json(out / f"{prefix}.json", record)
            summary.append(record)
    write_json(out / "summary.json", summary)
    print(
        json.dumps(
            {
                "count": len(summary),
                "finite": all(x["all_finite"] for x in summary),
                "max_bone_delta": max(x["max_bone_length_delta_native"] for x in summary),
                "native_eval_seconds": sum(x["evaluation_seconds"] for x in summary),
                "scan_sign_mismatches": [
                    x["name"]
                    for x in summary
                    if "angle_degrees" in x["description"]
                    and x["tip_displacement_palmward_native"] * x["description"]["angle_degrees"]
                    <= 0
                ],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
