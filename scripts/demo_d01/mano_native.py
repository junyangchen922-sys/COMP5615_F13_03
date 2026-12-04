# ruff: noqa: E402
"""HaMeR full-pose import and MANO editing in the configured native environment.

No cloud calls. Historical M01 algorithms and assets remain immutable. Full
rotations enter MANOLayer directly; 21 points are edit targets, never pose storage.
"""

import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "scripts/mano_m01b")]
from scripts.demo_d01.target_fit import FIT_CONTRACT, palm_scale_ratio
from scripts.mano_m01ah.runtime import OfficialRuntime
from scripts.mano_m01b.core import DT, FINGERS, PALM_IDS, Solver
from scripts.mano_m01b.prepare import make_observation


def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def write(p, d):
    Path(p).write_text(json.dumps(d, indent=2, allow_nan=False), encoding="utf8")


def sha(p):
    h = hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def pixels(p):
    from PIL import Image

    with Image.open(p) as im:
        im = im.convert("RGB")
        return hashlib.sha256(str(im.size).encode() + im.tobytes()).hexdigest()


def detect(photo, detector):
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision
    from PIL import Image

    rgb = np.array(Image.open(photo).convert("RGB"))
    with vision.HandLandmarker.create_from_options(
        vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=Path(detector).read_bytes()),
            running_mode=vision.RunningMode.IMAGE,
            num_hands=2,
            min_hand_detection_confidence=0.3,
        )
    ) as d:
        result = d.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
    hands = []
    h, w = rgb.shape[:2]
    for i, pts in enumerate(result.hand_landmarks):
        xyz = np.array([[p.x, p.y, p.z] for p in pts])
        side = result.handedness[i][0].category_name.lower()
        box = np.r_[
            np.clip(xyz[:, :2], 0, 1).min(0) * [w, h], np.clip(xyz[:, :2], 0, 1).max(0) * [w, h]
        ]
        obs = make_observation(xyz, w, h, side)
        obs["handedness_score"] = float(result.handedness[i][0].score)
        hands.append({"side": side, "bbox": box.tolist(), "observation": obs})
    if not hands or len({h["side"] for h in hands}) != len(hands):
        raise ValueError("No unambiguous hand identities detected; review photograph")
    return rgb, hands


def validate_rotations(pred):
    r = np.concatenate(
        [pred["global_orient"].reshape(1, 3, 3), pred["hand_pose"].reshape(15, 3, 3)]
    )
    if not np.isfinite(r).all() or not np.isfinite(pred["betas"]).all():
        raise ValueError("Nonfinite full pose")
    if np.max(abs(r @ r.transpose(0, 2, 1) - np.eye(3))) > 1e-4 or np.min(np.linalg.det(r)) < 0.999:
        raise ValueError("Invalid rotation matrices")


