"""Human-readable evidence sheets from actual renders, never retouch mesh output."""

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from render import render

FONT = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 24)


def tile(paths, labels, out, columns=3, crop=None, zoom=1):
    ims = []
    for p, label in zip(paths, labels, strict=True):
        im = Image.open(p).convert("RGB")
        if crop:
            im = im.crop(crop)
        if zoom != 1:
            im = im.resize((im.width * zoom, im.height * zoom), Image.Resampling.NEAREST)
        canvas = Image.new("RGB", (im.width, im.height + 60), "white")
        canvas.paste(im, (0, 60))
        ImageDraw.Draw(canvas).text((16, 12), label, fill="black", font=FONT)
        ims.append(canvas)
    w, h = ims[0].size
    sheet = Image.new("RGB", (w * columns, h * ((len(ims) + columns - 1) // columns)), "white")
    for k, im in enumerate(ims):
        sheet.paste(im, (k % columns * w, k // columns * h))
    sheet.save(out)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--root", required=True)
    a.add_argument("--output", required=True)
    args = a.parse_args()
    root = Path(args.root)
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=False)
    views = root / "action-views-v01"
    closure = root / "closure-views-v02"
    # Every full panel remains 900 x 900 with the frozen orthographic scale.
    names = [
        "open",
        "index_deep",
        "thumb_opposition_3",
        "loose_fist",
        "asymmetric",
        "pinch_candidate",
    ]
    for side in ("right", "left"):
        tile(
            [views / f"{side}_{name}_{v}.png" for name in names for v in ("palm", "back", "side")],
            [f"{side}: {name} / {v}" for name in names for v in ("palm", "back", "side")],
            out / f"{side}_basic_actions.png",
        )
        for finger in ("index", "middle", "ring", "pinky", "thumb"):
            paths = [
                views / f"{side}_{finger}_{stage}_{v}.png"
                for stage in ("small", "medium", "deep")
                for v in ("palm", "back", "side")
            ]
            tile(
                paths,
                [
                    f"{finger} {stage} / {v}"
                    for stage in ("small", "medium", "deep")
                    for v in ("palm", "back", "side")
                ],
                out / f"{side}_{finger}_progression.png",
            )
    tile(
        [
            views / f"{s}_{n}_palm.png"
            for n in ("open", "thumb_opposition_3", "asymmetric")
            for s in ("left", "right")
        ],
        [
            f"{s} / {n}"
            for n in ("open", "thumb_opposition_3", "asymmetric")
            for s in ("left", "right")
        ],
        out / "left_right.png",
        columns=2,
    )
    tile(
        [
            views / "right_fist_candidate_palm.png",
            closure / "right_closed_fist_candidate_palm.png",
            views / "right_fist_candidate_side.png",
            closure / "right_closed_fist_candidate_side.png",
        ],
        [
            "v01: claw-like, invalid local folds",
            "v02: closure, added contact intersections",
            "v01: same side camera",
            "v02: same side camera",
        ],
        out / "fist_setting_comparison.png",
        columns=2,
    )
    hits = json.loads((root / "local-fold-intersections-v01.json").read_text(encoding="utf-8"))[
        "cases"
    ]
    rows = []
    labels = []
    for name in (
        "right_index_PIP_only_65",
        "right_index_PIP_only_85",
        "right_index_PIP_mean_axis_85",
    ):
        path = root / "local-fold-v01" / f"{name}.npz"
        faces = sorted(set(i for pair in hits[name]["all_pairs_face_indices"] for i in pair))
        for variant in ("shaded", "flat", "intersection"):
            dest = out / f"{name}_{variant}.png"
            render(
                path,
                dest,
                "right",
                "side",
                flat=variant == "flat",
                hit_faces=faces if variant == "intersection" else None,
            )
            rows.append(dest)
            labels.append(f"{name.replace('right_', '')} / {variant}")
    tile(rows, labels, out / "isolated_pip_failure.png", columns=3)
    # Fixed screen-space boxes and common 2x nearest-neighbour magnification.
    crop = (260, 220, 650, 600)
    tile(rows, labels, out / "isolated_pip_failure_crop.png", columns=3, crop=crop, zoom=2)
    tile(
        [
            views / f"right_{name}_palm{suffix}.png"
            for name in ("open", "thumb_opposition_3", "thumb_deep")
            for suffix in ("", "_wire")
        ],
        [
            f"{name} / {kind}"
            for name in ("open", "thumb_opposition_3", "thumb_deep")
            for kind in ("surface", "wire / X-ray joints")
        ],
        out / "thumb_base_crop.png",
        columns=2,
        crop=(450, 420, 770, 780),
        zoom=2,
    )
    tile(
        [
            views / f"right_{name}_palm{suffix}.png"
            for name in ("open", "index_deep", "loose_fist")
            for suffix in ("", "_wire")
        ],
        [
            f"{name} / {kind}"
            for name in ("open", "index_deep", "loose_fist")
            for kind in ("surface", "wire / X-ray joints")
        ],
        out / "finger_roots_crop.png",
        columns=2,
        crop=(230, 280, 640, 610),
        zoom=2,
    )
    tile(
        [
            views / "right_fist_candidate_palm.png",
            closure / "right_closed_fist_candidate_palm.png",
            views / "right_fist_candidate_palm_wire.png",
            closure / "right_closed_fist_candidate_palm_wire.png",
        ],
        ["v01 palm", "v02 palm", "v01 wire / X-ray joints", "v02 wire / X-ray joints"],
        out / "fist_contact_crop.png",
        columns=2,
        crop=(230, 250, 710, 610),
        zoom=2,
    )
    # Compact key figure, original panel sizes retained.
    tile(
        [
            views / "right_open_palm.png",
            views / "right_index_deep_side.png",
            views / "right_thumb_opposition_3_palm.png",
            out / "right_index_PIP_only_85_intersection.png",
        ],
        [
            "Native open hand",
            "Single index bend",
            "Thumb opposition candidate",
            "Isolated PIP 85: intersecting faces",
        ],
        out / "key_evidence.png",
        columns=2,
    )
    (out / "crop_contract.json").write_text(
        json.dumps(
            {
                "panel_pixels": 900,
                "all_full_view_scales_identical": True,
                "crop_zoom": 2,
                "resampler": "nearest; no geometric edits",
                "pip_crop": crop,
                "thumb_crop": [450, 420, 770, 780],
                "finger_roots_crop": [230, 280, 640, 610],
                "fist_crop": [230, 250, 710, 610],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(out)


if __name__ == "__main__":
    main()
