"""Replay a saved full native pose without compression or observation fitting."""

import argparse
import json
import os
from pathlib import Path

import numpy as np
import torch
from native import canonical, evaluate, model_for, sha, write_json


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--models", default=os.environ.get("MANO_MODEL_DIR"))
    p.add_argument("--pose", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    data = json.loads(Path(a.pose).read_text(encoding="utf-8"))
    root = Path(a.models or "MISSING_MODEL_DIR")
    out = Path(a.output)
    if data.get("schema") != "mano-m01a-full-pose-v1":
        raise ValueError("Not a saved complete native pose")
    if data["side"] not in ("left", "right"):
        raise ValueError("Invalid side")
    if data["asset_sha256"] != sha(root / f"MANO_{data['side'].upper()}.pkl"):
        raise ValueError("Asset hash mismatch; do not silently substitute models")
    if data["betas"] != [0.0] * 10 or data["use_pca"] or not data["flat_hand_mean"]:
        raise ValueError("This M01-A contract requires beta zero and explicit full pose")
    out.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(1)
    model = model_for(root, data["side"])
    _, j0, _ = evaluate(model)
    v, j, full = evaluate(
        model,
        data["hand_pose_axis_angle_rad"],
        data["global_orient_axis_angle_rad"],
        data["translation_native"],
    )
    assert np.isfinite(v).all() and np.isfinite(j).all()
    np.savez_compressed(
        out / f"{data['name']}.npz",
        vertices=v,
        joints=j,
        faces=model.faces,
        parents=model.parents.numpy(),
        basis=canonical(j0),
        origin=j0[0],
        pose=full,
    )
    write_json(
        out / "replay.json",
        {
            "source_pose_sha256": sha(a.pose),
            "model_sha256": data["asset_sha256"],
            "publication_ready": False,
            "route": "MANO native full pose, no 21 point reconstruction",
        },
    )
    print(out)


if __name__ == "__main__":
    main()
