"""Single-hand bounded IK over immutable shape; observations are never final bones.

No image labels, ground-truth transforms, mesh vertices, or A/B results are solver
inputs. Bounds are conservative engineering guardrails, not a clinical ROM model.
"""

from __future__ import annotations

import time
import warnings
from dataclasses import asdict, dataclass

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from threadpoolctl import threadpool_limits

from .rig import CompletePose, transform


@dataclass(frozen=True)
class SolverConfig:
    version: str = "single-hand-fk-soft-observations-v1.1"
    observation_sigma_mm: float = 2.0
    robust_scale: float = 1.0
    max_nfev: int = 180
    acceptable_rms_mm: float = 5.0
    acceptable_max_mm: float = 15.0
    palm_rank_ratio: float = 0.035
    max_coordinate_m: float = 100.0


@dataclass(frozen=True)
class Observations:
    points: np.ndarray
    confidence: np.ndarray | None = None
    provenance: str = "unspecified"

    def validated(self):
        p = np.array(self.points, dtype=float, copy=True)
        w = (
            np.ones((21, 3))
            if self.confidence is None
            else np.array(self.confidence, float, copy=True)
        )
        if w.shape == (21,):
            w = np.repeat(w[:, None], 3, axis=1)
        if p.shape != (21, 3) or w.shape != (21, 3):
            raise ValueError("Expected 21x3 points and 21 or 21x3 confidence")
        if not np.isfinite(p).all() or not np.isfinite(w).all() or (w < 0).any() or (w > 1).any():
            raise ValueError("Points/confidence must be finite; confidence in [0,1]")
        return p, w


@dataclass(frozen=True)
class UserTarget:
    index: int
    position: tuple[float, float, float]
    weight: float = 1.0


@dataclass
class SolveResult:
    pose: CompletePose | None
    status: str
    diagnostics: dict
    original_observations: dict
    user_targets: list[dict]

    def to_dict(self, rig):
        return {
            "schema": "single-hand-solve-result/1.0",
            "status": self.status,
            "pose": None if self.pose is None else self.pose.to_dict(rig),
            "original_observations": self.original_observations,
            "user_targets": self.user_targets,
            "diagnostics": self.diagnostics,
            "publication_ready": False,
        }


def joint_spec(rig):
    """Intrinsic XYZ deltas in stored rest axes. +X = native flex control.

    Symmetric broad thumb limits deliberately avoid claiming a universal saddle
    joint axis model. Distal roll is regularised, not claimed observable.
    """
    specs = []
    for i, n in enumerate(rig.names):
        if n.startswith(("hand.", "forearm.")):
            continue
        if n.startswith("palm_thumb"):
            bounds = ((-85, 100), (-70, 70), (-75, 75))
            prior = (1e6, 1e6, 1e6)
        elif n.startswith("palm_"):
            bounds = ((-15, 15), (-10, 10), (-12, 12))
            prior = (80, 30, 30)
        elif n.startswith("thumb."):
            bounds = ((-75, 105), (-60, 60), (-55, 55))
            prior = (1e6, 1e6, 1e6)
        elif ".01." in n:
            bounds = ((-20, 105), (-12, 12), (-30, 30))
            prior = (1500, 30, 180)
        elif ".02." in n:
            bounds = ((-10, 120), (-6, 6), (-6, 6))
            prior = (1500, 15, 20)
        else:
            bounds = ((-15, 95), (-6, 6), (-6, 6))
            prior = (1500, 15, 20)
        specs.append((i, np.radians(bounds), np.radians(prior)))
    return specs


def euler_axes(angles):
    """Columns: instantaneous XYZ intrinsic rotation axes, before parent rotation."""
    x, y, _ = angles
    cx, sx, cy, sy = np.cos(x), np.sin(x), np.cos(y), np.sin(y)
    return np.array([[1, 0, sy], [0, cx, -sx * cy], [0, sx, cx * cy]])


def align_direction(a, b):
    a = a / max(np.linalg.norm(a), 1e-12)
    b = b / max(np.linalg.norm(b), 1e-12)
    cross = np.cross(a, b)
    sn = np.linalg.norm(cross)
    co = np.clip(a @ b, -1, 1)
    if sn < 1e-10:
        if co > 0:
            return np.eye(3)
        h = np.eye(3)[np.argmin(abs(a))]
        axis = np.cross(a, h)
        axis /= np.linalg.norm(axis)
        return Rotation.from_rotvec(axis * np.pi).as_matrix()
    return Rotation.from_rotvec(cross / sn * np.arctan2(sn, co)).as_matrix()


