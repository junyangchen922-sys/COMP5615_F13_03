"""Render saved native geometry without fitting, smoothing, or changing shape."""

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pyvista as pv
from PIL import Image, ImageDraw, ImageFont

SIZE = 900
TARGET = np.array([0.0, 0.075, 0.0])
SCALE = 0.125


def render(path, out, side, view, wire=False, flat=False, hit_faces=None):
    d = np.load(path, allow_pickle=False)
    v = (d["vertices"] - d["origin"]) @ d["basis"]
    j = (d["joints"] - d["origin"]) @ d["basis"]
    faces = d["faces"]
    mesh = pv.PolyData(v, np.column_stack([np.full(len(faces), 3), faces]).ravel())
    sign = 1 if side == "right" else -1
    dirs = {
        "palm": np.array([0, 0, sign]),
        "back": np.array([0, 0, -sign]),
        "side": np.array([1, 0, 0]),
        "oblique": np.array([0.65, 0.05, sign]),
    }
    direction = dirs[view]
    direction = direction / np.linalg.norm(direction)
    p = pv.Plotter(off_screen=True, window_size=(SIZE, SIZE), lighting="none")
    p.set_background("white")
    p.add_mesh(
        mesh,
        color="#d4bba4",
        smooth_shading=not flat,
        split_sharp_edges=False,
        ambient=0.23,
        diffuse=0.72,
        specular=0.12,
        specular_power=25,
        show_edges=wire,
        edge_color="#64564c",
        line_width=0.6,
    )
    if hit_faces is not None and len(hit_faces):
        marked = mesh.extract_cells(np.asarray(hit_faces, dtype=int))
        p.add_mesh(
            marked,
            color="#d93132",
            ambient=0.5,
            show_edges=True,
            edge_color="#891111",
            line_width=1,
        )
    if wire:
        for k, parent in enumerate(d["parents"]):
            if parent >= 0:
                p.add_mesh(
                    pv.Line(j[parent], j[k]),
                    color="#207bc1",
                    line_width=3,
                    render_lines_as_tubes=True,
                )
        p.add_points(j, color="#124478", point_size=8, render_points_as_spheres=True)
    p.camera_position = [TARGET + direction * 0.6, TARGET, (0, 1, 0)]
    p.enable_parallel_projection()
    p.camera.parallel_scale = SCALE
    p.add_light(
        pv.Light(
            position=TARGET + direction * 0.4 + np.array([-0.18, 0.25, 0.05]),
            focal_point=TARGET,
            intensity=0.85,
        )
    )
    p.add_light(
        pv.Light(
            position=TARGET + direction * 0.3 + np.array([0.25, 0.05, 0]),
            focal_point=TARGET,
            intensity=0.28,
        )
    )
    p.screenshot(str(out))
    p.close()
    if wire:
        # Explicit x-ray overlay, not a visibility claim about internal joints.
        right = np.cross(np.array([0.0, 1.0, 0.0]), direction)
        right /= np.linalg.norm(right)
        up = np.cross(direction, right)
        delta = j - TARGET
        xy = np.column_stack(
            [
                SIZE / 2 + delta @ right * SIZE / (2 * SCALE),
                SIZE / 2 - delta @ up * SIZE / (2 * SCALE),
            ]
        )
        im = Image.open(out).convert("RGB")
        draw = ImageDraw.Draw(im)
        for k, parent in enumerate(d["parents"]):
            if parent >= 0:
                draw.line([tuple(xy[parent]), tuple(xy[k])], fill="#147fbc", width=2)
        for k, point in enumerate(xy):
            x, y = point
            draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill="#144f87")
            draw.text((x + 4, y), str(k), fill="#104e76")
        im.save(out)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--input", required=True)
    a.add_argument("--output", required=True)
    a.add_argument("--views", default="palm,back,side")
    a.add_argument("--glob", default="*.npz")
    a.add_argument("--wire", action="store_true")
    args = a.parse_args()
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=False)
    timings = {}
    paths = sorted(Path(args.input).glob(args.glob))
    for path in paths:
        side = path.stem.split("_")[0]
        row = []
        for view in args.views.split(","):
            for wire in [False, True] if args.wire else [False]:
                name = f"{path.stem}_{view}" + ("_wire" if wire else "") + ".png"
                start = time.perf_counter()
                render(path, out / name, side, view, wire)
                timings[name] = time.perf_counter() - start
                im = Image.open(out / name).convert("RGB")
                draw = ImageDraw.Draw(im)
                draw.text(
                    (24, 18),
                    f"{path.stem} | {view} | "
                    + ("wire / X-ray joints" if wire else "native surface"),
                    fill="black",
                    font=ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 18),
                )
                im.save(out / name)
                row.append(im)
        sheet = Image.new(
            "RGB", (SIZE * len(args.views.split(",")), SIZE * (2 if args.wire else 1)), "white"
        )
        for k, im in enumerate(row):
            x = k // 2 if args.wire else k
            y = k % 2 if args.wire else 0
            sheet.paste(im, (x * SIZE, y * SIZE))
        sheet.save(out / f"{path.stem}_views.png")
        print(path.stem, flush=True)
    (out / "render_contract.json").write_text(
        json.dumps(
            {
                "size": [SIZE, SIZE],
                "target": TARGET.tolist(),
                "parallel_scale": SCALE,
                "units": (
                    "native MANO coordinate units, conventional metres (not person-specific "
                    "measurement)"
                ),
                "no_geometry_smoothing": True,
                "smooth_vertex_normals_for_display_only": True,
                "timings_seconds": timings,
            },
            indent=2,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
