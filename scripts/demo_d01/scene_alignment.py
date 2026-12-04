"""Explicit photo-centered to editor-world placement; no joint/shape fitting."""

import numpy as np


def align_import(hands, meshes, targets, pixel_scale):
    """One positive uniform scale and XY translation shared by all detected hands.

    Wrist separation anchors a two-hand layout. A single/near-overlapping hand
    uses median wrist-to-MCP projected length instead. Z preserves each supplied
    editor wrist depth as a layout convention, not a measured interhand depth.
    Raw MANO arrays, rotations, betas and photo projection remain untouched.
    """
    source = np.array([h["scene_points"][0] for h in hands], dtype=float)
    target = np.array([targets[h["side"]][0] for h in hands], dtype=float)
    if not len(source) or not np.isfinite(source).all() or not np.isfinite(target).all():
        raise ValueError("Cannot align missing or invalid editor wrist anchors")
    palm_ratios = []
    source_palms = []
    for h in hands:
        p = np.asarray(h["scene_points"])
        q = np.asarray(targets[h["side"]])
        for j in (5, 9, 13, 17):
            a = np.linalg.norm(p[j, :2] - p[0, :2])
            b = np.linalg.norm(q[j, :2] - q[0, :2])
            if a > 1e-6 and b > 1e-6:
                palm_ratios.append(b / a)
                source_palms.append(a)
    centered = source[:, :2] - source[:, :2].mean(0)
    target_centered = target[:, :2] - target[:, :2].mean(0)
    denom = np.sum(centered**2)
    # Avoid estimating global scale from nearly coincident wrists.
    usable_span = len(hands) > 1 and np.sqrt(denom) > max(
        1e-5, 0.25 * float(np.median(source_palms)) if source_palms else 1e-5
    )
    if usable_span:
        scale = float(np.sum(centered * target_centered) / denom)
        method = "shared XY wrist-span least-squares scale"
    elif palm_ratios:
        scale = float(np.median(palm_ratios))
        method = "shared median wrist-to-MCP projected scale"
    else:
        raise ValueError("Insufficient geometry for editor scene scale")
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("Incompatible photo and editor hand layout")
    origin = target[:, :2].mean(0) - source[:, :2].mean(0) * scale
    residuals = {}
    for i, h in enumerate(hands):
        z_shift = float(target[i, 2] - source[i, 2] * scale)
        for key in (f"vertices_{i}", f"points_{i}"):
            v = np.array(meshes[key], dtype=float) * scale
            v[:, :2] += origin
            v[:, 2] += z_shift
            meshes[key] = v
        h["scene_points"] = meshes[f"points_{i}"].tolist()
        h["layout_z"] = h["layout_z"] * scale + z_shift
        residuals[h["side"]] = (meshes[f"points_{i}"][0] - target[i]).tolist()
    return {
        "pixel_scale": pixel_scale / scale,
        "scene_origin_xy_m": origin.tolist(),
        "scene_alignment": {
            "version": "editor-world-placement-v1",
            "method": method,
            "uniform_scale": scale,
            "origin_xy_m": origin.tolist(),
            "wrist_residuals_m": residuals,
            "depth": "preserved editor wrist layout, not measured interhand depth",
        },
    }