def palm_initial(rig, points, confidence):
    ids = np.array([0, 5, 9, 13, 17])
    rest = rig.points(rig.bind_world)[ids]
    target = points[ids]
    weights = np.mean(confidence[ids], axis=1)
    # Registration has no scale parameter. The optimizer can reject inconsistent
    # observations but cannot stretch this shape to make them reachable.
    if weights.sum() < 1e-8:
        weights = np.ones(5)
    weights = weights / weights.sum()
    a = np.sum(rest * weights[:, None], axis=0)
    b = np.sum(target * weights[:, None], axis=0)
    u, _, vt = np.linalg.svd((rest - a).T @ ((target - b) * weights[:, None]))
    correction = np.eye(3)
    correction[2, 2] = np.linalg.det(vt.T @ u.T)
    r = vt.T @ correction @ u.T
    return transform(
        r @ rig.bind_world[rig.palm, :3, :3], r @ rig.bind_world[rig.palm, :3, 3] + b - r @ a
    )


class HandProblem:
    def __init__(self, rig, points, confidence, targets, config):
        self.rig, self.points, self.config = rig, points, config
        self.specs = joint_spec(rig)
        self.initial = palm_initial(rig, points, confidence)
        self.ids = list(range(21))
        self.values = list(points)
        self.weights = list(np.sqrt(confidence) / config.observation_sigma_mm)
        for target in targets:
            self.ids.append(target.index)
            self.values.append(target.position)
            self.weights.append(np.full(3, np.sqrt(target.weight) / config.observation_sigma_mm))
        self.ids = np.array(self.ids)
        self.values = np.array(self.values)
        self.weights = np.array(self.weights)
        self.n = 6 + 3 * len(self.specs)
        self.lower = np.r_[
            [-500] * 3, [-np.pi] * 3, np.concatenate([s[1][:, 0] for s in self.specs])
        ]
        self.upper = np.r_[[500] * 3, [np.pi] * 3, np.concatenate([s[1][:, 1] for s in self.specs])]
        self.prior = np.r_[np.zeros(6), np.concatenate([1 / s[2] for s in self.specs])]
        self._x = None
        self._cache = None
        # Reuse the existing structure-first shortest-swing thumb gauge. Thumb
        # saddle motion is not modelled as the four fingers' local flex hinge.
        # This is a weak observation-derived ambiguity prior, NOT measured roll.
        from fingerspelling_asset_generator.pose_retarget import _direction_rotation

        palm_map = self.initial[:3, :3] @ rig.bind_world[rig.palm, :3, :3].T
        palm_translation = self.initial[:3, 3] - palm_map @ rig.bind_world[rig.palm, :3, 3]
        self.normal_bones = []
        self.normal_reference = []
        self.normal_ancestry = []
        for i, n in enumerate(rig.names):
            if not n.startswith(("palm_thumb", "thumb.")):
                continue
            if n.startswith("palm_thumb"):
                head = palm_map @ rig.bind_world[i, :3, 3] + palm_translation
                tail = points[1]
            else:
                k = int(n.split(".")[1])
                head = points[k]
                tail = points[k + 1]
            source = rig.bind_world[i, :3, :3] @ rig.tails_local[i]
            desired = tail - head
            if np.linalg.norm(desired) < 1e-9:
                desired = palm_map @ source
            gauge = _direction_rotation(source, desired, palm_map)
            self.normal_bones.append(i)
            self.normal_reference.append(gauge @ rig.bind_world[i, :3, 0])
            ancestry = np.zeros(len(rig.names), bool)
            j = i
            while j >= 0:
                ancestry[j] = True
                j = rig.parents[j]
            self.normal_ancestry.append(ancestry)
        self.normal_bones = np.array(self.normal_bones)
        self.normal_reference = np.array(self.normal_reference)
        self.normal_ancestry = np.array(self.normal_ancestry)
        self.normal_weight = 0.3

    def initial_parameters(self):
        x = np.zeros(self.n)
        # Sequential swing alignment is only a numerical starting point. Parent
        # offsets and all lengths stay in the same FK model throughout fitting.
        for k, (i, _, _) in enumerate(self.specs):
            name = self.rig.names[i]
            if name.startswith("palm_") and not name.startswith("palm_thumb"):
                continue
            pose, world, _ = self.evaluate(x, False)
            if name.startswith("palm_thumb"):
                target = self.points[1] - world[i, :3, 3]
            else:
                point_id = int(np.flatnonzero(self.rig.point_bones == i)[-1])
                target = self.points[point_id] - world[i, :3, 3]
            current = world[i, :3, :3] @ self.rig.tails_local[i]
            if np.linalg.norm(target) < 1e-9:
                continue
            before = world[self.rig.parents[i], :3, :3] @ self.rig.bind_local[i, :3, :3]
            desired = before.T @ align_direction(current, target) @ world[i, :3, :3]
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                angles = Rotation.from_matrix(desired).as_euler("XYZ")
            idx = slice(6 + 3 * k, 9 + 3 * k)
            x[idx] = np.clip(angles, self.lower[idx] + 1e-9, self.upper[idx] - 1e-9)
        return x

    def evaluate(self, x, with_jac=True):
        rig = self.rig
        rotations = np.tile(np.eye(3), (len(rig.names), 1, 1))
        all_r = Rotation.from_euler("XYZ", np.reshape(x[6:], (-1, 3))).as_matrix()
        for (i, _, _), r in zip(self.specs, all_r, strict=True):
            rotations[i] = r
        palm = transform(
            self.initial[:3, :3] @ Rotation.from_euler("XYZ", x[3:6]).as_matrix(),
            self.initial[:3, 3] + x[:3] * 0.001,
        )
        pose = CompletePose(palm, rotations)
        world = rig.fk(pose, validate=False)
        points = rig.points(world)
        if not with_jac:
            return pose, world, points
        normals = world[self.normal_bones, :3, 0]
        normal_jac = np.zeros((len(normals), 3, self.n))
        jac = np.zeros((21, 3, self.n))
        jac[:, :, :3] = np.eye(3) * 0.001
        root_axes = self.initial[:3, :3] @ euler_axes(x[3:6])
        jac[:, :, 3:6] = np.cross(
            root_axes.T[None, :, :], (points - palm[:3, 3])[:, None, :]
        ).transpose(0, 2, 1)
        normal_jac[:, :, 3:6] = np.cross(root_axes.T[None, :, :], normals[:, None, :]).transpose(
            0, 2, 1
        )
        for k, (i, _, _) in enumerate(self.specs):
            pre = world[rig.parents[i], :3, :3] @ rig.bind_local[i, :3, :3]
            axes = pre @ euler_axes(x[6 + 3 * k : 9 + 3 * k])
            delta = np.cross(axes.T[None, :, :], (points - world[i, :3, 3])[:, None, :]).transpose(
                0, 2, 1
            )
            jac[:, :, 6 + 3 * k : 9 + 3 * k] = delta * rig.ancestry[:, i, None, None]
            normal_jac[:, :, 6 + 3 * k : 9 + 3 * k] = (
                np.cross(axes.T[None, :, :], normals[:, None, :]).transpose(0, 2, 1)
                * self.normal_ancestry[:, i, None, None]
            )
        return (
            pose,
            world,
            points,
            jac,
            (normals - self.normal_reference) * self.normal_weight,
            normal_jac * self.normal_weight,
        )

    def cached(self, x):
        if self._x is None or not np.array_equal(x, self._x):
            self._x = x.copy()
            self._cache = self.evaluate(x)
        return self._cache

    def residual(self, x):
        points = self.cached(x)[2]
        data = (points[self.ids] - self.values) * 1000 * self.weights
        return np.r_[data.ravel(), x * self.prior, self.cached(x)[4].ravel()]

    def jacobian(self, x):
        jac = self.cached(x)[3][self.ids] * 1000 * self.weights[:, :, None]
        return np.vstack(
            (jac.reshape(-1, self.n), np.diag(self.prior), self.cached(x)[5].reshape(-1, self.n))
        )


