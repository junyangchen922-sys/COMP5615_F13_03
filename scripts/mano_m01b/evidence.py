"""Fixed-camera evidence and actual mesh diagnostics for every route/stage."""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pyvista as pv
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from mano_m01a.diagnostics import proper_crossings, self_hits  # noqa: E402
from mano_m01a.render import render  # noqa: E402

FONT = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 22)
ORDER = [("B-P", "initial"), ("B-P", "solved"), ("B-H", "initial"), ("B-H", "solved")]
VIEWS = ["palm", "side", "oblique"]


def board(paths, labels, dest, columns=4, crop=None):
    tiles = []
    for path, label in zip(paths, labels, strict=True):
        im = Image.open(path).convert("RGB")
        if crop:
            im = im.crop(crop).resize(
                ((crop[2] - crop[0]) * 2, (crop[3] - crop[1]) * 2), Image.Resampling.NEAREST
            )
        tile = Image.new("RGB", (im.width, im.height + 50), "white")
        tile.paste(im, (0, 50))
        ImageDraw.Draw(tile).text((10, 10), label, font=FONT, fill="black")
        tiles.append(tile)
    w, h = tiles[0].size
    canvas = Image.new("RGB", (columns * w, h * ((len(tiles) + columns - 1) // columns)), "white")
    for i, im in enumerate(tiles):
        canvas.paste(im, (i % columns * w, i // columns * h))
    canvas.save(dest)


def overlay(data, state, obs, output):
    photo = Image.open(obs["source_photo"]).convert("RGB")
    w, h = photo.size
    d = data
    scale = state["camera"]["scale_pixels_per_native"]
    xy = d["projected_vertices"]
    v = np.c_[xy[:, 0], -xy[:, 1], -d["raw_vertices"][:, 2] * scale]
    mesh = pv.PolyData(v, np.c_[np.full(len(d["faces"]), 3), d["faces"]].ravel())
    p = pv.Plotter(off_screen=True, window_size=(w, h), lighting="none")
    p.set_background("white")
    p.add_mesh(mesh, color="#aac7dd", smooth_shading=True, ambient=0.3, diffuse=0.7)
    center = (w / 2, -h / 2, 0)
    p.camera_position = [(w / 2, -h / 2, 2000), center, (0, 1, 0)]
    p.enable_parallel_projection()
    p.camera.parallel_scale = h / 2
    p.add_light(
        pv.Light(position=(w / 2 - 300, -h / 2 + 400, 1500), focal_point=center, intensity=1)
    )
    pixels = p.screenshot(transparent_background=True, return_img=True)
    p.close()
    foreground = Image.fromarray(pixels).convert("RGBA")
    foreground.putalpha(foreground.getchannel("A").point(lambda x: round(x * 0.78)))
    result = Image.alpha_composite(photo.convert("RGBA"), foreground).convert("RGB")
    result.save(output)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--render-cases", nargs="*")
    a = p.parse_args()
    run = Path(a.run)
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    weights = np.load(ROOT / "output/mano-m01a/audit-v01/right_neutral.npz")["weights"]
    names = np.array(
        [
            "palm",
            "index",
            "index",
            "index",
            "middle",
            "middle",
            "middle",
            "pinky",
            "pinky",
            "pinky",
            "ring",
            "ring",
            "ring",
            "thumb",
            "thumb",
            "thumb",
        ]
    )
    regions = names[weights.argmax(1)]
    rows = json.loads((run / "results.json").read_text())
    results = []
    for name in sorted(set(row["folder"] for row in rows)):
        folder = run / name
        dest = out / name
        dest.mkdir(parents=True)
        do_render = a.render_cases is None or name in a.render_cases
        obs = json.loads((folder / "observation.json").read_text())
        side = obs["side"]
        original = Image.open(obs["source_photo"]).convert("RGB")
        draw = ImageDraw.Draw(original)
        for i, (x, y) in enumerate(obs["xy_original_pixels"]):
            draw.ellipse((x - 2, y - 2, x + 2, y + 2), fill="#00e5ff")
            draw.text((x + 3, y), str(i), fill="#006c97")
        original.save(dest / "observations.png")
        for route, stage in ORDER:
            path = folder / route / f"{stage}.npz"
            d = np.load(path)
            state = json.loads((folder / route / f"{stage}.json").read_text())
            t = time.perf_counter()
            hits = self_hits(d["vertices"], d["faces"])
            strict = [
                (i, j)
                for i, j in hits
                if proper_crossings(d["vertices"][d["faces"][i]], d["vertices"][d["faces"][j]])
            ]
            faces = [
                max(sorted(set(regions[ids])), key=list(regions[ids]).count) for ids in d["faces"]
            ]
            counts = {}
            same = 0
            cross = 0
            palm = 0
            for i, j in hits:
                key = "/".join(sorted([faces[i], faces[j]]))
                counts[key] = counts.get(key, 0) + 1
                if faces[i] == faces[j]:
                    same += 1
                elif "palm" in [faces[i], faces[j]]:
                    palm += 1
                else:
                    cross += 1
            record = {
                "folder": name,
                "route": route,
                "stage": stage,
                "pairs": len(hits),
                "strict_pairs": len(strict),
                "same_region_pairs": same,
                "cross_finger_pairs": cross,
                "finger_palm_pairs": palm,
                "regions": counts,
                "face_pairs": hits,
                "diagnostic_seconds": time.perf_counter() - t,
                "local_fold_status": (
                    "same-region pairs are not automatically a native asset defect"
                ),
                "limits": (
                    "No penetration depth or interhand check; adjacent vertices "
                    "excluded; coplanar or containment may be missed"
                ),
            }
            marked = sorted(set(v for pair in hits for v in pair))
            t = time.perf_counter()
            for view in VIEWS if do_render else []:
                for style in ["shaded", "wire", "intersection"]:
                    render(
                        path,
                        dest / f"{route}_{stage}_{view}_{style}.png",
                        side,
                        view,
                        wire=style == "wire",
                        hit_faces=marked if style == "intersection" else None,
                    )
            if do_render:
                overlay(d, state, obs, dest / f"{route}_{stage}_photo.png")
            record["render_seconds"] = time.perf_counter() - t
            results.append(record)
        if not do_render:
            (out / "mesh_diagnostics.json").write_text(json.dumps(results, indent=2))
            continue
        for style in ["shaded", "wire", "intersection"]:
            paths = [
                dest / f"{route}_{stage}_{view}_{style}.png"
                for view in VIEWS
                for route, stage in ORDER
            ]
            labels = [f"{route} {stage} | {view}" for view in VIEWS for route, stage in ORDER]
            board(paths, labels, dest / f"{style}_comparison.png")
        for area, crop, view in [
            ("fold", (160, 220, 740, 640), "palm"),
            ("thumb", (120, 410, 800, 800), "palm"),
            ("side", (200, 220, 690, 680), "side"),
        ]:
            board(
                [
                    dest / f"{r}_{s}_{view}_{style}.png"
                    for style in ["shaded", "wire", "intersection"]
                    for r, s in ORDER
                ],
                [
                    f"{r} {s} | {style}"
                    for style in ["surface", "wire / X-ray", "intersections"]
                    for r, s in ORDER
                ],
                dest / f"{area}_crop.png",
                crop=crop,
            )
        photos = []
        for r, s in ORDER:
            im = Image.open(dest / f"{r}_{s}_photo.png")
            im = im.resize((im.width * 2, im.height * 2), Image.Resampling.LANCZOS)
            tmp = dest / f"{r}_{s}_photo_2x.png"
            im.save(tmp)
            photos.append(tmp)
        board(photos, [f"{r} {s}" for r, s in ORDER], dest / "photo_comparison.png")
        print(
            name,
            [
                (x["route"], x["stage"], x["cross_finger_pairs"])
                for x in results
                if x["folder"] == name
            ],
            flush=True,
        )
        (out / "mesh_diagnostics.json").write_text(json.dumps(results, indent=2))
    (out / "camera_contract.json").write_text(
        json.dumps(
            {
                "fixed_camera": (
                    "M01-A 900px, parallel_scale .125, fixed common initial root "
                    "for each sample, no per-route recenter"
                ),
                "original_projection": (
                    "same full image canvas, actual solved scale/root shown; no "
                    "independent presentation alignment"
                ),
                "magnification": 2,
                "publication_ready": False,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
