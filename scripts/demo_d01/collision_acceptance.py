"""Mesh-verified selection of bounded per-hand collision repairs."""

import numpy as np


def contact_layout_preserved(before, after):
    targets = before.get("editor_targets", {})
    old = {h["side"]: np.asarray(h["scene_points"]) for h in before["hands"]}
    new = {h["side"]: np.asarray(h["scene_points"]) for h in after["hands"]}
    if not all(side in targets and side in old and side in new for side in ("left", "right")):
        return True
    tips = np.array([4, 8, 12, 16, 20])
    a, b = np.asarray(targets["left"]), np.asarray(targets["right"])
    close = np.linalg.norm(a[tips, None] - b[None, tips], axis=2) <= .006
    old_gap = np.linalg.norm(old["left"][tips, None] - old["right"][None, tips], axis=2)
    new_gap = np.linalg.norm(new["left"][tips, None] - new["right"][None, tips], axis=2)
    return bool(np.all(new_gap[close] <= old_gap[close] + .003))


def repair_is_better(old_hand, new_hand, old_report, new_report):
    if "scene_points" in old_hand and "scene_points" in new_hand:
        movement = np.linalg.norm(np.asarray(new_hand["scene_points"])
                                  - np.asarray(old_hand["scene_points"]), axis=1)
        if not np.isfinite(movement).all() or movement.max() > .015 or np.sqrt(np.mean(movement**2)) > .006:
            return False
    drift = new_hand.get("collision_refinement", {})
    return (
        new_report["cross_region_count"] <= old_report["cross_region_count"]
        and new_report["strict_count"] <= old_report["strict_count"]
        and (new_report["strict_count"] < old_report["strict_count"]
             or new_report["cross_region_count"] < old_report["cross_region_count"])
        and drift.get("xy_drift_rms_m", float("inf")) <= .006
        and drift.get("xy_drift_max_m", float("inf")) <= .015
        and new_hand["metrics"]["rom_max_violation_degrees"]
        <= max(3., old_hand["metrics"]["rom_max_violation_degrees"] + .5)
    )


def select_repairs(state, data, collision, candidate, candidate_data, candidate_collision):
    accepted = []
    for i, (old, new) in enumerate(zip(state["hands"], candidate["hands"], strict=True)):
        if old["side"] != new["side"]:
            raise ValueError("Collision repair changed hand identity")
        if repair_is_better(old, new, collision["hands"][str(i)], candidate_collision["hands"][str(i)]):
            if not all(np.isfinite(candidate_data[f"{key}_{i}"]).all() for key in ("vertices", "points")):
                continue
            state["hands"][i] = new
            for key in ("vertices", "points", "raw_vertices"):
                data[f"{key}_{i}"] = candidate_data[f"{key}_{i}"]
            accepted.append(i)
    return accepted