def predictions(dest, request, solver, rgb, hands, asset_hash):
    cfg = request["resources"]
    hr = Path(cfg["hamer_root"])
    ckpt = hr / "_DATA/hamer_ckpts/checkpoints/hamer.ckpt"
    config = hr / "_DATA/hamer_ckpts/model_config.yaml"
    signature = {
        "photo_pixels_sha256": pixels(dest / "photo.png"),
        "checkpoint_sha256": sha(ckpt),
        "config_sha256": sha(config),
        "model_sha256": asset_hash,
        "runtime_sha256": sha(ROOT / "scripts/mano_m01ah/runtime.py"),
    }
    key = hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
    cache = Path(cfg["cache_root"]) / key
    if (cache / "complete.json").is_file():
        record = read(cache / "complete.json")
        if record["signature"] != signature:
            raise ValueError("Prediction cache identity mismatch")
        out = {}
        for hand in hands:
            side = hand["side"]
            path = cache / (side + ".npz")
            if sha(path) != record["files"][side]:
                raise ValueError("Prediction cache hash mismatch")
            with np.load(path, allow_pickle=False) as a:
                out[side] = {k: a[k].copy() for k in a.files}
            validate_rotations(out[side])
        return out, {
            "source": "verified full-pose cache",
            "cache": str(cache),
            **signature,
            "forward_calls": 0,
        }
    # Reuse only exact photo, side and bounding-box matches from audited M01-AH.
    out = {}
    for historic in cfg.get("historical_ah_runs", []):
        historic = Path(historic)
        if not (historic / "audit.json").is_file():
            continue
        audit = read(historic / "audit.json")
        hashes = {v.get("sha256") for v in audit.get("files", {}).values()}
        if not {signature["checkpoint_sha256"], asset_hash, signature["config_sha256"]} <= hashes:
            continue
        for row in read(historic / "results.json"):
            folder = historic / row.get("folder", "")
            photo = historic / row.get("case", "") / "photo.png"
            if not photo.is_file() or pixels(photo) != signature["photo_pixels_sha256"]:
                continue
            if row.get("status") != "inferred_verified":
                continue
            meta = read(folder / "parameters.json")
            for hand in hands:
                if (
                    row["side"] == hand["side"]
                    and np.linalg.norm(np.array(meta["bbox"]) - hand["bbox"]) <= 2
                ):
                    with np.load(folder / "prediction.npz", allow_pickle=False) as a:
                        out[hand["side"]] = {k: a[k].copy() for k in a.files}
                    validate_rotations(out[hand["side"]])
    forward_calls = 0
    if len(out) != len(hands):
        device = cfg.get("device", "cuda")
        if device == "cuda" and not torch.cuda.is_available():
            raise ValueError("Configured CUDA device unavailable; select CPU explicitly")
        runtime = OfficialRuntime(
            cfg["detector"], hamer_root=hr, checkpoint_path=ckpt, device=device, rescale_factor=2.0
        )
        try:
            for name in (
                "v_template",
                "shapedirs",
                "posedirs",
                "J_regressor",
                "lbs_weights",
                "parents",
            ):
                a = getattr(solver.layer, name).detach().cpu().double()
                b = getattr(runtime._model.mano, name).detach().cpu().double()
                if torch.max(abs(a - b)) > 1e-7:
                    raise ValueError("HaMeR checkpoint MANO differs from configured asset")
            labels = np.array([float(h["side"] == "right") for h in hands], np.float32)
            dataset = runtime._dataset_type(
                runtime._model_cfg,
                rgb[:, :, ::-1].copy(),
                np.array([h["bbox"] for h in hands], np.float32),
                labels,
                rescale_factor=2.0,
            )
            for i, hand in enumerate(hands):
                if hand["side"] in out:
                    continue
                batch = runtime._recursive_to(
                    torch.utils.data.default_collate([dataset[i]]), device
                )
                with torch.no_grad():
                    raw = runtime._model(batch)
                forward_calls += 1
                pred = {k: v[0].detach().cpu().numpy() for k, v in raw["pred_mano_params"].items()}
                for name in (
                    "pred_vertices",
                    "pred_cam",
                    "pred_cam_t",
                    "pred_keypoints_3d",
                    "pred_keypoints_2d",
                ):
                    pred[name] = raw[name][0].detach().cpu().numpy()
                for name in ("box_center", "box_size", "img_size"):
                    pred[name] = batch[name][0].detach().cpu().numpy()
                pred["normalized_crop"] = batch["img"][0].detach().cpu().numpy()
                pred["global_orient"] = pred["global_orient"].reshape(1, 3, 3)
                pred["hand_pose"] = pred["hand_pose"].reshape(15, 3, 3)
                validate_rotations(pred)
                out[hand["side"]] = pred
        finally:
            runtime.close()
    # Verify new/historical geometry before caching; cache reads verify hashes.
    # No mean-pose addition.
    for pred in out.values():
        with torch.no_grad():
            original = solver.layer(
                betas=torch.tensor(pred["betas"].reshape(1, 10), dtype=DT),
                global_orient=torch.tensor(pred["global_orient"].reshape(1, 1, 3, 3), dtype=DT),
                hand_pose=torch.tensor(pred["hand_pose"].reshape(1, 15, 3, 3), dtype=DT),
            )
        if np.max(abs(original.vertices[0].numpy() - pred["pred_vertices"])) > 2e-6:
            raise ValueError("Full parameter replay differs from HaMeR mesh")
    cache.mkdir(parents=True, exist_ok=True)
    files = {}
    for side, pred in out.items():
        np.savez_compressed(cache / (side + ".npz"), **pred)
        files[side] = sha(cache / (side + ".npz"))
    write(cache / "complete.json", {"signature": signature, "files": files})
    return out, {
        "source": "local HaMeR inference" if forward_calls else "audited historical full pose",
        "cache": str(cache),
        **signature,
        "forward_calls": forward_calls,
    }


