"""Frozen full-pose inputs and per-pixel frontmost triangle ownership."""

import sys, json, hashlib, time, os
from pathlib import Path
import numpy as np, cv2

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "scripts"),
    str(ROOT / "src"),
    str(ROOT / "fingerspelling-asset-generator/src"),
]
from pose_phase2a.inputs import read, sha, load_case, SIDES
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator import line_art_renderer as lr

P = Path(os.environ.get("LINE_READABILITY_OUTPUT", ROOT / "output/line-readability"))


def raster_faces(projected, vertices, faces, direction, size=1536):
    zbuf = np.full((size, size), np.inf)
    owner = np.full((size, size), -1, np.int32)
    xy = projected * size / 512.0
    z = vertices @ direction
    for i, face in enumerate(faces):
        p = xy[face]
        zz = z[face]
        lo = np.maximum(np.floor(p.min(0)).astype(int), 0)
        hi = np.minimum(np.ceil(p.max(0)).astype(int), size - 1)
        if np.any(hi < lo):
            continue
        den = (p[1, 1] - p[2, 1]) * (p[0, 0] - p[2, 0]) + (p[2, 0] - p[1, 0]) * (p[0, 1] - p[2, 1])
        if abs(den) < 1e-10:
            continue
        yy, xx = np.mgrid[lo[1] : hi[1] + 1, lo[0] : hi[0] + 1]
        a = ((p[1, 1] - p[2, 1]) * (xx - p[2, 0]) + (p[2, 0] - p[1, 0]) * (yy - p[2, 1])) / den
        b = ((p[2, 1] - p[0, 1]) * (xx - p[2, 0]) + (p[0, 0] - p[2, 0]) * (yy - p[2, 1])) / den
        c = 1 - a - b
        value = a * zz[0] + b * zz[1] + c * zz[2]
        depth = zbuf[lo[1] : hi[1] + 1, lo[0] : hi[0] + 1]
        ids = owner[lo[1] : hi[1] + 1, lo[0] : hi[0] + 1]
        take = (a >= -1e-6) & (b >= -1e-6) & (c >= -1e-6) & (value < depth)
        depth[take] = value[take]
        ids[take] = i
    return zbuf, owner


def freeze():
    P.mkdir(exist_ok=False)
    asset = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
    sk, cam, *_ = load_case(asset, "E_05")
    source = ROOT / "output/pose-depth-illustration/real/E_05/render-only/pose.npz"
    t = np.load(source)["matrices"]
    meshes = [linear_blend_skin(getattr(asset, s + "_mesh"), t) for s in SIDES]
    d = np.array(cam.direction, dtype=float)
    d /= np.linalg.norm(d)
    right = np.cross(d, cam.view_up)
    right /= np.linalg.norm(right)
    up = np.cross(right, d)
    shoulders = np.array([[v.x, v.y, v.z] for v in (sk.body.left_shoulder, sk.body.right_shoulder)])
    origin = shoulders.mean(0)
    scale = 295 / np.linalg.norm(shoulders[0] - shoulders[1])
    proj = [lr._project_vertices(m.vertices, origin, right, up, scale, (256, 160)) for m in meshes]
    arrays = {
        "matrices": t,
        "direction": d,
        "scale": scale,
        "origin": origin,
        "right": right,
        "up": up,
    }
    labels = []
    faceoffset = 0
    for side, m, q in zip(SIDES, meshes, proj):
        for k, v in [
            ("vertices", m.vertices),
            ("faces", m.faces),
            ("projected", q),
            ("rest", m.source_mesh.vertices),
        ]:
            arrays[side + "_" + k] = v
        labels.extend([side + ":" + r for r in m.source_mesh.face_regions])
    np.savez_compressed(P / "input.npz", **arrays)
    (P / "face-labels.json").write_text(json.dumps(labels), encoding="utf8")
    files = [
        source,
        *[
            f
            for f in (ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1").glob("*")
            if f.is_file()
        ],
        *list((ROOT / "scripts/pose_depth_illustration").glob("*.py")),
    ]
    (P / "input-lock.json").write_text(
        json.dumps(
            {
                "source_pose": str(source),
                "sha256": {str(f.relative_to(ROOT)): sha(f) for f in files},
                "arrays_sha256": sha(P / "input.npz"),
                "camera": read(
                    ROOT / "output/pose-depth-illustration/real/E_05/render-only/manifest.json"
                )["camera"],
                "scale": scale,
                "canvas": [0, 0, 512, 512],
                "publication_ready": False,
                "known_defects": [
                    "right folded digit crowding/intersections",
                    "thenar native groove",
                    "unknown cross-hand contact depth",
                ],
                "bone_pose_mesh_camera_unchanged": True,
            },
            indent=2,
        ),
        encoding="utf8",
    )
    return arrays, labels


if __name__ == "__main__":
    arrays, labels = freeze()
    v = np.concatenate([arrays[s + "_vertices"] for s in SIDES])
    r = np.concatenate([arrays[s + "_rest"] for s in SIDES])
    f = np.concatenate([arrays["left_faces"], arrays["right_faces"] + len(arrays["left_vertices"])])
    q = np.concatenate([arrays[s + "_projected"] for s in SIDES])
    start = time.perf_counter()
    z, ids = raster_faces(q, v, f, arrays["direction"])
    np.savez_compressed(
        P / "frontmost.npz", depth=z, owner=ids, vertices=v, faces=f, rest=r, projected=q
    )
    names = sorted(set(labels))
    codes = np.array([names.index(n) + 1 for n in labels])
    parts = np.zeros(ids.shape, np.uint8)
    parts[ids >= 0] = codes[ids[ids >= 0]]
    palette = np.array(
        [
            [255, 255, 255],
            [220, 140, 140],
            [140, 205, 240],
            [210, 190, 120],
            [240, 170, 240],
            [160, 220, 170],
            [190, 190, 190],
            [180, 120, 200],
            [120, 170, 220],
            [180, 220, 140],
            [240, 190, 140],
            [160, 190, 240],
            [140, 230, 200],
            [210, 150, 180],
            [200, 170, 120],
            [120, 210, 140],
        ],
        np.uint8,
    )
    cv2.imwrite(str(P / "parts.png"), palette[parts])
    np.save(P / "parts.npy", parts)
    (P / "parts-key.json").write_text(json.dumps(names, indent=2), encoding="utf8")
    print("raster seconds", time.perf_counter() - start, names, flush=True)