def solve_hand(rig, observations, user_targets=(), config=None):
    config = config or SolverConfig()
    start = time.perf_counter()
    raw_record = {"provenance": observations.provenance}
    target_record = []
    try:
        points, confidence = observations.validated()
        if abs(points).max() > config.max_coordinate_m:
            raise ValueError("Coordinates exceed supported metre range")
        for t in user_targets:
            if not isinstance(t.index, int) or not 0 <= t.index < 21:
                raise ValueError("Invalid target index")
            if (
                len(t.position) != 3
                or not np.isfinite(t.position).all()
                or not np.isfinite(t.weight)
                or t.weight <= 0
            ):
                raise ValueError("Invalid user target")
            if np.max(abs(np.array(t.position))) > config.max_coordinate_m:
                raise ValueError("User target exceeds supported metre range")
            target_record.append(asdict(t))
        raw_record.update(points_m=points.tolist(), confidence=confidence.tolist())
    except (ValueError, TypeError) as error:
        return SolveResult(
            None,
            "invalid_input",
            {"error": str(error), "converged": False, "solve_seconds": time.perf_counter() - start},
            raw_record,
            target_record,
        )
    palm = points[[0, 5, 9, 13, 17]]
    singular = np.linalg.svd(palm - palm.mean(axis=0), compute_uv=False)
    rank_ratio = float(singular[1] / max(singular[0], 1e-12))
    insufficient = (
        rank_ratio < config.palm_rank_ratio
        or np.count_nonzero(np.mean(confidence, axis=1) > 0.05) < 6
    )
    problem = HandProblem(rig, points, confidence, user_targets, config)
    initial = problem.initial_parameters()
    with threadpool_limits(limits=1):
        fit = least_squares(
            problem.residual,
            initial,
            jac=problem.jacobian,
            bounds=(problem.lower, problem.upper),
            loss="soft_l1",
            f_scale=config.robust_scale,
            max_nfev=config.max_nfev,
            ftol=1e-8,
            xtol=1e-8,
            gtol=1e-7,
            x_scale="jac",
        )
    pose, world, projected, jac, *_ = problem.evaluate(fit.x)
    pose.validate(rig)
    distances = np.linalg.norm(projected - points, axis=1) * 1000
    active = np.mean(confidence, axis=1) > 0.05
    rms = float(np.sqrt(np.mean(distances[active] ** 2))) if active.any() else None
    maximum = float(distances[active].max()) if active.any() else None
    user_residual = [
        float(np.linalg.norm(projected[t.index] - t.position) * 1000) for t in user_targets
    ]
    conflict = [
        t.index
        for t in user_targets
        if np.linalg.norm(points[t.index] - t.position) * 1000 > config.acceptable_max_mm
    ]
    status = "accepted_with_ambiguity"
    if not fit.success:
        status = "not_converged"
    elif insufficient:
        status = "insufficient_information"
    elif (
        rms is None
        or rms > config.acceptable_rms_mm
        or maximum > config.acceptable_max_mm
        or max(user_residual, default=0) > config.acceptable_max_mm
    ):
        status = "inconsistent_or_unreachable"
    with threadpool_limits(limits=1):
        singular_j = np.linalg.svd(
            (jac * np.sqrt(confidence)[:, :, None]).reshape(-1, problem.n)[:, 3:] * 1000,
            compute_uv=False,
        )
    n_unknown = problem.n - 3
    rank = int(np.count_nonzero(singular_j > max(singular_j[0], 1) * 1e-5))
    skin = rig.skinning(pose)
    predicted_lengths = np.linalg.norm(
        np.einsum("nij,nj->ni", world[:, :3, :3], rig.tails_local), axis=1
    )
    bound_active = []
    for k, (i, _, _) in enumerate(problem.specs):
        for axis in range(3):
            j = 6 + 3 * k + axis
            if min(abs(fit.x[j] - problem.lower[j]), abs(fit.x[j] - problem.upper[j])) < 1e-4:
                bound_active.append(rig.names[i] + ":" + "XYZ"[axis])
    diagnostics = {
        "config": asdict(config),
        "converged": bool(fit.success),
        "optimizer_message": str(fit.message),
        "nfev": int(fit.nfev),
        "njev": int(fit.njev),
        "cost": float(fit.cost),
        "pose_fit_accepted": status == "accepted_with_ambiguity",
        "raw_observation_rms_mm": rms,
        "raw_observation_max_mm": maximum,
        "per_point_residual_mm": distances.tolist(),
        "predicted_points_m": projected.tolist(),
        "user_target_residual_mm": user_residual,
        "conflicting_target_indices": conflict,
        "palm_second_to_first_singular_ratio": rank_ratio,
        "max_bone_length_change_mm": float(abs(predicted_lengths - rig.lengths).max() * 1000),
        "max_skinning_scale_deviation": float(
            abs(np.linalg.svd(skin[:, :3, :3], compute_uv=False) - 1).max()
        ),
        "active_bounds": bound_active,
        "ambiguity": {
            "unique_pose_claimed": False,
            "data_jacobian_rank_without_translation": rank,
            "rotation_unknowns": n_unknown,
            "rank_threshold_relative": 1e-5,
            "distal_roll_observed": False,
            "policy": (
                "finger local-axis priors plus existing shortest-swing thumb gauge; "
                "not true roll recovery"
            ),
            "palm_degenerate": insufficient,
            "thumb": (
                "saddle/roll coupling remains ambiguous; weak observed-direction palm "
                "gauge reused from structure-first"
            ),
        },
        "joint_profile": {
            "axes_source": rig.axes_source,
            "limits": "engineering guardrails; not clinically certified",
            "intrinsic_order": "XYZ",
            "bone_parameters": [
                {
                    "bone": rig.names[i],
                    "bounds_deg": np.degrees(bounds).tolist(),
                    "prior_sigma_deg": np.degrees(prior).tolist(),
                    "fitted_angles_deg": np.degrees(fit.x[6 + 3 * k : 9 + 3 * k]).tolist(),
                }
                for k, (i, bounds, prior) in enumerate(problem.specs)
            ],
        },
        "contact": {"status": "interface-only-not-enforced", "other_hand_used": False},
        "input_contract": (
            "rig + observations + optional user targets only; no case label or A transforms"
        ),
        "solve_seconds": time.perf_counter() - start,
    }
    return SolveResult(pose, status, diagnostics, raw_record, target_record)
