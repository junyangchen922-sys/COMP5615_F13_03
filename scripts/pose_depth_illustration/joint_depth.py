"""F-only joint palm-depth/local-pose candidate from three sourced ordinal rays."""

from depth import *
from scipy.spatial.transform import Rotation
from pose_phase1.rig import CompletePose
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from pose_phase1b.evaluate import render_real
from pose_phase0.metrics import contact_metrics

P = OUTPUT
folder = P / "real/F_05"
a = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
rigs = {s: load_rig(a, s, ROOT / "output/pose-phase0/native/extraction.json") for s in SIDES}
sk, cam, points, pixels, meta, *_ = load_case(a, "F_05")
base = read(folder / "observed.json")["solutions"]
t = np.load(folder / "observed.npz")["matrices"]
annotation = read(folder / "ordinal-depth.json")["source_annotation"]
meshes = {s: linear_blend_skin(getattr(a, s + "_mesh"), t) for s in SIDES}
problems = {}
initial = {}
free = {}
shapes = {}
lo = []
hi = []
x0 = []
for s, r in rigs.items():
    scale = read(ROOT / "output/pose-phase2a/ablation-audit.json")["F_05"]["shared_scale"]
    pr = RelativeProblem(
        r,
        (points[s] - points[s][0]) / scale,
        np.tile([1, 1, 0.1], (21, 1)),
        None,
        Experiment(scale=scale, depth_confidence=0.1),
    )
    pose = CompletePose.from_dict(r, base[s]["complete_pose"])
    x = np.zeros(pr.n)
    x[:3] = (pose.palm_world[:3, 3] - pr.initial[:3, 3]) * 1000
    x[3:6] = Rotation.from_matrix(pr.initial[:3, :3].T @ pose.palm_world[:3, :3]).as_euler("XYZ")
    for k, ((i, _, _), q) in enumerate(zip(pr.specs, pr.frames)):
        x[6 + 3 * k : 9 + 3 * k] = Rotation.from_matrix(q.T @ pose.local_rotations[i] @ q).as_euler(
            "XYZ"
        )
    x = np.clip(x, pr.lower + 1e-8, pr.upper - 1e-8)
    slots = np.delete(np.arange(pr.n), 2)
    problems[s] = pr
    initial[s] = x
    free[s] = slots
    shapes[s] = np.array(base[s]["shape_to_scene"])
    bound = np.r_[[3] * 3, [np.radians(10)] * 3, [np.radians(15)] * (pr.n - 6)]
    lo.extend(np.maximum(pr.lower[slots] + 1e-8, x[slots] - bound[slots]))
    hi.extend(np.minimum(pr.upper[slots] - 1e-8, x[slots] + bound[slots]))
    x0.extend(x[slots])
x0 = np.r_[x0, 0.0]
lo = np.r_[lo, -60.0]
hi = np.r_[hi, 60.0]
# Fixed material anchors at initial rays; visibility is re-raycast afterward.
material = {s: [] for s in SIDES}
for px in annotation["pixels"]:
    for s in SIDES:
        m = meshes[s]
        xy = to_pixels(m.vertices, meta)[m.faces]
        aa = xy[:, 1] - xy[:, 0]
        bb = xy[:, 2] - xy[:, 0]
        v = np.array(px) - xy[:, 0]
        den = aa[:, 0] * bb[:, 1] - aa[:, 1] * bb[:, 0]
        ok = abs(den) > 1e-12
        u = np.divide(
            v[:, 0] * bb[:, 1] - v[:, 1] * bb[:, 0], den, out=np.zeros(len(den)), where=ok
        )
        w = np.divide(
            aa[:, 0] * v[:, 1] - aa[:, 1] * v[:, 0], den, out=np.zeros(len(den)), where=ok
        )
        ids = np.flatnonzero(ok & (u >= 0) & (w >= 0) & (u + w <= 1))
        bary = np.column_stack([1 - u[ids] - w[ids], u[ids], w[ids]])
        zz = np.sum(m.vertices[m.faces[ids], 2] * bary, axis=1)
        k = int(zz.argmax() if s == "right" else zz.argmin())
        face = m.faces[ids[k]]
        bm = getattr(a, s + "_mesh")
        weights = {}
        r = rigs[s]
        for j, b in zip(face, bary[k]):
            for bone, weight in zip(bm.joint_indices[j], bm.joint_weights[j]):
                if weight == 0:
                    continue
                local = list(r.asset_indices).index(int(bone))
                vec = np.linalg.inv(r.bind_world[local]) @ np.r_[bm.vertices[j], 1]
                weights.setdefault(local, np.zeros(4))
                weights[local] += float(b * weight) * vec
        material[s].append(weights)


