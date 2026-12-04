"""Fixed-shape MANO with shared anatomical-frame constraints, not 21-point reconstruction."""

import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import smplx
import torch
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(1, str(ROOT / "scripts/mano_m01a"))
from actions import calibrate  # noqa: E402
from native import canonical  # noqa: E402

FINGERS = {
    "thumb": ([13, 14, 15], [1, 2, 3, 4], 744),
    "index": ([1, 2, 3], [5, 6, 7, 8], 320),
    "middle": ([4, 5, 6], [9, 10, 11, 12], 443),
    "ring": ([10, 11, 12], [13, 14, 15, 16], 554),
    "pinky": ([7, 8, 9], [17, 18, 19, 20], 671),
}
PALM_IDS = [0, 5, 9, 13, 17]
DT = torch.float64


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2), encoding="utf-8")


def axis_angle(w):
    x, y, z = w.unbind(-1)
    o = torch.zeros_like(x)
    K = torch.stack([o, -z, y, z, o, -x, -y, x, o], dim=-1).reshape(*w.shape[:-1], 3, 3)
    theta = torch.linalg.vector_norm(w, dim=-1)
    return torch.eye(3, dtype=w.dtype) + (
        torch.sinc(theta / torch.pi)[..., None, None] * K
        + 0.5 * torch.sinc(theta / (2 * torch.pi))[..., None, None] ** 2 * (K @ K)
    )


def euler_xyz(a):
    f, s, r = a.unbind(-1)
    cf, cs, cr = f.cos(), s.cos(), r.cos()
    sf, ss, sr = f.sin(), s.sin(), r.sin()
    return torch.stack(
        [
            cs * cr,
            -cs * sr,
            ss,
            cf * sr + sf * ss * cr,
            cf * cr - sf * ss * sr,
            -sf * cs,
            sf * sr - cf * ss * cr,
            sf * cr + cf * ss * sr,
            cf * cs,
        ],
        -1,
    ).reshape(-1, 3, 3)


def align_vectors(source, target):
    source = source / max(np.linalg.norm(source), 1e-12)
    target = target / max(np.linalg.norm(target), 1e-12)
    c = np.clip(source @ target, -1, 1)
    cross = np.cross(source, target)
    s = np.linalg.norm(cross)
    if s < 1e-9:
        if c > 0:
            return np.eye(3)
        alt = np.eye(3)[np.argmin(abs(source))]
        axis = np.cross(source, alt)
        axis /= np.linalg.norm(axis)
        return Rotation.from_rotvec(np.pi * axis).as_matrix()
    return Rotation.from_rotvec(cross / s * np.arctan2(s, c)).as_matrix()


