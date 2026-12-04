"""M02 bounded periodic fit with native-coordinate scale exposed, not new fitting math."""

import warnings

import numpy as np
from curves import dense_line, polycommand
from fingerspelling_asset_generator.contour_vectorizer import count_path_self_intersections
from scipy.interpolate import splev, splprep
from scipy.spatial import cKDTree


def fit_native(p, scale, error, sigma):
    p = np.asarray(p, float)
    p = p[np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-8 * scale]]
    if np.linalg.norm(p[0] - p[-1]) > 1e-8 * scale:
        p = np.vstack([p, p[0]])
    original = dense_line(p, 0.2 * scale)
    if len(p) < 5:
        return (
            polycommand(p, True),
            {"fallback": True, "reason": "tiny contour", "segments": len(p), "error_native_px": 0},
            original,
        )
    arc = dense_line(p, 0.65 * scale)
    for factor in [1, 0.5, 0.2, 0]:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                tck, _ = splprep(arc.T, s=len(arc) * (sigma * factor) ** 2, per=True, k=3)
            knots = np.unique(np.clip(tck[0], 0, 1))
            samples = np.array(
                splev(
                    np.linspace(
                        0,
                        1,
                        max(50, int(np.linalg.norm(np.diff(p, axis=0), axis=1).sum() * 6 / scale)),
                    ),
                    tck,
                )
            ).T
            err = max(
                cKDTree(samples).query(original)[0].max(), cKDTree(original).query(samples)[0].max()
            )
            # Existing crossing routine numerical tolerances are in canonical coordinates.
            if err > error or count_path_self_intersections(tuple(map(tuple, samples / scale))):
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
                " ".join(cmds) + " Z",
                {
                    "fallback": False,
                    "factor": factor,
                    "segments": len(knots) - 1,
                    "error_native_px": float(err),
                },
                samples,
            )
        except (ValueError, RuntimeWarning):
            continue
    return (
        polycommand(p, True),
        {
            "fallback": True,
            "reason": "bounded fit/self-crossing gate",
            "segments": len(p),
            "error_native_px": 0,
        },
        original,
    )
