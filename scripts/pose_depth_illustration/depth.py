"""Independent depth gauge experiment; frozen solvers and production untouched."""

import sys, json, time, hashlib, os
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = Path(
    os.environ.get("POSE_DEPTH_OUTPUT", str(ROOT / "output/pose-depth-illustration"))
).resolve()
sys.path[:0] = [
    str(ROOT / "scripts"),
    str(ROOT / "src"),
    str(ROOT / "fingerspelling-asset-generator/src"),
]
from pose_phase2a.inputs import read, sha, load_case, to_pixels, SIDES, PRIMARY
from pose_phase2a.solver import Problem, Experiment
from pose_phase1.rig import load_rig
from scipy.optimize import least_squares
from threadpoolctl import threadpool_limits


class RelativeProblem(Problem):
    """XY measured; Z relative to own wrist only. Common Z is a gauge."""

    def residual(self, x):
        raw = super().residual(x)
        p = self.cached(x)[2]
        raw[:63].reshape(21, 3)[:, 2] = (
            ((p[:, 2] - p[0, 2]) - (self.values[:, 2] - self.values[0, 2]))
            * 1000
            * self.weights[:, 2]
        )
        return raw

    def jacobian(self, x):
        j = super().jacobian(x)
        jp = self.cached(x)[3]
        j[:63].reshape(21, 3, self.n)[:, 2] = (
            (jp[:, 2] - jp[0, 2]) * 1000 * self.weights[:, 2, None]
        )
        return j


def solve(rig, points, scale, branch="observed"):
    # No absolute wrist Z reaches fitting or scene placement. Scene Z=0 is a
    # display gauge, never a measured depth or a claim of cross-hand contact.
    p = np.asarray(points, float)
    origin = np.r_[p[0, :2], 0.0]
    canonical = (p - p[0]) / scale
    exp = Experiment(scale=scale, depth_confidence=0.1)
    pr = RelativeProblem(rig, canonical, np.tile([1, 1, 0.1], (21, 1)), None, exp)
    if branch == "reflected-seed":
        seed = canonical.copy()
        seed[:, 2] *= -1
        other = RelativeProblem(rig, seed, np.tile([1, 1, 0.1], (21, 1)), None, exp)
        # Change initialization only. Data, axes, bounds and thumb reference
        # remain the same; the reflection is NOT a target-depth assertion.
        pr.initial = other.initial.copy()
    x = pr.initial_parameters()
    x[2] = 0
    free = np.delete(np.arange(pr.n), 2)

    def expand(v):
        y = x.copy()
        y[free] = v
        return y

    start = time.perf_counter()
    with threadpool_limits(limits=1):
        fit = least_squares(
            lambda v: pr.residual(expand(v)),
            x[free],
            jac=lambda v: pr.jacobian(expand(v))[:, free],
            bounds=(pr.lower[free], pr.upper[free]),
            loss="soft_l1",
            max_nfev=180,
            ftol=1e-8,
            xtol=1e-8,
            gtol=1e-7,
            x_scale="jac",
        )
    pose, world, pred, *_ = pr.evaluate(expand(fit.x))
    pose.validate(rig)
    # Remove the remaining placement gauge exactly after FK, without changing
    # any relative joint transform or per-bone shape.
    shape = np.eye(4)
    shape[:3, :3] *= scale
    shape[:3, 3] = origin
    shape[2, 3] = -pred[0, 2] * scale
    pred_scene = pred * scale + shape[:3, 3]
    res = pred_scene[:, :2] - p[:, :2]
    return shape @ rig.skinning(pose), {
        "branch": branch,
        "converged": bool(fit.success),
        "nfev": int(fit.nfev),
        "solve_s": time.perf_counter() - start,
        "cost": float(fit.cost),
        "complete_pose": pose.to_dict(rig),
        "shape_to_scene": shape.tolist(),
        "predicted_points_m": pred_scene.tolist(),
        "rms_xy_mm": float(np.sqrt(np.mean(np.sum(res**2, axis=1))) * 1000),
        "relative_z_residual_mm": (
            (pred_scene[:, 2] - pred_scene[0, 2] - (p[:, 2] - p[0, 2])) * 1000
        ).tolist(),
        "cross_hand_depth": "unknown; separate ordinal experiment only",
        "absolute_wrist_z_used": False,
        "publication_ready": False,
        "roll_observed": False,
        "active_bounds": [
            int(i)
            for i in free
            if min(abs(expand(fit.x)[i] - pr.lower[i]), abs(expand(fit.x)[i] - pr.upper[i])) < 1e-4
        ],
    }


def ray(mesh, px, meta):
    xy = to_pixels(mesh.vertices, meta)[mesh.faces]
    a = xy[:, 1] - xy[:, 0]
    b = xy[:, 2] - xy[:, 0]
    v = np.array(px) - xy[:, 0]
    den = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    ok = abs(den) > 1e-10
    u = np.divide(v[:, 0] * b[:, 1] - v[:, 1] * b[:, 0], den, out=np.zeros(len(den)), where=ok)
    w = np.divide(a[:, 0] * v[:, 1] - a[:, 1] * v[:, 0], den, out=np.zeros(len(den)), where=ok)
    ids = np.flatnonzero(ok & (u >= 0) & (w >= 0) & (u + w <= 1))
    if not len(ids):
        return None
    z = np.sum(
        mesh.vertices[mesh.faces[ids], 2] * np.column_stack([1 - u[ids] - w[ids], u[ids], w[ids]]),
        axis=1,
    )
    return [float(z.min()), float(z.max())]