def common_from_prediction(solver, pred, obs):
    # Preserve HaMeR global AND local rotations; fit only a shared projection scale/XY offset.
    root = pred["global_orient"].reshape(3, 3)
    common = solver.common(obs)
    common["root_matrix"] = root.tolist()
    x = solver.pack(pred["hand_pose"], common)
    with torch.no_grad():
        _, p, _, _ = solver.geometry(torch.tensor(x, dtype=DT))
    q = p.numpy()[:, :2] - solver.j0[0, :2]
    uv = np.array(obs["xy_canonical_pixels"])
    a = q[PALM_IDS] - q[PALM_IDS].mean(0)
    b = uv[PALM_IDS] - uv[PALM_IDS].mean(0)
    scale = float((a * b).sum() / max((a * a).sum(), 1e-12))
    if scale <= 0 or not np.isfinite(scale):
        raise ValueError("Photo/root orientation incompatible with positive projection scale")
    common["scale_pixels_per_native"] = scale
    common["translation_pixels"] = (uv[PALM_IDS].mean(0) - scale * q[PALM_IDS].mean(0)).tolist()
    common["initialization"] = (
        "full HaMeR global/local pose, beta=0; palm-only orthographic camera fit"
    )
    return x, common


def scene(solver, x, obs, common, pixel_scale, layout_z, origin_xy=(0.0, 0.0)):
    arrays, metrics = solver.snapshot(x, obs, common)
    factor = common["scale_pixels_per_native"] / pixel_scale

    def convert(uv, raw):
        return np.c_[
            (obs["width"] / 2 - uv[:, 0]) / pixel_scale + origin_xy[0],
            (obs["height"] / 2 - uv[:, 1]) / pixel_scale + origin_xy[1],
            (raw[:, 2] - solver.j0[0, 2]) * factor + layout_z,
        ]

    return (
        arrays,
        metrics,
        convert(arrays["projected_vertices"], arrays["raw_vertices"]),
        convert(arrays["projected_joints"], arrays["points21"]),
    )


class EditSolver(Solver):
    """M01-B objective with current-pose/depth continuity for explicit edits only.

    No rejected M01-B1 collision implementation. The projection scale is held
    fixed by removing its parameter from optimization; mesh shape is always beta=0.
    """

    def configure_edit(self, x0, z_targets, factor, changed):
        self.reference = torch.tensor(x0, dtype=DT)
        self.z_targets = torch.tensor(z_targets, dtype=DT)
        self.factor = factor
        indices = []
        for ids, point_ids, _ in FINGERS.values():
            if any(changed[j] for j in point_ids):
                indices.extend(k for idx in ids for k in range((idx - 1) * 3, idx * 3))
        # Preserve unrelated fingers exactly. Palm target edits may also adjust root/XY.
        if any(changed[j] for j in PALM_IDS):
            indices.extend([45, 46, 47, 49, 50])
        self.edit_indices = np.array(sorted(set(indices)), dtype=int)

    def residual(self, x, obs, common):
        base = super().residual(x, obs, common)
        _, pts, local, root = self.geometry(x)
        previous = self.rotations(self.reference[:45].reshape(15, 3))
        continuity = (local - previous).ravel() * 0.12
        # Unedited depth is a continuity prior, edited depth is an explicit user target.
        depth = (pts[:, 2] - self.z_targets) * self.factor / 0.004
        return torch.cat([base, continuity, depth])

    def edit(self, x0, obs, common):
        indices = self.edit_indices
        cache = {}
        start = time.perf_counter()

        def expand(y):
            base = torch.tensor(x0, dtype=DT)
            return base.index_copy(0, torch.tensor(indices, dtype=torch.long), y)

        def compute(y):
            if "x" not in cache or not np.array_equal(y, cache["x"]):
                t = torch.tensor(y, dtype=DT, requires_grad=True)

                def fn(v):
                    return self.residual(expand(v), obs, common)

                val = fn(t)
                jac = torch.autograd.functional.jacobian(fn, t, vectorize=True)
                cache.update(x=y.copy(), value=val.detach().numpy(), jac=jac.detach().numpy())
            return cache

        result = least_squares(
            lambda y: compute(y)["value"],
            x0[indices],
            jac=lambda y: compute(y)["jac"],
            max_nfev=self.cfg["max_nfev"],
            ftol=self.cfg["ftol"],
            xtol=self.cfg["xtol"],
            gtol=self.cfg["gtol"],
            x_scale="jac",
        )
        x = expand(torch.tensor(result.x, dtype=DT)).numpy()
        return x, {
            "numerical_converged": bool(result.success),
            "nfev": result.nfev,
            "seconds": time.perf_counter() - start,
            "message": str(result.message),
        }


