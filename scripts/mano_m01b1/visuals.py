# ruff: noqa: E402
"""Fixed-camera B1 evidence, actual mesh checks and old proxy overlay."""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pyvista as pv
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from mano_m01a.diagnostics import proper_crossings, self_hits
from mano_m01a.render import SCALE, TARGET, render
from mano_m01b.evidence import board, overlay

OLD = ROOT / "output/mano-m01b/real-v01"
OUT = Path(os.environ.get("MANO_B1_OUTPUT", ROOT / "output/mano-m01b1"))


def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def dump(p, v):
    Path(p).write_text(json.dumps(v, indent=2))


def proxy_figure(dest):
    old = read(ROOT / "output/mano-m01b/visuals-v01/mesh_diagnostics.json")
    for route in ["B-P", "B-H"]:
        folder = OLD / "F_05/01_right"
        d = np.load(folder / route / "solved.npz")
        proxy = np.load(OUT / f"{route}_old_proxy.npz")
        common = read(folder / "common.json")
        # Exact raw-to-display transform from the old snapshot, unchanged camera.
        cv = (proxy["centers"] - d["origin"]) @ np.array(common["root_matrix"])
        cv = cv @ d["basis"]
        v = (d["vertices"] - d["origin"]) @ d["basis"]
        f = d["faces"]
        hits = next(
            r
            for r in old
            if r["folder"] == "F_05/01_right" and r["route"] == route and r["stage"] == "solved"
        )["face_pairs"]
        marked = sorted(set(i for pair in hits for i in pair))
        for style in ["surface", "proxy"]:
            p = pv.Plotter(off_screen=True, window_size=(900, 900), lighting="none")
            p.set_background("white")
            mesh = pv.PolyData(v, np.c_[np.full(len(f), 3), f].ravel())
            p.add_mesh(
                mesh,
                color="#d4bba4",
                opacity=0.35 if style == "proxy" else 1,
                smooth_shading=True,
                ambient=0.5,
            )
            p.add_mesh(mesh.extract_cells(marked), color="#dc2828", show_edges=True, ambient=0.6)
            if style == "proxy":
                for c, r in zip(cv, proxy["radii"], strict=True):
                    p.add_mesh(
                        pv.Sphere(radius=r, center=c, theta_resolution=16, phi_resolution=12),
                        color="#267abd",
                        opacity=0.35,
                        show_edges=True,
                        line_width=0.3,
                    )
            p.camera_position = [TARGET + np.array([0, 0, 0.6]), TARGET, (0, 1, 0)]
            p.enable_parallel_projection()
            p.camera.parallel_scale = SCALE
            p.add_light(
                pv.Light(
                    position=TARGET + np.array([-0.18, 0.25, 0.4]),
                    focal_point=TARGET,
                    intensity=0.8,
                )
            )
            p.screenshot(str(dest / f"{route}_{style}.png"))
            p.close()
    board(
        [dest / f"{r}_{s}.png" for r in ["B-P", "B-H"] for s in ["surface", "proxy"]],
        ["B-P actual crossings", "B-P old spheres", "B-H actual crossings", "B-H old spheres"],
        dest / "proxy_full.png",
    )
    board(
        [dest / f"{r}_{s}.png" for r in ["B-P", "B-H"] for s in ["surface", "proxy"]],
        ["B-P actual crossings", "B-P old spheres", "B-H actual crossings", "B-H old spheres"],
        dest / "proxy_crop.png",
        crop=(300, 170, 620, 540),
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    run = Path(a.run)
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    rows = read(run / "results.json")
    cases = sorted(set(r["case"] for r in rows))
    diag = []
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
    vr = names[weights.argmax(1)]
    for case in cases:
        dest = out / case
        dest.mkdir(parents=True)
        obs = read(OLD / case / "observation.json")
        side = obs["side"]
        photo = Image.open(obs["source_photo"]).convert("RGB")
        photo.save(dest / "photo.png")
        draw = ImageDraw.Draw(photo)
        for i, (x, y) in enumerate(obs["xy_original_pixels"]):
            draw.ellipse((x - 2, y - 2, x + 2, y + 2), fill="#00aacc")
            draw.text((x + 2, y), str(i), fill="#005588")
        photo.save(dest / "observations.png")
        variants = [("initial", OLD / case, "initial"), ("frozen", OLD / case, "solved")] + [
            (arm, run / arm / case, "solved")
            for arm in ["stability", "collision", "combined"]
            if (run / arm / case).exists()
        ]
        for label, folder, stage in variants:
            for route in ["B-P", "B-H"]:
                path = folder / route / f"{stage}.npz"
                d = np.load(path)
                st = read(folder / route / f"{stage}.json")
                t = time.perf_counter()
                hits = self_hits(d["vertices"], d["faces"])
                fr = np.array([max(sorted(set(vr[t])), key=list(vr[t]).count) for t in d["faces"]])
                cross = [(i, j) for i, j in hits if fr[i] != fr[j] and "palm" not in [fr[i], fr[j]]]
                diag.append(
                    {
                        "case": case,
                        "arm": label,
                        "route": route,
                        "all_pairs": len(hits),
                        "cross_finger": len(cross),
                        "finger_palm": sum(
                            fr[i] != fr[j] and "palm" in [fr[i], fr[j]] for i, j in hits
                        ),
                        "same_region": sum(fr[i] == fr[j] for i, j in hits),
                        "face_pairs": hits,
                        "strict_cross": sum(
                            bool(
                                proper_crossings(
                                    d["vertices"][d["faces"][i]], d["vertices"][d["faces"][j]]
                                )
                            )
                            for i, j in cross
                        ),
                        "seconds": time.perf_counter() - t,
                    }
                )
                marked = sorted(set(k for pair in hits for k in pair))
                for view in ["palm", "side", "oblique"]:
                    render(path, dest / f"{label}_{route}_{view}.png", side, view)
                    if label in ["frozen", "combined"] and case in [
                        "E_05/01_left",
                        "F_05/01_right",
                    ]:
                        render(
                            path,
                            dest / f"{label}_{route}_{view}_wire.png",
                            side,
                            view,
                            wire=True,
                            hit_faces=marked,
                        )
                overlay(d, st, obs, dest / f"{label}_{route}_photo.png")
        order = [("frozen", "B-P"), ("combined", "B-P"), ("frozen", "B-H"), ("combined", "B-H")]
        for view in ["palm", "side", "oblique", "photo"]:
            board(
                [dest / f"{label}_{r}_{view}.png" for label, r in order],
                [f"{r} {label} | {view}" for label, r in order],
                dest / f"comparison_{view}.png",
            )
        for area, crop, view in [
            ("fingers", (200, 180, 680, 560), "palm"),
            ("thumb", (200, 450, 700, 760), "palm"),
            ("side", (260, 220, 650, 680), "side"),
        ]:
            board(
                [dest / f"{label}_{r}_{view}.png" for label, r in order],
                [f"{r} {label} | {area} 2x" for label, r in order],
                dest / f"{area}_2x.png",
                crop=crop,
            )
        for r in ["B-P", "B-H"]:
            board(
                [
                    dest / f"{label}_{r}_{v}.png"
                    for v in ["palm", "side", "oblique"]
                    for label in ["frozen", "stability", "collision", "combined"]
                ],
                [
                    f"{r} {label} | {v}"
                    for v in ["palm", "side", "oblique"]
                    for label in ["frozen", "stability", "collision", "combined"]
                ],
                dest / f"{r}_all_arms.png",
            )
        dump(out / "mesh_diagnostics.json", diag)
        print(case, flush=True)
    proxy_figure(out)


if __name__ == "__main__":
    main()
