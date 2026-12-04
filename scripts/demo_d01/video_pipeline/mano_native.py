"""CPU full-rotation MANO replay in the separately configured native runtime."""

import sys
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from scripts.demo_d01.common import read, sha, write
from scripts.demo_d01.video_pipeline.config import frame_times, local_file
from scripts.demo_d01.video_pipeline.motion import validate_state


def rotation_at(times, matrices, time_s):
    if len(times) == 1:
        return matrices[0]
    time_s = float(np.clip(time_s, times[0], times[-1]))
    return np.stack(
        [
            Slerp(times, Rotation.from_matrix(matrices[:, j]))([time_s]).as_matrix()[0]
            for j in range(16)
        ]
    )


def bake(output):
    # Install legacy-pickle compatibility before importing/constructing MANO.
    import smplx
    import torch

    from scripts.mano_m01a import native as _compat  # noqa: F401

    output = Path(output)
    request = read(output / "bake-request.json")
    root = Path(request["session"])
    session = read(root / "session.json")
    keys = session["keys"]
    calibration_time = request.get("calibration_source_time_s", keys[0]["time_s"])
    calibration = next((i for i, k in enumerate(keys) if k["time_s"] == calibration_time), None)
    if calibration is None:
        raise ValueError("The frozen MANO scale anchor must remain a saved key")
    states = [read(local_file(root, k["directory"] + "/native-state.json")) for k in keys]
    sides = validate_state(states[0])
    model_hash = sha(Path(request["mano_models"]) / "MANO_RIGHT.pkl")
    if any(validate_state(s) != sides or s["asset_sha256"] != model_hash for s in states):
        raise ValueError("Saved MANO keys reference another model or hand identity")
    torch.set_num_threads(1)
    layer = (
        smplx.MANOLayer(
            request["mano_models"], is_rhand=True, use_pca=False, flat_hand_mean=True, num_betas=10
        )
        .double()
        .eval()
    )
    key_times = np.array([k["time_s"] - keys[0]["time_s"] for k in keys])
    times = [0.0] if session["mode"] == "static" else frame_times(
        key_times[-1], request["fps"], key_times
    )
    frame_keys = [times.index(round(float(t), 12)) for t in key_times]
    if len(set(frame_keys)) != len(keys):
        raise ValueError("Keys fall in the same output frame; increase fps or separate them")
    calibrations, rotations, placements = [], [], []
    for side in sides:
        source_indices = [
            next(i for i, h in enumerate(s["hands"]) if h["side"] == side) for s in states
        ]
        hands = [s["hands"][i] for s, i in zip(states, source_indices, strict=True)]
        matrices = np.stack([np.concatenate([h["global_orient"], h["hand_pose"]]) for h in hands])
        with np.load(
            local_file(root, keys[calibration]["directory"] + "/meshes.npz"), allow_pickle=False
        ) as mesh:
            anchor_index = source_indices[calibration]
            raw, world = mesh[f"raw_vertices_{anchor_index}"], mesh[f"vertices_{anchor_index}"]
        transform = np.linalg.lstsq(np.c_[raw, np.ones(len(raw))], world, rcond=None)[0]
        linear = transform[:3]
        scale = float(np.linalg.norm(linear, axis=0).mean())
        if (
            not np.isfinite(scale)
            or scale <= 0
            or not np.allclose(linear.T @ linear, np.eye(3) * scale**2, atol=1e-7)
            or not np.allclose(np.c_[raw, np.ones(len(raw))] @ transform, world, atol=2e-6)
        ):
            raise ValueError("MANO key is not a rigid uniformly scaled scene placement")
        # Replay every saved full pose, rejecting model/pose drift before interpolation.
        for k, key in enumerate(keys):
            with torch.no_grad():
                replay = layer(
                    betas=torch.zeros((1, 10), dtype=torch.float64),
                    global_orient=torch.tensor(matrices[k, :1][None], dtype=torch.float64),
                    hand_pose=torch.tensor(matrices[k, 1:][None], dtype=torch.float64),
                )
            with np.load(
                local_file(root, key["directory"] + "/meshes.npz"), allow_pickle=False
            ) as mesh:
                if not np.allclose(
                    replay.vertices[0].numpy(),
                    mesh[f"raw_vertices_{source_indices[k]}"],
                    atol=2e-6,
                    rtol=0,
                ):
                    raise ValueError("Full MANO pose replay differs from saved geometry")
        calibrations.append(linear)
        rotations.append(matrices)
        placements.append(np.array([h["scene_points"][0] for h in hands]))
    (output / "geometry").mkdir()
    records = []
    for index, time_s in enumerate(times):
        arrays = {}
        for i, side in enumerate(sides):
            pose = rotation_at(key_times, rotations[i], time_s)
            with torch.no_grad():
                value = layer(
                    betas=torch.zeros((1, 10), dtype=torch.float64),
                    global_orient=torch.tensor(pose[:1][None], dtype=torch.float64),
                    hand_pose=torch.tensor(pose[1:][None], dtype=torch.float64),
                )
            raw, wrist = value.vertices[0].numpy(), value.joints[0, 0].numpy()
            target = np.array(
                [np.interp(time_s, key_times, placements[i][:, axis]) for axis in range(3)]
            )
            vertices = (raw - wrist) @ calibrations[i] + target
            arrays.update(
                {
                    f"vertices_{i}": vertices,
                    f"raw_vertices_{i}": raw,
                    f"faces_{i}": layer.faces[:, [0, 2, 1]] if side == "left" else layer.faces,
                    f"weights_{i}": layer.lbs_weights.numpy(),
                }
            )
        path = output / "geometry" / f"frame-{index:06d}.npz"
        np.savez_compressed(path, **arrays)
        records.append(
            {"time_s": time_s, "file": str(path.relative_to(output)), "sha256": sha(path)}
        )
    motion = {
        "schema": "mano-mesh-motion/1",
        "sides": sides,
        "frames": records,
        "key_frames": frame_keys,
        "model_sha256": model_hash,
        "mode": session["mode"],
        "interpolation": (
            "local/global rotation Slerp; linear scene-wrist placement; frozen-key scale"
        ),
        "calibration_source_time_s": calibration_time,
        "source_video_sha256": session["video"]["sha256"],
        "source_times_s": [k["time_s"] for k in keys],
        "publication_ready": False,
    }
    write(output / "motion.json", motion)


if __name__ == "__main__":
    bake(Path(sys.argv[1]))