class ImportSolver(EditSolver):
    """Fit the frozen editor skeleton in 3D; HaMeR supplies pose initialization."""

    def residual(self, x, obs, common):
        base = Solver.residual(self, x, obs, common)
        _, pts, local, _ = self.geometry(x)
        previous = self.rotations(self.reference[:45].reshape(15, 3))
        # Source skeleton is authoritative for preview placement, including Z.
        continuity = (local - previous).ravel() * 0.12
        depth = (pts[:, 2] - self.z_targets) * self.factor / 0.004
        if "target_fit_pixel_scale" in obs:
            # Do not robustly discard distant editor joints as image outliers.
            uv = self.project(pts, x, common)
            xy = (uv - torch.tensor(obs["xy_canonical_pixels"], dtype=DT))
            xy = xy / obs["target_fit_pixel_scale"] / 0.004
            return torch.cat([base, continuity, depth, xy.ravel()])
        return torch.cat([base, continuity, depth])


def fit_initial_targets(solver, result, meshes, targets, dest):
    """Fit all frozen XYZ targets using each hand's metric palm scale."""
    for i, hand in enumerate(result["hands"]):
        side, obs, common = hand["side"], hand["observation"], hand["common"]
        target = np.asarray(targets[side])
        points = np.asarray(hand["scene_points"])
        # Wrist separation is placement, not hand size. Calibrate each standard
        # MANO palm to the frozen 3D palm before locking scale for pose fitting.
        scale_ratio = palm_scale_ratio(points, target)
        common = {**common, "scale_pixels_per_native": common["scale_pixels_per_native"] * scale_ratio}
        hand["common"] = common
        hand["editor_palm_scale_ratio"] = scale_ratio
        uv = np.c_[
            obs["width"] / 2 - (target[:, 0] - result["scene_origin_xy_m"][0]) * result["pixel_scale"],
            obs["height"] / 2 - (target[:, 1] - result["scene_origin_xy_m"][1]) * result["pixel_scale"],
        ]
        if side == "left":
            uv[:, 0] = obs["width"] - 1 - uv[:, 0]
        obs = {**obs, "xy_canonical_pixels": uv.tolist(), "manual_weights": [1.0] * 21,
               "source": "frozen editor 3D targets", "target_fit_pixel_scale": result["pixel_scale"]}
        factor = common["scale_pixels_per_native"] / result["pixel_scale"]
        z = (target[:, 2] - hand["layout_z"]) / factor + solver.j0[0, 2]
        solver.configure_edit(np.asarray(hand["x"]), z, factor, np.ones(21, dtype=bool))
        x, info = solver.edit(np.asarray(hand["x"]), obs, common)
        arrays, metrics, vertices, fitted = scene(
            solver, x, obs, common, result["pixel_scale"], hand["layout_z"],
            result["scene_origin_xy_m"],
        )
        before = float(np.sqrt(np.mean(np.sum((points[:, :2] - target[:, :2])**2, axis=1))))
        after = float(np.sqrt(np.mean(np.sum((fitted[:, :2] - target[:, :2])**2, axis=1))))
        if (not np.isfinite(vertices).all()
                or np.linalg.norm(fitted - target) > np.linalg.norm(points - target) + 1e-8 or metrics["bone_length_max_change_native"] > 1e-6):
            raise ValueError("Initial MANO fit did not converge toward editor targets; previous skeleton retained")
        # A bounded solve can reach its evaluation budget while improving the fit.
        # Record that fact rather than claiming numerical convergence.
        metrics.update(initial_xy_rms_before_m=before, initial_xy_rms_after_m=after)
        hand.update(x=x.tolist(), observation=obs, scene_points=fitted.tolist(), metrics=metrics,
                    solve={**info, "mode": "initial frozen-editor XYZ fit"},
                    global_orient=arrays["global_orient"].tolist(), hand_pose=arrays["hand_pose"].tolist())
        meshes[f"vertices_{i}"], meshes[f"points_{i}"] = vertices, fitted
        meshes[f"raw_vertices_{i}"] = arrays["raw_vertices"]
        np.savez_compressed(dest / (side + "-complete.npz"), **arrays)