def evaluate(v, export=False):
    residual = []
    surfaces = {}
    mats = {}
    preds = {}
    sol = {}
    off = 0
    for s, r in rigs.items():
        pr = problems[s]
        x = initial[s].copy()
        x[free[s]] = v[off : off + len(free[s])]
        off += len(free[s])
        residual.extend(pr.residual(x))
        pose, world, pred = pr.evaluate(x, False)
        shape = shapes[s].copy()
        if s == "right":
            shape[2, 3] += v[-1] / 1000
        mats[s] = shape @ r.skinning(pose)
        preds[s] = pred * shape[0, 0] + shape[:3, 3]
        reference = np.array(base[s]["predicted_points_m"])
        residual.extend(((to_pixels(preds[s], meta) - to_pixels(reference, meta)) / 1.0).ravel())
        surfaces[s] = np.array(
            [
                (shape @ sum((world[i] @ p for i, p in weights.items()), np.zeros(4)))[:3]
                for weights in material[s]
            ]
        )
        residual.extend(
            ((to_pixels(surfaces[s], meta) - np.array(annotation["pixels"])) / 2.0).ravel()
        )
        sol[s] = {"complete_pose": pose.to_dict(r), "shape_to_scene": shape.tolist()}
    residual.extend(
        np.maximum(0, (surfaces["right"][:, 2] - surfaces["left"][:, 2]) * 1000 + 0.5) / 0.5
    )
    residual.append(v[-1] / 50)
    if export:
        return mats, preds, sol
    return np.array(residual)


start = time.perf_counter()
with threadpool_limits(limits=1):
    fit = least_squares(
        evaluate,
        x0,
        bounds=(lo, hi),
        jac="2-point",
        max_nfev=60,
        loss="soft_l1",
        ftol=1e-7,
        xtol=1e-7,
        gtol=1e-6,
    )
solve_s = time.perf_counter() - start
mats, pred, sol = evaluate(fit.x, True)
new = t.copy()
for s, r in rigs.items():
    new[list(r.asset_indices)] = mats[s]
np.savez_compressed(folder / "joint-depth-candidate.npz", matrices=new)
ms = [linear_blend_skin(getattr(a, s + "_mesh"), new) for s in SIDES]
render_real(ms, sk, cam, folder / "joint-depth-candidate.png")
rays = []
for px in annotation["pixels"]:
    h = {s: ray(m, px, meta) for s, m in zip(SIDES, ms)}
    rays.append(
        {
            "pixel": px,
            "hits": h,
            "gap_mm": None
            if any(v is None for v in h.values())
            else (h["left"][0] - h["right"][1]) * 1000,
        }
    )
row = {
    "source": annotation,
    "complete_solutions": sol,
    "solve_s": solve_s,
    "converged": bool(fit.success),
    "nfev": int(fit.nfev),
    "right_relative_z_m": float(fit.x[-1] / 1000),
    "rechecked_rays": rays,
    "xy_change_rms_px": {
        s: float(
            np.sqrt(
                np.mean(
                    np.sum(
                        (
                            to_pixels(pred[s], meta)
                            - to_pixels(np.array(base[s]["predicted_points_m"]), meta)
                        )
                        ** 2,
                        axis=1,
                    )
                )
            )
        )
        for s in SIDES
    },
    "surface_diagnostics": contact_metrics(ms, a),
    "trust_region": "both palms rotate <=10deg, all digit joints <=15deg, XY translation <=3mm, relative Z within +/-60mm; these are engineering bounds NOT observations",
    "depth_prior": "weak minimum-offset preference sigma50mm, not contact distance",
    "adopted": False,
    "publication_ready": False,
    "unknown_outside_annotated_rays": True,
}
(folder / "joint-depth.json").write_text(json.dumps(row, indent=2), encoding="utf8")
print(
    {
        k: v
        for k, v in row.items()
        if k not in ["source", "complete_solutions", "surface_diagnostics"]
    },
    flush=True,
)
