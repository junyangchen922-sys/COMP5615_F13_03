"""Read-only MANO asset audit; native geometry stays in ignored local output."""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import smplx
import torch

# Legacy MANO pickles contain chumpy objects. Compatibility is process-local.
for name, value in {
    "bool": bool,
    "int": int,
    "float": float,
    "complex": complex,
    "object": object,
    "unicode": str,
    "str": str,
}.items():
    if name not in np.__dict__:
        setattr(np, name, value)

FINGERS = {
    "index": [1, 2, 3],
    "middle": [4, 5, 6],
    "pinky": [7, 8, 9],
    "ring": [10, 11, 12],
    "thumb": [13, 14, 15],
}
TIPS = {"index": 320, "middle": 443, "pinky": 671, "ring": 554, "thumb": 744}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2), encoding="utf-8")


def unit(v):
    return v / np.linalg.norm(v)


def model_for(root, side, mean=False):
    return smplx.MANO(
        str(root), is_rhand=side == "right", use_pca=False, flat_hand_mean=not mean, num_betas=10
    ).eval()


def evaluate(model, pose=None, orient=None, trans=None):
    with torch.no_grad():
        result = model(
            betas=torch.zeros(1, 10),
            hand_pose=torch.tensor(
                np.zeros((1, 45)) if pose is None else np.asarray(pose).reshape(1, 45),
                dtype=torch.float32,
            ),
            global_orient=torch.tensor(
                np.zeros((1, 3)) if orient is None else np.asarray(orient).reshape(1, 3),
                dtype=torch.float32,
            ),
            transl=torch.tensor(
                np.zeros((1, 3)) if trans is None else np.asarray(trans).reshape(1, 3),
                dtype=torch.float32,
            ),
            return_full_pose=True,
        )
    return result.vertices[0].numpy(), result.joints[0].numpy(), result.full_pose[0].numpy()


def canonical(j):
    y = unit(j[4] - j[0])
    x = unit((j[1] - j[7]) - np.dot(j[1] - j[7], y) * y)
    z = unit(np.cross(x, y))
    return np.stack([x, y, z], axis=1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--models", default=os.environ.get("MANO_MODEL_DIR"))
    p.add_argument("--output", required=True)
    args = p.parse_args()
    root = Path(args.models or "MISSING_MODEL_DIR")
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(1)
    report = {
        "python": sys.version,
        "torch": torch.__version__,
        "numpy": np.__version__,
        "smplx": "0.1.28",
        "asset_directory_label": (
            "mano_v1_2; official v1.2 models unchanged from v1.1; no official checksum available"
        ),
        "fixed_betas": [0.0] * 10,
        "files": {},
        "hands": {},
    }
    report["loader_source_sha256"] = sha(Path(smplx.__file__).with_name("body_models.py"))
    report["lbs_source_sha256"] = sha(Path(smplx.__file__).with_name("lbs.py"))
    for side in ("right", "left"):
        path = root / f"MANO_{side.upper()}.pkl"
        raw = path.read_bytes()
        if raw.startswith(b"version https://git-lfs"):
            raise ValueError("LFS pointer, not asset")
        report["files"][path.name] = {"bytes": len(raw), "sha256": sha(path)}
        model = model_for(root, side)
        v, j, pose = evaluate(model)
        mv, mj, mp = evaluate(model_for(root, side, True))
        basis = canonical(j)
        origin = j[0]
        np.savez_compressed(
            out / f"{side}_neutral.npz",
            vertices=v,
            joints=j,
            faces=model.faces,
            parents=model.parents.numpy(),
            basis=basis,
            origin=origin,
            weights=model.lbs_weights.numpy(),
            pose=pose,
        )
        np.savez_compressed(
            out / f"{side}_mean.npz",
            vertices=mv,
            joints=mj,
            faces=model.faces,
            parents=model.parents.numpy(),
            basis=basis,
            origin=origin,
            pose=mp,
        )
        tensors = {
            "v_template": model.v_template,
            "shapedirs": model.shapedirs,
            "posedirs": model.posedirs,
            "J_regressor": model.J_regressor,
            "weights": model.lbs_weights,
        }
        assert all(np.isfinite(t.detach().numpy()).all() for t in tensors.values())
        assert np.isfinite(v).all() and np.isfinite(j).all()
        report["hands"][side] = {
            "components": {k: list(t.shape) for k, t in tensors.items()},
            "faces": list(model.faces.shape),
            "parents": model.parents.tolist(),
            "native_bounds": np.ptp(v, axis=0).tolist(),
            "neutral_template_max_deviation_native_units": float(
                np.abs(v - model.v_template.numpy()).max()
            ),
            "weight_sum_max_error": float(np.abs(model.lbs_weights.numpy().sum(1) - 1).max()),
            "mean_vs_flat_surface_rms_native_units": float(
                np.sqrt(np.mean(np.sum((v - mv) ** 2, axis=1)))
            ),
            "basis_columns_native": basis.tolist(),
            "wrist_native": origin.tolist(),
            "joint_positions_native": j.tolist(),
            "mean_full_pose_axis_angle_radians": mp.tolist(),
        }
    licence = root.parent / "LICENSE.txt"
    report["files"]["LICENSE.txt"] = {"bytes": licence.stat().st_size, "sha256": sha(licence)}
    write_json(out / "audit.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