def run(dest):
    request = read(dest / "native-request.json")
    cfg = request["resources"]
    protocol = read(ROOT / "scripts/mano_m01b/protocol.json")
    solver = (EditSolver if request.get("prior") else ImportSolver)(cfg["mano_models"], protocol)
    asset_hash = sha(Path(cfg["mano_models"]) / "MANO_RIGHT.pkl")
    if asset_hash != cfg["mano_sha256"]:
        raise ValueError("MANO model hash does not match configured validated asset")
    write(
        dest / "solver-protocol.json",
        {
            "base": protocol,
            "adapter": "demo-mano-edit-v1",
            "source_sha256": sha(ROOT / "scripts/mano_m01b/core.py"),
            "native_adapter_sha256": sha(__file__),
            "full_pose_retained": True,
            "edit_scale_locked": True,
            "depth_sigma_scene_m": 0.004,
            "initial_import_depth_sigma_scene_m": 0.004,
            "initial_import_objective": "all 21 frozen editor XYZ targets; pose continuity; scale locked",
            "local_matrix_continuity_weight": 0.12,
            "rejected_b1_collision_used": False,
            "edit_dofs": (
                "only changed finger chains; root/XY only for changed palm targets; scale fixed"
            ),
        },
    )
    prior = Path(request["prior"]) if request.get("prior") else None
    result = {
        "scene_convention": "schema3-signer-right-up-away",
        "schema": "demo-mano-edit-v1",
        "fit_contract": FIT_CONTRACT,
        "asset_version": "mano-v1.2-right-mirrored-beta0",
        "asset_sha256": asset_hash,
        "betas": [0.0] * 10,
        "hands": [],
        "editor_targets": request.get("editor_targets", request["targets"]),
        "interhand_depth": "unknown; initial equal wrist depth, user layout retained",
        "publication_ready": False,
        "protocol_sha256": sha(dest / "solver-protocol.json"),
    }
    if prior:
        previous = read(prior / "native-state.json")
        if previous.get("scene_convention") != "schema3-signer-right-up-away":
            raise ValueError("Saved pose uses a different editor coordinate convention")
        if previous["asset_sha256"] != asset_hash:
            raise ValueError("Cannot resume a different MANO asset")
        result["initialization"] = previous["initialization"]
        result["pixel_scale"] = previous["pixel_scale"]
        result["scene_origin_xy_m"] = previous.get("scene_origin_xy_m", [0.0, 0.0])
        if "scene_alignment" in previous:
            result["scene_alignment"] = previous["scene_alignment"]
        if "contact_alignment" in previous:
            result["contact_alignment"] = {
                **previous["contact_alignment"], "scope": "initial import constraint"
            }
        result["interhand_depth"] = previous["interhand_depth"]
        for key in ("collision_refinement_review", "collision_refinement_protocol"):
            if key in previous:
                result[key] = previous[key]
        result["photo_pixels_sha256"] = previous["photo_pixels_sha256"]
        if result["photo_pixels_sha256"] != pixels(dest / "photo.png"):
            raise ValueError("Cannot apply saved pose to a different photograph")
        hands = previous["hands"]
        predictions_by_side = None
    else:
        rgb, hands = detect(dest / "photo.png", cfg["detector"])
        predictions_by_side, provenance = predictions(dest, request, solver, rgb, hands, asset_hash)
        result["initialization"] = provenance
        result["pixel_scale"] = rgb.shape[1] / 0.5
        result["scene_origin_xy_m"] = [0.0, 0.0]
        result["photo_pixels_sha256"] = pixels(dest / "photo.png")
    meshes = {}
    rejected = []
    for i, hand in enumerate(hands):
        side = hand["side"]
        obs = hand["observation"]
        layout_z = hand.get("layout_z", 0.0)
        info = {"numerical_converged": True, "seconds": 0.0, "nfev": 0, "mode": "full HaMeR import"}
        if prior:
            x0 = np.array(hand["x"])
            common = hand["common"]
            targets = np.array(request["targets"][side])
            before = np.array(hand["scene_points"])
            delta = targets - before
            x = x0.copy()
            if np.max(abs(delta)) < 1e-9:
                info["mode"] = "unchanged complete-pose replay"
            elif np.max(abs(delta - delta[0])) < 1e-7:
                # A wrist drag translates the whole hand without changing local rotations.
                shift = delta[0]
                mirror = -1 if side == "left" else 1
                common = {
                    **common,
                    "translation_pixels": (
                        np.array(common["translation_pixels"])
                        + result["pixel_scale"] * np.array([-mirror * shift[0], -shift[1]])
                    ).tolist(),
                }
                layout_z += float(shift[2])
                info["mode"] = "rigid layout translation"
            else:
                uv = np.c_[
                    obs["width"] / 2
                    - (targets[:, 0] - result["scene_origin_xy_m"][0]) * result["pixel_scale"],
                    obs["height"] / 2
                    - (targets[:, 1] - result["scene_origin_xy_m"][1]) * result["pixel_scale"],
                ]
                if side == "left":
                    uv[:, 0] = obs["width"] - 1 - uv[:, 0]
                obs = {
                    **obs,
                    "xy_canonical_pixels": uv.tolist(),
                    "source": "user targets from current complete pose",
                    "manual_weights": [1.0] * 21,
                }
                factor = common["scale_pixels_per_native"] / result["pixel_scale"]
                z = (targets[:, 2] - layout_z) / factor + solver.j0[0, 2]
                solver.configure_edit(x0, z, factor, np.linalg.norm(delta, axis=1) > 1e-7)
                x, info = solver.edit(x0, obs, common)
                info["mode"] = "constraint edit from current complete pose"
        else:
            pred = predictions_by_side[side]
            np.savez_compressed(dest / (side + "-hamer-raw.npz"), **pred)
            x, common = common_from_prediction(solver, pred, obs)
        arrays, metrics, vertices, points = scene(
            solver, x, obs, common, result["pixel_scale"], layout_z, result["scene_origin_xy_m"]
        )
        if not np.isfinite(vertices).all() or metrics["bone_length_max_change_native"] > 1e-6:
            rejected.append(side + ": invalid or changed skeleton lengths")
        if prior and info["mode"].startswith("constraint"):
            error = np.linalg.norm(points - targets, axis=1)
            metrics["edit_rms_m"] = float(np.sqrt(np.mean(error**2)))
            metrics["edit_max_m"] = float(error.max())
            old_violation = hand["metrics"]["rom_max_violation_degrees"]
            if (
                not info["numerical_converged"]
                or error.max() > 0.015
                or metrics["edit_rms_m"] > 0.005
            ):
                rejected.append(side + ": target not reached within fixed edit tolerance")
            if metrics["rom_max_violation_degrees"] > max(3.0, old_violation + 0.5):
                rejected.append(side + ": increased joint range violation")
        meshes[f"vertices_{i}"] = vertices
        meshes[f"faces_{i}"] = arrays["faces"]
        meshes[f"points_{i}"] = points
        meshes[f"raw_vertices_{i}"] = arrays["raw_vertices"]
        meshes[f"weights_{i}"] = solver.layer.lbs_weights.numpy()
        np.savez_compressed(dest / (side + "-complete.npz"), **arrays)
        result["hands"].append(
            {
                "side": side,
                "x": x.tolist(),
                "common": common,
                "observation": obs,
                "scene_points": points.tolist(),
                "layout_z": layout_z,
                "metrics": metrics,
                "solve": info,
                "global_orient": arrays["global_orient"].tolist(),
                "hand_pose": arrays["hand_pose"].tolist(),
                "betas": [0.0] * 10,
            }
        )
    if not prior:
        from .scene_alignment import align_import

        result.update(
            align_import(result["hands"], meshes, request["targets"], result["pixel_scale"])
        )
        result["interhand_depth"] = "editor wrist layout retained; relative depth not measured"
        fit_initial_targets(solver, result, meshes, request["targets"], dest)
        from .contact_alignment import preserve_contact

        result["contact_alignment"] = preserve_contact(
            result["hands"], meshes, request["targets"], result["pixel_scale"]
        )
        if result["contact_alignment"]["status"].startswith("rejected"):
            rejected.append("Initial fingertip contact requires too much movement; review targets")
        if result["contact_alignment"]["status"].startswith("preserved"):
            result["interhand_depth"] = "editor fingertip separation retained; depth not measured"
    for h in result["hands"]:
        error = np.linalg.norm(
            np.asarray(h["scene_points"])
            - np.asarray(result["editor_targets"][h["side"]]), axis=1
        )
        h["metrics"]["target_rms_m"] = float(np.sqrt(np.mean(error**2)))
        h["metrics"]["target_max_m"] = float(error.max())
    np.savez_compressed(dest / "meshes.npz", **meshes)
    result["rejection_reasons"] = rejected
    write(dest / "native-state.json", result)


