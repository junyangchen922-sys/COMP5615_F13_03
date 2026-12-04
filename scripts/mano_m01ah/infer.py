"""HaMeR full MANO prediction experiment. Never calls the 21-point adapter."""

import argparse
import hashlib
import importlib.metadata
import json
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import smplx
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from mano_m01a.native import canonical  # noqa: E402
from runtime import OfficialRuntime as HaMeREstimator  # noqa: E402
from runtime import read_rgb as _read_rgb_image  # noqa: E402


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def js(path, value):
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def image(path, rgb):
    ok, data = cv2.imencode(".png", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    assert ok
    data.tofile(str(path))


def array(t):
    return t.detach().cpu().numpy()


def apply_affine(points, matrix):
    return np.c_[points, np.ones(len(points))] @ matrix.T


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--hamer-root", required=True)
    p.add_argument("--models", required=True)
    p.add_argument("--cases", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--max-hands", type=int)
    p.add_argument("--device", default="cuda")
    args = p.parse_args()
    hr = Path(args.hamer_root).resolve()
    models = Path(args.models).resolve()
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=False)
    ckpt = hr / "_DATA/hamer_ckpts/checkpoints/hamer.ckpt"
    cfg = ckpt.parent.parent / "model_config.yaml"
    detector = ROOT / "models/hand_landmarker.task"
    required = [
        ckpt,
        cfg,
        hr / "_DATA/data/mano_mean_params.npz",
        hr / "_DATA/data/mano/MANO_RIGHT.pkl",
        models / "MANO_RIGHT.pkl",
        models.parent / "LICENSE.txt",
        hr / "LICENSE.md",
        detector,
    ]
    audit = {
        "files": {str(x): {"bytes": x.stat().st_size, "sha256": sha(x)} for x in required},
        "hamer_commit": subprocess.check_output(
            ["git", "-C", str(hr), "rev-parse", "HEAD"], text=True
        ).strip(),
        "hamer_dirty": subprocess.check_output(
            ["git", "-C", str(hr), "status", "--porcelain"], text=True
        ),
        "python": sys.version,
        "versions": {
            name: importlib.metadata.version(name)
            for name in ["torch", "smplx", "numpy", "chumpy", "mediapipe", "pytorch-lightning"]
        },
        "checkpoint_source": (
            "https://www.cs.utexas.edu/~pavlakos/hamer/data/hamer_demo_data.tar.gz"
        ),
        "source_basis": (
            "URL in local official download_models; local checkpoint origin "
            "not independently signed"
        ),
        "device": args.device,
        "publication_ready": False,
    }
    js(out / "audit.json", audit)
    torch.set_num_threads(1)
    torch.backends.cuda.matmul.allow_tf32 = False
    start = time.perf_counter()
    estimator = HaMeREstimator(
        detector, hamer_root=hr, checkpoint_path=ckpt, device=args.device, rescale_factor=2.0
    )
    audit["load_seconds"] = time.perf_counter() - start
    audit["gpu"] = torch.cuda.get_device_name() if args.device == "cuda" else None
    from hamer.datasets.utils import gen_trans_from_patch_cv
    from hamer.utils.renderer import cam_crop_to_full

    layer = (
        smplx.MANOLayer(
            str(models), is_rhand=True, use_pca=False, flat_hand_mean=True, num_betas=10
        )
        .to(args.device)
        .eval()
    )
    audit["effective_config"] = estimator._model_cfg.dump()
    audit["native_buffer_differences"] = {
        k: float((getattr(layer, k) - getattr(estimator._model.mano, k)).abs().max())
        for k in ["v_template", "shapedirs", "posedirs", "J_regressor", "lbs_weights", "parents"]
    }
    js(out / "audit.json", audit)
    if any(v > 1e-7 for v in audit["native_buffer_differences"].values()):
        raise RuntimeError("Checkpoint MANO buffers differ from M01-A asset; stop comparison")
    with torch.no_grad():
        rest = layer(betas=torch.zeros(1, 10, device=args.device))
        j0 = array(rest.joints[0])
        basis = canonical(j0)
    cases = json.loads(Path(args.cases).read_text(encoding="utf-8-sig"))
    results = []
    total = 0
    try:
        for case in cases:
            src = Path(case["image"])
            rgb = _read_rgb_image(src)
            h, w = rgb.shape[:2]
            caseout = out / case["id"]
            caseout.mkdir()
            image(caseout / "photo.png", rgb)
            detection = estimator.detect(rgb)
            boxes = estimator._boxes(detection.hands, w, h)
            labels = np.array(
                [1.0 if hand.handedness == "Right" else 0.0 for hand in detection.hands],
                dtype=np.float32,
            )
            js(
                caseout / "input.json",
                {
                    "source": str(src),
                    "sha256": sha(src),
                    "width": w,
                    "height": h,
                    "category": case.get("category"),
                    "detection_count": len(boxes),
                    "box_only_use": True,
                    "detector_joints_never_used_to_fit_pose": True,
                },
            )
            if not len(boxes):
                results.append({"case": case["id"], "status": "no_detection"})
                continue
            dataset = estimator._dataset_type(
                estimator._model_cfg, rgb[:, :, ::-1].copy(), boxes, labels, rescale_factor=2.0
            )
            for i, hand in enumerate(detection.hands):
                if args.max_hands is not None and total >= args.max_hands:
                    break
                side = "right" if labels[i] else "left"
                folder = caseout / f"{i:02d}_{side}"
                folder.mkdir()
                item = dataset[i]
                batch = torch.utils.data.default_collate([item])
                batch = estimator._recursive_to(batch, args.device)
                if args.device == "cuda":
                    torch.cuda.synchronize()
                t = time.perf_counter()
                with torch.no_grad():
                    raw = estimator._model(batch)
                if args.device == "cuda":
                    torch.cuda.synchronize()
                seconds = time.perf_counter() - t
                params = {k: v.detach().clone() for k, v in raw["pred_mano_params"].items()}
                params["global_orient"] = params["global_orient"].reshape(1, 1, 3, 3)
                params["hand_pose"] = params["hand_pose"].reshape(1, 15, 3, 3)
                saved = {k: array(v[0]) for k, v in params.items()}
                for k in [
                    "pred_vertices",
                    "pred_keypoints_3d",
                    "pred_keypoints_2d",
                    "pred_cam",
                    "pred_cam_t",
                    "focal_length",
                ]:
                    saved[k] = array(raw[k][0])
                saved["normalized_crop"] = array(batch["img"][0])
                np.savez_compressed(folder / "prediction.npz", **saved)
                S = int(estimator._model_cfg.MODEL.IMAGE_SIZE)
                focal = float(estimator._model_cfg.EXTRA.FOCAL_LENGTH)
                box_size = float(item["box_size"])
                center = np.asarray(item["box_center"], float)
                flipped = side == "left"
                cx = w - center[0] - 1 if flipped else center[0]
                affine = gen_trans_from_patch_cv(cx, center[1], box_size, box_size, S, S, 1.0, 0.0)
                A = np.eye(3)
                A[:2] = affine
                flip = np.eye(3)
                if flipped:
                    flip[0] = [-1, 0, w - 1]
                crop_from_original = A @ flip
                original_from_crop = np.linalg.inv(crop_from_original)
                crop = (
                    saved["normalized_crop"].transpose(1, 2, 0)
                    * np.array(estimator._model_cfg.MODEL.IMAGE_STD)
                    * 255
                    + np.array(estimator._model_cfg.MODEL.IMAGE_MEAN) * 255
                )
                crop = np.clip(np.rint(crop), 0, 255).astype(np.uint8)
                image(folder / "crop_256.png", crop)
                image(folder / "network_192.png", crop[:, 32:-32])
                cam = saved["pred_cam"]
                camt = saved["pred_cam_t"]
                fullcam_input = raw["pred_cam"].detach().clone()
                fullcam_input[:, 1] *= 2 * labels[i] - 1
                full_focal = focal / S * max(w, h)
                fullcam = array(
                    cam_crop_to_full(
                        fullcam_input,
                        batch["box_center"].float(),
                        batch["box_size"].float(),
                        batch["img_size"].float(),
                        full_focal,
                    )[0]
                )
                rotations = np.concatenate([saved["global_orient"], saved["hand_pose"]])
                det = np.linalg.det(rotations)
                ortho = np.max(np.abs(rotations @ rotations.transpose(0, 2, 1) - np.eye(3)))
                versions = {}
                for route in ["AH1", "AH2"]:
                    betas = params["betas"] if route == "AH1" else torch.zeros_like(params["betas"])
                    with torch.no_grad():
                        native = layer(
                            global_orient=params["global_orient"],
                            hand_pose=params["hand_pose"],
                            betas=betas,
                        )
                    v = array(native.vertices[0])
                    j = array(native.joints[0])
                    error = (
                        float(np.max(np.abs(v - saved["pred_vertices"])))
                        if route == "AH1"
                        else None
                    )
                    if route == "AH1" and error > 5e-7:
                        raise RuntimeError(f"Native vertex mismatch {error}")
                    vcam = v + camt
                    uv = vcam[:, :2] / vcam[:, 2, None] * focal + S / 2
                    uv_orig = apply_affine(uv, original_from_crop[:2])
                    jcam = j + camt
                    juv = apply_affine(
                        jcam[:, :2] / jcam[:, 2, None] * focal + S / 2, original_from_crop[:2]
                    )
                    mirror = np.array([(-1 if flipped else 1), 1, 1])
                    physical = v * mirror
                    official_cam_v = physical + fullcam
                    official_uv = official_cam_v[:, :2] / official_cam_v[
                        :, 2, None
                    ] * full_focal + [w / 2, h / 2]
                    # Display only: remove AH1 root rotation, same beta=0 wrist and scale for both
                    # routes.
                    R = saved["global_orient"][0]
                    vdisplay = (v - j0[0]) @ R + j0[0]
                    jdisplay = (j - j0[0]) @ R + j0[0]
                    display_basis = basis.copy()
                    faces = layer.faces.copy()
                    if flipped:
                        vdisplay *= np.array([-1, 1, 1])
                        jdisplay *= np.array([-1, 1, 1])
                        origin = j0[0] * np.array([-1, 1, 1])
                        display_basis = np.diag([-1, 1, 1]) @ basis @ np.diag([1, 1, -1])
                        faces = faces[:, [0, 2, 1]]
                    else:
                        origin = j0[0]
                    np.savez_compressed(
                        folder / f"{side}_{route}.npz",
                        vertices=vdisplay,
                        joints=jdisplay,
                        faces=faces,
                        parents=layer.parents.cpu().numpy(),
                        basis=display_basis,
                        origin=origin,
                        raw_vertices=v,
                        raw_joints=j,
                        physical_vertices=physical,
                        projected_vertices=uv_orig,
                        projected_joints=juv,
                        official_full_projected_vertices=official_uv,
                        betas=array(betas[0]),
                        global_orient=saved["global_orient"],
                        hand_pose=saved["hand_pose"],
                    )
                    versions[route] = {
                        "official_mesh_max_abs_error_native": error,
                        "betas": array(betas[0]).tolist(),
                        "display_transform": (
                            "remove common predicted global rotation around beta=0 wrist, then"
                            " one left reflection; fixed beta=0 camera frame for both; raw "
                            "mesh and unaligned projections retained"
                        ),
                        "crop_to_original_vs_official_full_px_max": float(
                            np.linalg.norm(uv_orig - official_uv, axis=1).max()
                        ),
                    }
                rt = apply_affine(
                    apply_affine(np.array([[0, 0], [w, h], center]), crop_from_original[:2]),
                    original_from_crop[:2],
                )
                roundtrip = float(np.abs(rt - np.array([[0, 0], [w, h], center])).max())
                meta = {
                    "case": case["id"],
                    "hand_index": i,
                    "side": side,
                    "handedness_score": hand.handedness_score,
                    "handedness_source": "MediaPipe crop label, not manually verified ground truth",
                    "bbox": boxes[i].tolist(),
                    "box_center": center.tolist(),
                    "box_size": box_size,
                    "rescale_factor": 2.0,
                    "input_size": [w, h],
                    "crop_size": [S, S],
                    "backbone_crop_columns": [32, 224],
                    "crop_from_original": crop_from_original.tolist(),
                    "original_from_crop": original_from_crop.tolist(),
                    "crop_affine_roundtrip_max_px": roundtrip,
                    "raw_pred_cam": cam.tolist(),
                    "raw_pred_cam_t": camt.tolist(),
                    "official_full_cam_t": fullcam.tolist(),
                    "official_full_focal": full_focal,
                    "mirror_once": flipped,
                    "projection_primary": (
                        "exact crop perspective then inverse preprocessing affine; no joint fit"
                    ),
                    "interhand_depth": (
                        "unknown; independently predicted camera depths are not shared "
                        "physical depth"
                    ),
                    "native_parameters": (
                        "full local and root rotation matrices; no additional hand mean"
                    ),
                    "rotation_determinants_range": [float(det.min()), float(det.max())],
                    "rotation_orthogonality_max": float(ortho),
                    "inference_seconds": seconds,
                    "routes": versions,
                    "publication_ready": False,
                }
                js(folder / "parameters.json", meta)
                results.append(
                    {
                        "case": case["id"],
                        "hand": i,
                        "side": side,
                        "folder": str(folder.relative_to(out)),
                        "seconds": seconds,
                        "status": "inferred_verified",
                    }
                )
                total += 1
                js(out / "results.json", results)
                print(
                    case["id"],
                    i,
                    side,
                    seconds,
                    "mesh_error",
                    versions["AH1"]["official_mesh_max_abs_error_native"],
                    flush=True,
                )
    finally:
        estimator.close()
    js(out / "results.json", results)


if __name__ == "__main__":
    main()
