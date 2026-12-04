"""Fixed-camera shading of native evaluated surfaces, without geometric smoothing."""

import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pyvista as pv

VIEWS = {
    "front": (0, 0, -1),
    "oblique": (-0.7071, 0, -0.7071),
    "side": (-1, 0, 0),
    "palm": (0, 0, 1),
}
FOCUS = np.array([0, 0.065, 0.0])
SCALE = 0.145


def poly(v, f):
    return pv.PolyData(v, np.column_stack((np.full(len(f), 3), f)).ravel())


def render(v, f, path, view="front", wire=False, size=800):
    scene = pv.Plotter(off_screen=True, window_size=(size, size))
    scene.set_background("white")
    scene.add_mesh(
        poly(v, f),
        color="#c6b9a8",
        smooth_shading=not wire,
        show_edges=wire,
        edge_color="#282828",
        line_width=0.6,
        ambient=0.3,
        diffuse=0.7,
        specular=0.06,
        reset_camera=False,
    )
    scene.camera_position = [FOCUS + np.array(VIEWS[view]) * 3, FOCUS, (0, 1, 0)]
    scene.enable_parallel_projection()
    scene.camera.parallel_scale = SCALE
    scene.screenshot(str(path))
    scene.close()


def panel(paths, labels, out, columns=None, size=400):
    cells = []
    for p, label in zip(paths, labels, strict=True):
        im = cv2.imread(str(p))
        im = cv2.resize(im, (size, size))
        top = np.full((36, size, 3), 255, np.uint8)
        cv2.putText(
            top, label, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (25, 25, 25), 1, cv2.LINE_AA
        )
        cells.append(np.vstack([top, im]))
    columns = columns or len(cells)
    while len(cells) % columns:
        cells.append(np.full_like(cells[0], 255))
    cv2.imwrite(
        str(out),
        np.vstack([np.hstack(cells[i : i + columns]) for i in range(0, len(cells), columns)]),
    )


def main():
    root = Path(sys.argv[1])
    side = sys.argv[2] if len(sys.argv) > 2 else "right"
    paths = []
    labels = []
    t = time.perf_counter()
    for p in sorted(root.glob("*/" + side + ".npz")):
        d = dict(np.load(p))
        reg = np.linalg.inv(d["transforms"][1])
        for key in ("vertices", "base_vertices"):
            d[key] = d[key] @ reg[:3, :3].T + reg[:3, 3]
        dest = p.parent / "registered-images" / side
        dest.mkdir(parents=True, exist_ok=True)
        for view in VIEWS:
            render(d["vertices"], d["faces"], dest / (view + ".png"), view)
            render(
                d["base_vertices"], d["base_faces"], dest / (view + "-cage.png"), view, wire=True
            )
        paths.append(dest / "front.png")
        labels.append(p.parent.name)
        print(p.parent.name, flush=True)
    panel(paths, labels, root / (side + "-registered-front.png"), columns=4)
    (root / (side + "-render.json")).write_text(
        json.dumps(
            {
                "seconds": time.perf_counter() - t,
                "focus_m": FOCUS.tolist(),
                "parallel_scale_m": SCALE,
                "views": VIEWS,
                "resolution": [800, 800],
                "geometry_smoothing": False,
                "registration": "inverse full native palm skinning transform; removes only whole-hand rigid placement",
                "wire": "deformed base cage at native Multires level 0; not final surface geometry",
            },
            indent=2,
        ),
        encoding="utf8",
    )


if __name__ == "__main__":
    main()