class Solver:
    def __init__(self, models, protocol):
        torch.set_num_threads(1)
        self.cfg = protocol
        self.layer = (
            smplx.MANOLayer(
                str(models), is_rhand=True, use_pca=False, flat_hand_mean=True, num_betas=10
            )
            .double()
            .eval()
        )
        self.zeros = torch.zeros((1, 10), dtype=DT)
        with torch.no_grad():
            native = self.layer(betas=self.zeros)
        self.v0 = native.vertices[0].numpy()
        self.j0 = native.joints[0].numpy()
        self.basis = canonical(self.j0)
        axes, palm = calibrate(self.v0, self.j0, self.basis, "right")
        frames = []
        lower = []
        upper = []
        axis_records = {}
        for idx in range(1, 16):
            record = axes[str(idx)]
            long = np.array(record["longitudinal_native"])
            flex = np.array(record["flexion_native"])
            spread = np.cross(long, flex)
            frame = np.stack([flex, spread, long], 1)
            frames.append(frame)
            k = record["joint_index"]
            thumb = record["finger"] == "thumb"
            ranges = (
                (
                    [[-35, 65], [-65, 65], [-60, 60]]
                    if k == 0
                    else [[-15, 85], [-20, 20], [-20, 20]]
                    if k == 1
                    else [[-10, 90], [-12, 12], [-20, 20]]
                )
                if thumb
                else (
                    [[-15, 100], [-25, 25], [-20, 20]]
                    if k == 0
                    else [[-5, 110], [-8, 8], [-12, 12]]
                    if k == 1
                    else [[-10, 85], [-8, 8], [-15, 15]]
                )
            )
            lower.append([v[0] for v in ranges])
            upper.append([v[1] for v in ranges])
            axis_records[str(idx)] = {
                **record,
                "frame_columns_flex_spread_roll": frame.tolist(),
                "rotation_definition": (
                    "R_local = A Rx(flex) Ry(spread) Rz(roll) A^T; intrinsic XYZ"
                ),
                "range_degrees": ranges,
                "range_status": "experimental ranges, not clinical or authored limits",
            }
        self.frames = torch.tensor(np.array(frames), dtype=DT)
        self.lower = torch.tensor(np.deg2rad(lower), dtype=DT)
        self.upper = torch.tensor(np.deg2rad(upper), dtype=DT)
        self.axis_records = axis_records
        self.palm = palm
        self.rest21 = self.points(native)[0].numpy()
        centers = []
        radii = []
        tags = []
        levels = []
        radius = {
            "thumb": [0.010, 0.008, 0.0065],
            "index": [0.008, 0.0065, 0.0055],
            "middle": [0.0085, 0.007, 0.0055],
            "ring": [0.008, 0.0065, 0.005],
            "pinky": [0.007, 0.0055, 0.0045],
        }
        for finger, (_, ids, _) in FINGERS.items():
            for k in range(3):
                for t in [0.3, 0.7]:
                    centers.append((ids[k], ids[k + 1], t))
                    radii.append(radius[finger][k] * protocol["collision_radius_factor"])
                    tags.append(finger)
                    levels.append(k)
        self.sphere_specs = centers
        self.radii = torch.tensor(radii, dtype=DT)
        pairs = [
            (i, j)
            for i in range(len(centers))
            for j in range(i + 1, len(centers))
            if tags[i] != tags[j] and not (levels[i] == 0 and levels[j] == 0)
        ]
        self.pairs = np.array(pairs)
        self.distal = np.array([i for i, k in enumerate(levels) if k > 0])
        mask = self.layer.lbs_weights.numpy().argmax(1) == 0
        pv = (self.v0[mask] - self.j0[0]) @ self.basis
        lo, hi = np.percentile(pv, [15, 85], axis=0)
        self.palm_center = torch.tensor((lo + hi) / 2, dtype=DT)
        self.palm_radii = torch.tensor(np.maximum((hi - lo) / 2, [0.015, 0.018, 0.004]), dtype=DT)

    def points(self, output):
        j, v = output.joints, output.vertices
        pts = [j[:, 0]]
        for ids, _, tip in FINGERS.values():
            pts.extend(j[:, i] for i in ids)
            pts.append(v[:, tip])
        return torch.stack(pts, 1)

    def rotations(self, angles):
        return self.frames @ euler_xyz(angles) @ self.frames.transpose(-1, -2)

    def angles(self, rotations):
        a = self.frames.numpy()
        relative = a.transpose(0, 2, 1) @ rotations @ a
        return Rotation.from_matrix(relative).as_euler("XYZ")

    def common(self, obs):
        xyz = np.array(obs["seed_xyz_width_units"], float)
        uv = np.array(obs["xy_canonical_pixels"], float)
        src = self.rest21[PALM_IDS] - self.j0[0]
        target = xyz[PALM_IDS]
        src0 = src - src.mean(0)
        tar0 = target - target.mean(0)
        u, s, vt = np.linalg.svd(src0.T @ tar0)
        fix = np.eye(3)
        fix[-1, -1] = np.linalg.det(vt.T @ u.T)
        R = vt.T @ fix @ u.T
        q = src @ R.T
        qxy = q[:, :2]
        qt = qxy - qxy.mean(0)
        ut = uv[PALM_IDS] - uv[PALM_IDS].mean(0)
        scale = max(float(np.sum(qt * ut) / max(np.sum(qt * qt), 1e-12)), 1.0)
        shift = uv[PALM_IDS].mean(0) - scale * qxy.mean(0)
        span = max(float(np.linalg.norm(np.ptp(uv[PALM_IDS], axis=0))), 10.0)
        return {
            "root_matrix": R.tolist(),
            "scale_pixels_per_native": scale,
            "translation_pixels": shift.tolist(),
            "span_pixels": span,
            "palm_singular_values": s.tolist(),
            "z_status": "uncalibrated direction seed only",
            "degenerate_palm": bool(
                s[1] < 1e-7 or np.linalg.norm(np.ptp(uv[PALM_IDS], axis=0)) < 10
            ),
        }

    def seed_p(self, obs, common):
        t = time.perf_counter()
        xyz = np.array(obs["seed_xyz_width_units"], float)
        root = np.array(common["root_matrix"])
        rot = np.tile(np.eye(3), (15, 1, 1))
        global_rots = {0: root}
        for ids, mpids, tip in FINGERS.values():
            for k, idx in enumerate(ids):
                end = self.j0[ids[k + 1]] if k < 2 else self.v0[tip]
                direction = xyz[mpids[k + 1]] - xyz[mpids[k]]
                parent = int(self.layer.parents[idx])
                par = global_rots[parent]
                local = align_vectors(end - self.j0[idx], par.T @ direction)
                rot[idx - 1] = local
                global_rots[idx] = par @ local
        return rot, time.perf_counter() - t

    def pack(self, local, common):
        return np.r_[
            self.angles(local).ravel(),
            Rotation.from_matrix(common["root_matrix"]).as_rotvec(),
            0.0,
            0.0,
            0.0,
        ]

    def geometry(self, x):
        local = self.rotations(x[:45].reshape(15, 3))
        root = axis_angle(x[45:48])
        out = self.layer(betas=self.zeros, global_orient=root[None, None], hand_pose=local[None])
        return out, self.points(out)[0], local, root

    def project(self, points, x, common):
        s = common["scale_pixels_per_native"] * x[48].exp()
        uv = s * (points[:, :2] - torch.tensor(self.j0[0, :2], dtype=DT))
        return (
            uv
            + torch.tensor(common["translation_pixels"], dtype=DT)
            + common["span_pixels"] * x[49:51]
        )

    def proxy(self, points, root):
        spheres = torch.stack(
            [(1 - t) * points[a] + t * points[b] for a, b, t in self.sphere_specs]
        )
        i, j = self.pairs[:, 0], self.pairs[:, 1]
        distances = torch.linalg.vector_norm(spheres[i] - spheres[j], dim=-1)
        finger = torch.relu(
            self.radii[i] + self.radii[j] - distances - self.cfg["collision_tolerance_native"]
        )
        local = (spheres[self.distal] - torch.tensor(self.j0[0], dtype=DT)) @ root
        canon = local @ torch.tensor(self.basis, dtype=DT)
        norm = torch.linalg.vector_norm((canon - self.palm_center) / self.palm_radii, dim=-1)
        palm = torch.relu(
            (1 - norm) * self.palm_radii.min() - self.cfg["collision_tolerance_native"]
        )
        return torch.cat([finger, palm])

    def residual(self, x, obs, common):
        _, points, _, root = self.geometry(x)
        uv = self.project(points, x, common)
        sigma = max(
            self.cfg["minimum_sigma_px"], self.cfg["observation_sigma_span"] * common["span_pixels"]
        )
        r = (uv - torch.tensor(obs["xy_canonical_pixels"], dtype=DT)) / sigma
        delta = self.cfg["robust_delta"]
        r = r * torch.sqrt(2 / (torch.sqrt(1 + (r / delta) ** 2) + 1))
        r = r * torch.sqrt(torch.tensor(obs["manual_weights"], dtype=DT))[:, None]
        angles = x[:45].reshape(15, 3)
        p = (
            torch.tensor(
                [
                    self.cfg["prior_flex"] / np.deg2rad(90),
                    self.cfg["prior_spread"] / np.deg2rad(30),
                    self.cfg["prior_roll"] / np.deg2rad(20),
                ],
                dtype=DT,
            )
            * angles
        )
        rom = (
            torch.cat(
                [torch.relu(self.lower - angles).ravel(), torch.relu(angles - self.upper).ravel()]
            )
            * self.cfg["rom_weight"]
            / np.deg2rad(self.cfg["rom_sigma_degrees"])
        )
        rootp = (
            (root - torch.tensor(common["root_matrix"], dtype=DT)).ravel()
            * self.cfg["root_prior"]
            / 0.4
        )
        scalep = x[48:49] * self.cfg["scale_prior"] / 0.35
        collision = (
            self.proxy(points, root)
            * self.cfg["collision_weight"]
            / self.cfg["collision_sigma_native"]
        )
        return torch.cat([r.ravel(), p.ravel(), rom, rootp, scalep, collision])

    def solve(self, x0, obs, common):
        if common["degenerate_palm"]:
            return x0.copy(), {
                "numerical_converged": False,
                "status": -20,
                "message": "Degenerate palm: orientation and scale not identifiable",
                "nfev": 0,
                "njev": 0,
                "seconds": 0.0,
                "jacobian_evaluations": 0,
            }
        t = time.perf_counter()
        cache = {}
        calls = 0

        def compute(x):
            nonlocal calls
            if "x" not in cache or not np.array_equal(cache["x"], x):
                xt = torch.tensor(x, dtype=DT, requires_grad=True)
                value = self.residual(xt, obs, common)
                jac = torch.autograd.functional.jacobian(
                    lambda a: self.residual(a, obs, common), xt, vectorize=True
                )
                cache.update(x=x.copy(), value=value.detach().numpy(), jac=jac.detach().numpy())
                calls += 1
            return cache

        lower = np.r_[np.full(45, -np.pi * 2), np.full(3, -np.pi * 2), -np.log(2), -3, -3]
        upper = -lower
        try:
            res = least_squares(
                lambda x: compute(x)["value"],
                x0,
                jac=lambda x: compute(x)["jac"],
                bounds=(lower, upper),
                max_nfev=self.cfg["max_nfev"],
                ftol=self.cfg["ftol"],
                xtol=self.cfg["xtol"],
                gtol=self.cfg["gtol"],
                x_scale="jac",
            )
            return res.x, {
                "numerical_converged": bool(res.success),
                "status": int(res.status),
                "message": res.message,
                "nfev": res.nfev,
                "njev": res.njev,
                "optimality": float(res.optimality),
                "cost": float(res.cost),
                "seconds": time.perf_counter() - t,
                "jacobian_evaluations": calls,
            }
        except (ValueError, RuntimeError, FloatingPointError) as e:
            return x0.copy(), {
                "numerical_converged": False,
                "status": -99,
                "message": str(e),
                "seconds": time.perf_counter() - t,
                "jacobian_evaluations": calls,
            }

    def snapshot(self, x, obs, common):
        with torch.no_grad():
            xt = torch.tensor(x, dtype=DT)
            out, pts, local, root = self.geometry(xt)
            uv = self.project(pts, xt, common)
            proxy = self.proxy(pts, root)
        v = out.vertices[0].numpy()
        j = out.joints[0].numpy()
        origin = self.j0[0]
        side = obs["side"]
        mirror = np.array([-1, 1, 1]) if side == "left" else np.ones(3)
        display_R = np.array(common["root_matrix"])
        vd = ((v - origin) @ display_R + origin) * mirror
        jd = ((j - origin) @ display_R + origin) * mirror
        basis = (
            np.diag(mirror) @ self.basis @ (np.diag([1, 1, -1]) if side == "left" else np.eye(3))
        )
        faces = self.layer.faces[:, [0, 2, 1]] if side == "left" else self.layer.faces
        original_uv = uv.numpy().copy()
        if side == "left":
            original_uv[:, 0] = obs["width"] - 1 - original_uv[:, 0]
        model_uv = (
            common["scale_pixels_per_native"] * np.exp(x[48]) * (v[:, :2] - origin[:2])
            + common["translation_pixels"]
            + common["span_pixels"] * x[49:51]
        )
        if side == "left":
            model_uv[:, 0] = obs["width"] - 1 - model_uv[:, 0]
        dif = uv.numpy() - obs["xy_canonical_pixels"]
        dist = np.linalg.norm(dif, axis=1)
        angle = x[:45].reshape(15, 3)
        violation = np.maximum(
            self.lower.numpy() - angle, np.maximum(angle - self.upper.numpy(), 0)
        )
        span = common["span_pixels"]
        ev = self.cfg["evaluation"]
        rms = float(np.sqrt(np.mean(dist**2)))
        lengths = np.array(
            [np.linalg.norm(j[i] - j[p]) for i, p in enumerate(self.layer.parents) if p >= 0]
        )
        restlength = np.array(
            [
                np.linalg.norm(self.j0[i] - self.j0[p])
                for i, p in enumerate(self.layer.parents)
                if p >= 0
            ]
        )
        metrics = {
            "rms_pixels": rms,
            "max_pixels": float(dist.max()),
            "rms_over_palm_span": rms / span,
            "rom_max_violation_degrees": float(np.rad2deg(violation.max())),
            "proxy_max_overlap_native": float(proxy.max()),
            "bone_length_max_change_native": float(abs(lengths - restlength).max()),
            "per_landmark_residual_pixels": dif.tolist(),
            "fit_gate": bool(
                rms / span <= ev["fit_rms_span_max"] and dist.max() / span <= ev["fit_max_span_max"]
            ),
            "range_gate": bool(np.rad2deg(violation.max()) <= ev["rom_violation_degrees_max"]),
            "naturalness": "requires mesh and visual review; not inferred from fit",
            "publication_ready": False,
        }
        arrays = {
            "vertices": vd,
            "joints": jd,
            "origin": origin * mirror,
            "basis": basis,
            "faces": faces,
            "parents": self.layer.parents.numpy(),
            "raw_vertices": v,
            "raw_joints": j,
            "points21": pts.numpy(),
            "global_orient": root.numpy()[None],
            "hand_pose": local.numpy(),
            "betas": np.zeros(10),
            "x": x,
            "projected_joints": original_uv,
            "projected_vertices": model_uv,
        }
        return arrays, metrics
