"""Small same-rule regression set, using existing complete poses and views."""

from freeze import *
from render import run
from pose_phase0.run import make_skeleton
from fingerspelling_asset_generator.svg_asset import CameraSnapshot
import shutil


def save_input(dest, asset, t, sk, cam, source):
    dest.mkdir(parents=True, exist_ok=False)
    d = np.array(cam.direction, dtype=float)
    d /= np.linalg.norm(d)
    right = np.cross(d, cam.view_up)
    right /= np.linalg.norm(right)
    up = np.cross(right, d)
    shoulder = np.array([[v.x, v.y, v.z] for v in (sk.body.left_shoulder, sk.body.right_shoulder)])
    origin = shoulder.mean(0)
    scale = 295 / np.linalg.norm(shoulder[0] - shoulder[1])
    arrays = {
        "matrices": t,
        "direction": d,
        "scale": scale,
        "origin": origin,
        "right": right,
        "up": up,
    }
    labels = []
    for side in SIDES:
        mesh = linear_blend_skin(getattr(asset, side + "_mesh"), t)
        q = lr._project_vertices(mesh.vertices, origin, right, up, scale, (256, 160))
        for k, value in [
            ("vertices", mesh.vertices),
            ("faces", mesh.faces),
            ("projected", q),
            ("rest", mesh.source_mesh.vertices),
        ]:
            arrays[side + "_" + k] = value
        labels.extend([side + ":" + r for r in mesh.source_mesh.face_regions])
    np.savez_compressed(dest / "input.npz", **arrays)
    (dest / "face-labels.json").write_text(json.dumps(labels), encoding="utf8")
    v = np.concatenate([arrays[s + "_vertices"] for s in SIDES])
    f = np.concatenate([arrays["left_faces"], arrays["right_faces"] + len(arrays["left_vertices"])])
    q = np.concatenate([arrays[s + "_projected"] for s in SIDES])
    rest = np.concatenate([arrays[s + "_rest"] for s in SIDES])
    t0 = time.perf_counter()
    z, ids = raster_faces(q, v, f, d)
    np.savez_compressed(
        dest / "frontmost.npz", vertices=v, faces=f, rest=rest, projected=q, owner=ids, depth=z
    )
    (dest / "input-lock.json").write_text(
        json.dumps(
            {
                "source_pose": str(source / "pose.npz"),
                "source_pose_sha256": sha(source / "pose.npz"),
                "arrays_sha256": sha(dest / "input.npz"),
                "source_svg_sha256": sha(source / "structure.svg"),
                "canvas": [0, 0, 512, 512],
                "scale": scale,
                "direction": d.tolist(),
                "raster_seconds": time.perf_counter() - t0,
                "identity": "existing native index coordinated 40; not an automatic recognition success",
            },
            indent=2,
        ),
        encoding="utf8",
    )


def main():
    asset = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
    for name, direction in [
        ("palm", (0, 0, -1)),
        ("back", (0, 0, 1)),
        ("oblique", (-0.45, 0, -0.893)),
    ]:
        source = ROOT / "output/pose-depth-illustration/fixed" / name
        dest = P / "checks" / name
        if not dest.exists():
            t = np.load(source / "pose.npz")["matrices"]
            sk = make_skeleton(asset, t)
            cam = CameraSnapshot(tuple(-3 * np.array(direction)), (0, 0, 0), (0, 1, 0), direction)
            save_input(dest, asset, t, sk, cam, source)
        run(dest, source / "structure.svg")
        shutil.copy2(source / "shaded.png", dest / "shaded.png")
        print(name, "done", flush=True)


if __name__ == "__main__":
    main()
