"""Keep explicit pre-import edits separate from the private HaMeR seed."""

import numpy as np


def edited_import_targets(original, current, state):
    targets = {side: np.array(points, dtype=float) for side, points in current.items()}
    available = {h["side"] for h in state["hands"]}
    intent = {"source": "confirmed skeleton versus original detector snapshot", "hands": {}}
    for side, points in targets.items():
        delta = points - np.array(original[side])
        changed = np.linalg.norm(delta, axis=1) > 1e-7
        if changed.any() and side not in available:
            raise ValueError("Edited hand is missing from the full-pose prediction")
    for h in state["hands"]:
        side = h["side"]
        seed = np.array(h["scene_points"])
        delta = targets[side] - np.array(original[side])
        changed = np.linalg.norm(delta, axis=1) > 1e-7
        if np.max(np.abs(delta - delta[0])) < 1e-7:
            # A whole-hand layout edit must not change the initialized local hand pose.
            fitted_targets = seed + delta[0]
            mode = "rigid hand displacement"
        else:
            fitted_targets = seed.copy()
            fitted_targets[changed] = targets[side][changed]
            mode = "explicit changed points; unedited points retain seed continuity"
        intent["hands"][side] = {
            "mode": mode,
            "changed_point_ids": np.flatnonzero(changed).tolist(),
            "original_observations": original[side],
            "confirmed_user_targets": targets[side].tolist(),
        }
        targets[side] = fitted_targets
    return {s: p.tolist() for s, p in targets.items()}, intent
