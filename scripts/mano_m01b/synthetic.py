"""Independent direction/mapping/FK checks and small synthetic solver fixtures."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from core import DT, FINGERS, ROOT, Solver, dump, sha
from prepare import make_observation
from scipy.spatial.transform import Rotation


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--models", required=True)
    p.add_argument("--protocol", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    cfg = json.loads(Path(a.protocol).read_text(encoding="utf-8-sig"))
    solver = Solver(a.models, cfg)
    dump(out / "axes.json", solver.axis_records)
    dump(out / "protocol.json", cfg)
    checks = {}
    identity = solver.rotations(torch.zeros(15, 3, dtype=DT)).numpy()
    np.testing.assert_allclose(identity, np.tile(np.eye(3), (15, 1, 1)), atol=1e-12)
    random = np.random.default_rng(1701).normal(0, 0.25, (15, 3))
    local = solver.rotations(torch.tensor(random, dtype=DT)).numpy()
    np.testing.assert_allclose(solver.angles(local), random, atol=1e-12)
    checks["intrinsic_euler_matrix_roundtrip"] = True
    scans = []
    for idx in range(1, 16):
        aa = np.zeros((15, 3))
        aa[idx - 1, 0] = np.deg2rad(5)
        outputs = []
        for sign in [-1, 1]:
            with torch.no_grad():
                o = solver.layer(
                    betas=solver.zeros,
                    hand_pose=solver.rotations(torch.tensor(aa * sign, dtype=DT))[None],
                )
            for _, (ids, _, tip) in FINGERS.items():
                if idx in ids:
                    k = ids.index(idx)
                    point = o.joints[0, ids[k + 1]].numpy() if k < 2 else o.vertices[0, tip].numpy()
                    outputs.append(point)
        direction = float((outputs[1] - outputs[0]) @ solver.palm)
        assert direction > 0
        scans.append({"joint": idx, "minus_to_plus_displacement_towards_verified_palm": direction})
    checks["native_small_angle_scan"] = scans
    # Actual M01-A coordinates and surface tips are used; no fake joints at the wrist.
    audit = np.load(ROOT / "output/mano-m01a/audit-v01/right_neutral.npz")
    np.testing.assert_allclose(solver.v0, audit["vertices"], atol=1e-7)
    for _, (ids, mpids, tip) in FINGERS.items():
        np.testing.assert_allclose(solver.rest21[mpids[:3]], solver.j0[ids], atol=1e-12)
        np.testing.assert_allclose(solver.rest21[mpids[3]], solver.v0[tip], atol=1e-12)
    checks["native_mapping_and_betas0_geometry"] = True
    records = []
    R = np.diag([1, -1, -1]) @ solver.basis.T
    for name in ["right_open", "right_index_medium", "right_asymmetric"]:
        pose = json.loads((ROOT / f"output/mano-m01a/actions-v01/{name}.json").read_text())
        local = Rotation.from_rotvec(
            np.array(pose["hand_pose_axis_angle_rad"]).reshape(15, 3)
        ).as_matrix()
        with torch.no_grad():
            native = solver.layer(
                betas=solver.zeros,
                global_orient=torch.tensor(R[None, None], dtype=DT),
                hand_pose=torch.tensor(local[None], dtype=DT),
            )
        pts = solver.points(native)[0].numpy()
        q = (pts - solver.j0[0]) * 1500
        uv = q[:, :2] + [256, 350]
        raw = np.c_[uv / 512, (q[:, 2] - q[0, 2]) / 512]
        obs = make_observation(raw, 512, 512, "right")
        obs["source"] = "synthetic M01-A known complete pose, not photograph or human truth"
        common = solver.common(obs)
        P, psecs = solver.seed_p(obs, common)
        rng = np.random.default_rng(900)
        H = local @ Rotation.from_rotvec(rng.normal(0, np.deg2rad(3), (15, 3))).as_matrix()
        folder = out / name
        folder.mkdir()
        dump(folder / "observation.json", obs)
        dump(folder / "common.json", common)
        for route, rot in [("P", P), ("FullPosePerturbed", H)]:
            x0 = solver.pack(rot, common)
            x, info = solver.solve(x0, obs, common)
            for label, xx in [("initial", x0), ("solved", x)]:
                arrays, metric = solver.snapshot(xx, obs, common)
                np.savez_compressed(folder / f"{route}_{label}.npz", **arrays)
                dump(folder / f"{route}_{label}.json", metric)
            records.append(
                {
                    "name": name,
                    "route": route,
                    "heldout": name == "right_asymmetric",
                    "solve": info,
                    "metrics": metric,
                }
            )
            print(name, route, info["seconds"], info["status"], metric["rms_pixels"], flush=True)
    # Analytic derivative is checked independently with central differences.
    xt = torch.tensor(x0, dtype=DT, requires_grad=True)
    jac = torch.autograd.functional.jacobian(
        lambda z: solver.residual(z, obs, common), xt, vectorize=True
    ).numpy()
    errors = []
    for k in [0, 1, 2, 18, 44, 45, 48, 49, 50]:
        d = np.zeros(51)
        d[k] = 1e-6
        finite = (
            solver.residual(torch.tensor(x0 + d, dtype=DT), obs, common)
            - solver.residual(torch.tensor(x0 - d, dtype=DT), obs, common)
        ).numpy() / (2e-6)
        errors.append(float(abs(finite - jac[:, k]).max()))
    assert max(errors) < 1e-4, errors
    checks["jacobian_central_difference_max"] = max(errors)
    checks["asset_sha256"] = sha(Path(a.models) / "MANO_RIGHT.pkl")
    dump(out / "checks.json", checks)
    dump(out / "results.json", records)


if __name__ == "__main__":
    main()
