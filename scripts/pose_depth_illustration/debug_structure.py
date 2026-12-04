from depth import *
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from pose_phase0.run import make_skeleton
from fingerspelling_asset_generator import line_art_renderer as lr
from structure import depth_buffer, silhouette_chains
import cv2

P = OUTPUT
a = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
t = np.load(P / "fixed/palm/pose.npz")["matrices"]
sk = make_skeleton(a, t)
d = np.array([0.0, 0.0, -1])
r = np.array([1.0, 0.0, 0.0])
up = np.array([0.0, 1.0, 0.0])
origin = np.array([[v.x, v.y, v.z] for v in (sk.body.left_shoulder, sk.body.right_shoulder)]).mean(
    0
)
scale = (
    295 / (sk.body.left_shoulder - sk.body.right_shoulder).length()
    if False
    else 295
    / np.linalg.norm(
        np.array(
            [
                sk.body.left_shoulder.x - sk.body.right_shoulder.x,
                sk.body.left_shoulder.y - sk.body.right_shoulder.y,
                sk.body.left_shoulder.z - sk.body.right_shoulder.z,
            ]
        )
    )
)
vb = (0, 0, 512, 512)
for side in ["right"]:
    m = linear_blend_skin(getattr(a, side + "_mesh"), t)
    p = lr._project_vertices(m.vertices, origin, r, up, scale, (256, 160))
    z = depth_buffer(p, m.vertices, m.faces, d, vb)
    inside = cv2.distanceTransform(np.isfinite(z).astype(np.uint8), cv2.DIST_L2, 5) / 3
    image = cv2.imread(str(P / "fixed/palm/shaded.png"))
    rows = []
    for ids in silhouette_chains(m.vertices, m.faces, d):
        xy = p[ids]
        zz = m.vertices[ids] @ d
        q = []
        dd = []
        for u, v, a0, b in zip(xy, xy[1:], zz, zz[1:]):
            n = max(2, int(np.linalg.norm(v - u) * 4))
            f = np.linspace(0, 1, n, endpoint=False)
            q.extend(u + (v - u) * f[:, None])
            dd.extend(a0 + (b - a0) * f)
        if not q:
            continue
        q = np.array(q)
        dd = np.array(dd)
        px = np.rint(q * 3).astype(int)
        xx = np.clip(px[:, 0], 0, 1535)
        yy = np.clip(px[:, 1], 0, 1535)
        err = np.full(len(q), np.inf)
        for dx in [-1, 0, 1]:
            for dy in [-1, 0, 1]:
                err = np.minimum(
                    err, abs(dd - z[np.clip(yy + dy, 0, 1535), np.clip(xx + dx, 0, 1535)])
                )
        vis = err < 0.0015
        core = vis & (inside[yy, xx] > 1.05)
        runs = []
        cuts = np.flatnonzero(np.diff(np.r_[False, core, False]))
        for aa, bb in zip(cuts[::2], cuts[1::2]):
            runs.append(float(np.linalg.norm(np.diff(q[aa:bb], axis=0), axis=1).sum()))
        if len(q) > 3:
            rows.append(
                {
                    "length": float(np.linalg.norm(np.diff(q, axis=0), axis=1).sum()),
                    "visible": int(vis.sum()),
                    "core": int(core.sum()),
                    "max_run": max(runs, default=0),
                    "mean_xy": q.mean(0).tolist(),
                }
            )
            for v, ok, c in zip(q, vis, core):
                if 295 < v[0] < 385 and 220 < v[1] < 265:
                    cv2.circle(
                        image,
                        tuple(np.rint(v * 2).astype(int)),
                        1,
                        (0, 0, 230) if c else (0, 220, 220) if ok else (240, 0, 0),
                        -1,
                    )
    cv2.imwrite(str(P / "fixed/palm/structure-cull-diagnostic.png"), image)
    (P / "fixed/palm/structure-cull.json").write_text(
        json.dumps(sorted(rows, key=lambda v: v["max_run"], reverse=True), indent=2),
        encoding="utf8",
    )
    print(sorted(rows, key=lambda v: v["max_run"], reverse=True)[:12])
