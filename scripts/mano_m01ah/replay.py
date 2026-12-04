"""Offline replay of complete matrices, independently of HaMeR and 21-point fitting."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import smplx
import torch
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from mano_m01a.native import model_for  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    parser.add_argument("--models", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    run, output = Path(args.run), Path(args.output)
    output.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(1)
    layer = smplx.MANOLayer(
        args.models, is_rhand=True, use_pca=False, flat_hand_mean=True, num_betas=10
    ).eval()
    axis_angle_model = model_for(args.models, "right")
    records = []
    for row in json.loads((run / "results.json").read_text()):
        if row["status"] != "inferred_verified":
            continue
        folder = run / row["folder"]
        dest = output / row["folder"]
        dest.mkdir(parents=True)
        raw = np.load(folder / "prediction.npz")
        meta = json.loads((folder / "parameters.json").read_text())
        pose = {
            "representation": "complete parent-local rotation matrices, column vectors",
            "asset": "MANO_RIGHT.pkl for BOTH labels; left reflection after skinning",
            "unit": "native metre-scale MANO coordinates; no scaling applied",
            "global_orient": raw["global_orient"].tolist(),
            "hand_pose": raw["hand_pose"].tolist(),
            "betas": raw["betas"].tolist(),
            "parents": layer.parents.tolist(),
            "pred_cam": raw["pred_cam"].tolist(),
            "pred_cam_t": raw["pred_cam_t"].tolist(),
            "crop_from_original": meta["crop_from_original"],
            "original_from_crop": meta["original_from_crop"],
            "handedness": row["side"],
            "publication_ready": False,
        }
        (dest / "complete_pose.json").write_text(json.dumps(pose, indent=2), encoding="utf-8")
        restored = json.loads((dest / "complete_pose.json").read_text())
        params = {
            k: torch.tensor(np.asarray(restored[k])[None], dtype=torch.float32)
            for k in ["global_orient", "hand_pose", "betas"]
        }
        for k in params:
            np.testing.assert_array_equal(params[k][0].numpy(), raw[k])
        routes = {}
        for route in ["AH1", "AH2"]:
            saved = np.load(folder / f"{row['side']}_{route}.npz")
            betas = params["betas"] if route == "AH1" else torch.zeros_like(params["betas"])
            with torch.no_grad():
                native = layer(
                    global_orient=params["global_orient"],
                    hand_pose=params["hand_pose"],
                    betas=betas,
                )
                repeat = layer(
                    global_orient=params["global_orient"],
                    hand_pose=params["hand_pose"],
                    betas=betas,
                )
                aa = axis_angle_model(
                    global_orient=torch.tensor(
                        Rotation.from_matrix(raw["global_orient"]).as_rotvec(), dtype=torch.float32
                    ),
                    hand_pose=torch.tensor(
                        Rotation.from_matrix(raw["hand_pose"]).as_rotvec().reshape(1, 45),
                        dtype=torch.float32,
                    ),
                    betas=betas,
                )
            vertices = native.vertices[0].numpy()
            assert np.isfinite(vertices).all()
            np.testing.assert_array_equal(native.vertices.numpy(), repeat.vertices.numpy())
            np.testing.assert_allclose(vertices, saved["raw_vertices"], atol=1e-6, rtol=0)
            np.testing.assert_allclose(vertices, aa.vertices[0].numpy(), atol=1e-6, rtol=0)
            np.testing.assert_array_equal(saved["global_orient"], raw["global_orient"])
            np.testing.assert_array_equal(saved["hand_pose"], raw["hand_pose"])
            np.testing.assert_array_equal(saved["betas"], betas[0].numpy())
            mirror = np.array([-1, 1, 1]) if row["side"] == "left" else np.ones(3)
            np.testing.assert_array_equal(
                saved["physical_vertices"], saved["raw_vertices"] * mirror
            )
            expected_faces = layer.faces[:, [0, 2, 1]] if row["side"] == "left" else layer.faces
            np.testing.assert_array_equal(saved["faces"], expected_faces)
            camv = saved["raw_vertices"] + raw["pred_cam_t"]
            crop_uv = camv[:, :2] / camv[:, 2, None] * raw["focal_length"] + 128
            inv = np.array(meta["original_from_crop"])
            projected = np.c_[crop_uv, np.ones(len(crop_uv))] @ inv[:2].T
            np.testing.assert_allclose(projected, saved["projected_vertices"], atol=1e-4, rtol=0)
            np.savez_compressed(
                dest / f"{route}_replayed.npz",
                vertices=vertices,
                joints=native.joints[0].numpy(),
                faces=layer.faces,
                global_orient=params["global_orient"].numpy(),
                hand_pose=params["hand_pose"].numpy(),
                betas=betas.numpy(),
            )
            routes[route] = {
                "cpu_vs_inference_max_abs_native": float(
                    abs(vertices - saved["raw_vertices"]).max()
                ),
                "M01A_axis_angle_vs_matrix_max_abs_native": float(
                    abs(vertices - aa.vertices[0].numpy()).max()
                ),
                "repeat_cpu_bitwise_identical": True,
                "complete_pose_json_roundtrip_exact": True,
                "unchanged_pose_expected_betas_single_mirror_verified": True,
            }
        predicted_joints = raw["pred_keypoints_3d"] + raw["pred_cam_t"]
        uv = predicted_joints[:, :2] / predicted_joints[:, 2, None] * raw["focal_length"] + 128
        projection_error = float(abs(uv - (raw["pred_keypoints_2d"] * 256 + 128)).max())
        assert projection_error < 1e-4
        records.append(
            {
                "folder": row["folder"],
                "routes": routes,
                "official_joint_projection_max_px": projection_error,
            }
        )
    report = {
        "status": "passed",
        "hands": records,
        "parameter_replay_requires_no_HaMeR_checkpoint": True,
        "asset_sha256": hashlib.sha256(
            (Path(args.models) / "MANO_RIGHT.pkl").read_bytes()
        ).hexdigest(),
        "comparison_tolerance_native": 1e-6,
        "naturalness_acceptance": "not implied by these tests",
    }
    (output / "verification.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