def refine_collisions(dest):
    from .collision_refinement import CapsuleMixin

    class CollisionSolver(CapsuleMixin, ImportSolver):
        pass

    request = read(dest / "native-request.json")
    state = read(dest / "native-state.json")
    state.setdefault("editor_targets", request.get("editor_targets", request["targets"]))
    protocol = {**read(ROOT / "scripts/mano_m01b/protocol.json"), "collision_weight": 8.0}
    solver = CollisionSolver(request["resources"]["mano_models"], protocol)
    solver.initialize_capsules()
    with np.load(dest / "meshes.npz") as data:
        meshes = {k: data[k] for k in data.files}
    for i, hand in enumerate(state["hands"]):
        x0 = np.asarray(hand["x"])
        obs, common = hand["observation"], hand["common"]
        before = np.asarray(hand["scene_points"])
        factor = common["scale_pixels_per_native"] / state["pixel_scale"]
        z = (before[:, 2] - hand["layout_z"]) / factor + solver.j0[0, 2]
        solver.configure_edit(x0, z, factor, np.ones(21, dtype=bool))
        solver.edit_indices = np.arange(45)  # Keep root, scale and placement fixed.
        x, info = solver.edit(x0, obs, common)
        arrays, metrics, vertices, points = scene(solver, x, obs, common, state["pixel_scale"],
                                                 hand["layout_z"], state["scene_origin_xy_m"])
        displacement = np.linalg.norm(points[:, :2] - before[:, :2], axis=1)
        if not np.isfinite(vertices).all() or metrics["bone_length_max_change_native"] > 1e-6:
            raise ValueError("Collision refinement produced invalid geometry")
        hand["collision_refinement"] = {**info, "xy_drift_rms_m": float(np.sqrt(np.mean(displacement**2))),
                                        "xy_drift_max_m": float(displacement.max())}
        hand.update(x=x.tolist(), scene_points=points.tolist(), metrics=metrics,
                    global_orient=arrays["global_orient"].tolist(), hand_pose=arrays["hand_pose"].tolist())
        target = np.asarray(state["editor_targets"][hand["side"]])
        hand["metrics"]["target_max_m"] = float(np.linalg.norm(points - target, axis=1).max())
        meshes[f"vertices_{i}"], meshes[f"points_{i}"] = vertices, points
        meshes[f"raw_vertices_{i}"] = arrays["raw_vertices"]
        np.savez_compressed(dest / (hand["side"] + "-complete.npz"), **arrays)
    state["collision_refinement_protocol"] = {"method": "rest-mesh-calibrated continuous finger capsules",
        "collision_weight": 8.0, "clearance_tolerance_native_m": .0005,
        "capsule_radii_native_m": solver.capsule_radii.tolist(), "root_scale_translation_locked": True}
    write(dest / "native-state.json", state)
    np.savez_compressed(dest / "meshes.npz", **meshes)


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    try:
        if read(dest / "native-request.json").get("refine_collisions"):
            refine_collisions(dest)
        else:
            run(dest)
    except Exception as exc:
        write(dest / "native-failure.json", {"type": type(exc).__name__, "message": str(exc)})
        raise
