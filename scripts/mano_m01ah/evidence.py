"""Reuse frozen M01-A cameras and intersection diagnostics; no pose edits."""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from mano_m01a.diagnostics import proper_crossings, self_hits  # noqa: E402
from mano_m01a.render import SIZE, render  # noqa: E402

FINGERS = {
    "index": [1, 2, 3, 320],
    "middle": [4, 5, 6, 443],
    "ring": [10, 11, 12, 554],
    "pinky": [7, 8, 9, 671],
    "thumb": [13, 14, 15, 744],
}
FONT = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 22)


def board(paths, labels, out, columns=3, crop=None):
    ims = []
    for path, label in zip(paths, labels, strict=True):
        im = Image.open(path).convert("RGB")
        if crop:
            im = im.crop(crop).resize(
                ((crop[2] - crop[0]) * 2, (crop[3] - crop[1]) * 2), Image.Resampling.NEAREST
            )
        tile = Image.new("RGB", (im.width, im.height + 48), "white")
        tile.paste(im, (0, 48))
        ImageDraw.Draw(tile).text((12, 10), label, fill="black", font=FONT)
        ims.append(tile)
    w, h = ims[0].size
    canvas = Image.new("RGB", (w * columns, h * ((len(ims) + columns - 1) // columns)), "white")
    for i, im in enumerate(ims):
        canvas.paste(im, (i % columns * w, i // columns * h))
    canvas.save(out)


def bends(d):
    j = d["raw_joints"]
    v = d["raw_vertices"]
    result = {}
    for finger, (m, p, di, tip) in FINGERS.items():
        u = j[p] - j[m]
        w = j[di] - j[p]
        z = v[tip] - j[di]

        def angle(a, b):
            return float(
                np.rad2deg(
                    np.arccos(np.clip(np.dot(a, b) / np.linalg.norm(a) / np.linalg.norm(b), -1, 1))
                )
            )

        result[finger] = {
            "PIP_or_thumb_MCP_geometric_deg": angle(u, w),
            "DIP_or_thumb_IP_geometric_deg": angle(w, z),
        }
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    run = Path(a.run)
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    results = []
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
    labels = names[weights.argmax(1)]
    for row in json.loads((run / "results.json").read_text()):
        if row["status"] != "inferred_verified":
            continue
        folder = run / row["folder"]
        dest = out / row["folder"]
        dest.mkdir(parents=True)
        rec = {"case": row["case"], "side": row["side"], "hand": row["hand"], "routes": {}}
        pictures = []
        captions = []
        for route in ["AH1", "AH2"]:
            path = folder / f"{row['side']}_{route}.npz"
            d = np.load(path)
            v = d["vertices"]
            f = d["faces"]
            t = time.perf_counter()
            hits = self_hits(v, f)
            strict = [(aa, bb) for aa, bb in hits if proper_crossings(v[f[aa]], v[f[bb]])]
            face_names = [max(sorted(set(labels[ids])), key=list(labels[ids]).count) for ids in f]
            regions = {}
            for aa, bb in hits:
                key = "/".join(sorted([face_names[aa], face_names[bb]]))
                regions[key] = regions.get(key, 0) + 1
            rec["routes"][route] = {
                "intersection_triangle_pairs": len(hits),
                "independent_strict_pairs": len(strict),
                "face_pairs": hits,
                "regions": regions,
                "geometric_bend_degrees": bends(d),
                "diagnostic_seconds": time.perf_counter() - t,
                "visual_severity": "pending visual review; counts are not severity",
            }
            marked = sorted(set(x for pair in hits for x in pair))
            for view in ["palm", "side", "oblique"]:
                for style in ["shaded", "wire", "intersection"]:
                    destpng = dest / f"{route}_{view}_{style}.png"
                    t = time.perf_counter()
                    render(
                        path,
                        destpng,
                        row["side"],
                        view,
                        wire=style == "wire",
                        hit_faces=marked if style == "intersection" else None,
                    )
                    rec["routes"][route].setdefault("render_seconds", 0)
                    rec["routes"][route]["render_seconds"] += time.perf_counter() - t
                pictures.append(dest / f"{route}_{view}_shaded.png")
                captions.append(f"{route} | {view} | fixed scale")
        board(pictures, captions, dest / "surface_comparison.png")
        board(
            [
                dest / f"{route}_{view}_intersection.png"
                for route in ["AH1", "AH2"]
                for view in ["palm", "side", "oblique"]
            ],
            [
                f"{route} | {view} | intersecting faces"
                for route in ["AH1", "AH2"]
                for view in ["palm", "side", "oblique"]
            ],
            dest / "intersections.png",
        )
        # One fixed ROI in camera pixels for BOTH routes; no separate per-shape recentering.
        for region, crop, view in [
            ("finger_inner", (200, 220, 650, 590), "palm"),
            ("thumb_base", (140, 400, 760, 790), "palm"),
            ("suspect_side", (170, 230, 690, 680), "side"),
        ]:
            paths = [
                dest / f"{route}_{view}_{style}.png"
                for route in ["AH1", "AH2"]
                for style in ["shaded", "wire", "intersection"]
            ]
            board(
                paths,
                [
                    f"{r} | {s}"
                    for r in ["AH1", "AH2"]
                    for s in ["surface", "wire/X-ray", "intersections"]
                ],
                dest / f"{region}_crop.png",
                crop=crop,
            )
        aa = np.load(folder / f"{row['side']}_AH1.npz")
        bb = np.load(folder / f"{row['side']}_AH2.npz")
        delta = np.linalg.norm(aa["raw_vertices"] - bb["raw_vertices"], axis=1)
        tips = [320, 443, 554, 671, 744]
        rec["shape_only_changes"] = {
            "vertex_delta_rms_native": float(np.sqrt(np.mean(delta**2))),
            "vertex_delta_max_native": float(delta.max()),
            "tip_displacement_native": dict(
                zip(
                    FINGERS,
                    np.linalg.norm(
                        aa["raw_vertices"][tips] - bb["raw_vertices"][tips], axis=1
                    ).tolist(),
                    strict=True,
                )
            ),
            "projected_tip_displacement_px": dict(
                zip(
                    FINGERS,
                    np.linalg.norm(
                        aa["projected_vertices"][tips] - bb["projected_vertices"][tips], axis=1
                    ).tolist(),
                    strict=True,
                )
            ),
        }
        rec["diagnostic_contract"] = {
            "method": "Frozen M01-A VTK self_hits plus strict edge/triangle crossing",
            "exclude_shared_vertices": True,
            "box_and_cell_tolerance": 0,
            "strict_plane_tolerance_native": 1e-7,
            "not_measured": [
                "penetration depth",
                "penetration volume",
                "interhand contact correctness",
            ],
            "limitations": (
                "Open wrist, coplanar and adjacency folds can be missed; no-"
                "intersection report is not a guarantee. Approximate regions from "
                "original dominant weights."
            ),
        }
        results.append(rec)
        (dest / "diagnostics.json").write_text(json.dumps(rec, indent=2))
        print(row["folder"], {k: v["regions"] for k, v in rec["routes"].items()}, flush=True)
    (out / "summary.json").write_text(json.dumps(results, indent=2))
    (out / "camera_contract.json").write_text(
        json.dumps(
            {
                "source": "M01-A render.py unchanged",
                "panel_pixels": SIZE,
                "parallel_scale": 0.125,
                "target": [0, 0.075, 0],
                "AH1_AH2_common_display_transform": True,
                "photo_projection_not_repositioned": True,
                "crop_magnification": 2,
                "publication_ready": False,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
