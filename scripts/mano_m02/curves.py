"""Error-bounded cubic paths; preserves curves as filled ink, not centreline strokes."""

import warnings

import numpy as np
from fingerspelling_asset_generator.contour_vectorizer import count_path_self_intersections
from scipy.interpolate import splev, splprep
from scipy.spatial import cKDTree


def dense_line(p, step=0.25):
    p = np.asarray(p, float)
    d = np.linalg.norm(np.diff(p, axis=0), axis=1)
    u = np.r_[0, np.cumsum(d)]
    if u[-1] < 1e-8:
        return p
    t = np.linspace(0, u[-1], max(3, int(u[-1] / step) + 1))
    return np.column_stack([np.interp(t, u, p[:, i]) for i in range(2)])


def polycommand(p, closed=True):
    return "M " + " L ".join(f"{a:.5f},{b:.5f}" for a, b in p) + (" Z" if closed else "")


def fit(p, closed=True, error=0.55, sigma=0.32):
    p = np.asarray(p, float)
    p = p[np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-8]]
    if closed and np.linalg.norm(p[0] - p[-1]) > 1e-8:
        p = np.vstack([p, p[0]])
    original = dense_line(p, 0.2)
    if len(p) < 5:
        return (
            polycommand(p, closed),
            {
                "fallback": True,
                "reason": "tiny contour",
                "max_sampled_error": 0.0,
                "segments": len(p),
            },
            original,
        )
    # Bound both source-to-curve and curve-to-source error; periodic knots preserve closure.
    arc = dense_line(p, 0.65)
    for factor in [1, 0.5, 0.2, 0]:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                tck, u = splprep(arc.T, s=len(arc) * (sigma * factor) ** 2, per=closed, k=3)
            knots = np.unique(np.clip(tck[0], 0, 1))
            knots = knots[(knots >= 0) & (knots <= 1)]
            samples = np.array(
                splev(
                    np.linspace(
                        0, 1, max(50, int(np.linalg.norm(np.diff(p, axis=0), axis=1).sum() * 6))
                    ),
                    tck,
                )
            ).T
            err = max(
                cKDTree(samples).query(original)[0].max(), cKDTree(original).query(samples)[0].max()
            )
            if err > error or count_path_self_intersections(tuple(map(tuple, samples))):
                continue
            cmds = []
            for a, b in zip(knots[:-1], knots[1:], strict=True):
                if b - a < 1e-12:
                    continue
                q0 = np.array(splev(a, tck))
                q3 = np.array(splev(b, tck))
                q1 = q0 + (b - a) / 3 * np.array(splev(a, tck, der=1))
                q2 = q3 - (b - a) / 3 * np.array(splev(b, tck, der=1))
                if not cmds:
                    cmds.append(f"M {q0[0]:.5f},{q0[1]:.5f}")
                cmds.append("C " + " ".join(f"{v[0]:.5f},{v[1]:.5f}" for v in [q1, q2, q3]))
            return (
                " ".join(cmds) + (" Z" if closed else ""),
                {
                    "fallback": False,
                    "smoothing_factor": factor,
                    "max_sampled_error": float(err),
                    "segments": len(knots) - 1,
                },
                samples,
            )
        except (ValueError, RuntimeWarning):
            continue
    return (
        polycommand(p, closed),
        {
            "fallback": True,
            "reason": "bounded fit/self-intersection gate",
            "max_sampled_error": 0.0,
            "segments": len(p),
        },
        original,
    )
