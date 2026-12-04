"""Shared contract for fitting a preview to an authoritative editor skeleton."""

import numpy as np

FIT_CONTRACT = "frozen-editor-xyz-v2"


def palm_scale_ratio(source, target):
    """Uniform metric palm scale, independent of camera and inter-hand spacing."""
    source, target = np.asarray(source), np.asarray(target)
    if source.shape != (21, 3) or target.shape != (21, 3):
        raise ValueError("Expected 21 source and target joints")
    if not np.isfinite(source).all() or not np.isfinite(target).all():
        raise ValueError("Nonfinite palm geometry")
    ids = np.array([5, 9, 13, 17])
    a = np.linalg.norm(source[ids] - source[0], axis=1)
    b = np.linalg.norm(target[ids] - target[0], axis=1)
    if min(a.min(), b.min()) <= 1e-9:
        raise ValueError("Degenerate palm geometry")
    ratio = float(np.median(b / a))
    if not 0.25 <= ratio <= 4:
        raise ValueError("Editor palm scale is incompatible with MANO")
    return ratio
