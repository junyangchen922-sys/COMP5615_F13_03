"""Retain a close editor fingertip pair during the first full-pose import.

This is an editor layout constraint, not contact inferred from a photograph.
Only rigid placement changes: MANO rotations, shape and bone lengths are retained.
"""

import numpy as np


def preserve_contact(hands, meshes, targets, pixel_scale):
    by_side = {h["side"]: (i, h) for i, h in enumerate(hands)}
    report = {"status": "no confident editor contact", "surface_contact_validated": False}
    if set(by_side) != {"left", "right"}:
        return report
    tips = np.array([4, 8, 12, 16, 20])
    left, right = (np.asarray(targets[s], dtype=float) for s in ("left", "right"))
    palm = min(
        float(np.median(np.linalg.norm(p[[5, 9, 13, 17]] - p[0], axis=1)))
        for p in (left, right)
    )
    distances = np.linalg.norm(left[tips, None] - right[None, tips], axis=2)
    a, b = np.unravel_index(distances.argmin(), distances.shape)
    a, b = int(tips[a]), int(tips[b])
    # An overlap in XY alone is insufficient: separated-depth hands stay separate.
    threshold = min(0.006, 0.1 * palm)
    if not np.isfinite(distances).all() or distances.min() > threshold or palm <= 0:
        return report
    li, lh = by_side["left"]
    ri, rh = by_side["right"]
    old_delta = meshes[f"points_{li}"][a] - meshes[f"points_{ri}"][b]
    target_delta = left[a] - right[b]
    shift = (target_delta - old_delta) / 2
    report.update(
        pair=[a, b], target_distance_m=float(np.linalg.norm(target_delta)),
        before_distance_m=float(np.linalg.norm(old_delta)),
        max_translation_m=float(np.linalg.norm(shift)),
    )
    # A large change cannot be explained as a small import placement correction.
    if np.linalg.norm(shift) > 0.5 * palm:
        report["status"] = "rejected excessive contact correction"
        return report
    for i, h, delta in ((li, lh, shift), (ri, rh, -shift)):
        for key in (f"vertices_{i}", f"points_{i}"):
            meshes[key] = meshes[key] + delta
        h["scene_points"] = meshes[f"points_{i}"].tolist()
        h["layout_z"] += float(delta[2])
        mirror = -1 if h["side"] == "left" else 1
        # Persist the same transform in photo projection for no-op replay/edits.
        common = h["common"]
        common["translation_pixels"] = (
            np.asarray(common["translation_pixels"])
            + pixel_scale * np.array([-mirror * delta[0], -delta[1]])
        ).tolist()
    report.update(
        status="preserved editor fingertip separation by rigid placement",
        after_distance_m=float(np.linalg.norm(
            meshes[f"points_{li}"][a] - meshes[f"points_{ri}"][b]
        )),
    )
    return report
