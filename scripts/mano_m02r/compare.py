"""Offline frozen-trace replay and post-call comparison, never model invocation."""

import argparse
import shutil
from xml.etree import ElementTree as ET

import numpy as np
from bootstrap import OUT, ROOT, read, save, sha
from experiment import LEDGER, contract
from PIL import Image, ImageDraw, ImageFont
from smooth_trace import topology, trace

from scripts.g01b.review import browser_check

FONT = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 20)


def board(items, dest):
    images = [(Image.open(p).convert("RGB"), label) for p, label in items]
    im = Image.new(
        "RGB", (sum(a.width for a, _ in images), max(a.height for a, _ in images) + 44), "white"
    )
    draw = ImageDraw.Draw(im)
    x = 0
    for a, label in images:
        im.paste(a, (x, 44))
        draw.text((x + 6, 10), label, font=FONT, fill="black")
        x += a.width
    im.save(dest)


def pixels(path):
    with Image.open(path) as im:
        im.load()
        return {
            "format": im.format,
            "size": list(im.size),
            "sha256": sha(path),
            "bytes": path.stat().st_size,
        }


def offline():
    contract()
    p = read(ROOT / "scripts/mano_m02r/protocol.json")
    dest = OUT / "historical"
    dest.mkdir(exist_ok=False)
    source = ROOT / p["historical_png"]
    shutil.copyfile(source, dest / "original-1024.png")
    trace(
        source,
        dest / "vector",
        read(ROOT / p["trace_config"]),
        {
            "experiment": "M02-R historical replay",
            "origin": "existing real G01-B PNG; no new request",
        },
    )

    def path_data(path):
        return [e.attrib for e in ET.parse(path).getroot().iter() if e.tag.endswith("path")]

    same = path_data(dest / "vector/final.svg") == path_data(
        ROOT / "output/mano-m02/offline-trace-v04/E_05/final.svg"
    )
    check = browser_check(dest / "vector/final.svg", dest / "browser")
    save(
        dest / "replay.json",
        {
            "original": pixels(source),
            "same_paths_as_frozen_M02": same,
            "browser": check,
            "trace_norm": "square 1024, Lanczos; frozen M02 v04",
            "new_generation": False,
        },
    )
    Image.open(source).resize((4096, 4096), Image.Resampling.NEAREST).save(dest / "pixels-4x.png")
    d = dest / "regions"
    d.mkdir()
    for name, box in p["regions"].items():
        for file, src in [("png", dest / "pixels-4x.png"), ("svg", dest / "vector/final-4x.png")]:
            Image.open(src).crop(tuple(v * 4 for v in box)).save(d / (name + "-" + file + ".png"))
        board(
            [(d / (name + "-png.png"), "PNG pixels"), (d / (name + "-svg.png"), "Frozen SVG")],
            d / (name + ".png"),
        )
    print("Historical replay, exact vector paths equal:", same)
    assert same


def evaluate():
    contract()
    states = [(f.parent, read(f)) for f in LEDGER.glob("*/state.json")]
    if len(states) != 1:
        raise ValueError("Need exactly one real request record; no candidate fabricated")
    target, state = states[0]
    if state["status"] != "downloaded":
        raise ValueError("No successful validated download; inspect raw-size evidence and status")
    record = state["generated_images"][0]
    new = target / record["file"]
    if sha(new) != record["sha256"]:
        raise ValueError("Actual download hash mismatch")
    facts = pixels(new)
    if facts["format"] != "PNG" or facts["size"] != [2048, 2048]:
        save(
            OUT / "size-failure.json",
            {"actual": facts, "requested": [2048, 2048], "no_local_upscale": True},
        )
        raise ValueError("2048 output not effective; no replacement rendering")
    dest = OUT / "comparison"
    dest.mkdir(exist_ok=False)
    p = read(ROOT / "scripts/mano_m02r/protocol.json")
    old = ROOT / p["historical_png"]
    shutil.copyfile(old, dest / "historical-original-1024.png")
    shutil.copyfile(new, dest / "actual-original-2048.png")
    Image.open(new).resize((1024, 1024), Image.Resampling.LANCZOS).save(
        dest / "2048-downsample-Lanczos.png"
    )
    trace(
        new,
        dest / "vector-2048",
        read(ROOT / p["trace_config"]),
        {
            "experiment": "M02-R actual native-dimension API output",
            "request_id": state["request_id"],
            "source_png_sha256": facts["sha256"],
            "normalization_limit": "Frozen M02 downsamples to 1024 before fitting",
        },
    )
    if not (dest / "vector-2048/final.svg").is_file():
        save(
            dest / "vector-failure.json",
            {
                "actual_png": facts,
                "publication_ready": False,
                "reason": "Frozen tracer rejected; retain PNG and rejection diagnostics",
                "no_substitute_svg": True,
            },
        )
        print("Actual PNG retained; frozen vectorizer rejected, no SVG substitute")
        return
    check = browser_check(dest / "vector-2048/final.svg", dest / "browser")
    Image.open(old).resize((4096, 4096), Image.Resampling.NEAREST).save(
        dest / "historical-spatial-4x.png"
    )
    Image.open(new).resize((4096, 4096), Image.Resampling.NEAREST).save(dest / "new-spatial-4x.png")
    # This board compares the same display canvas; original native files are separate.
    board(
        [
            (dest / "historical-original-1024.png", "Historical 1024"),
            (dest / "2048-downsample-Lanczos.png", "Actual 2048 shown at 1024 (Lanczos)"),
            (dest / "vector-2048/final.png", "Frozen trace SVG"),
        ],
        dest / "same-display.png",
    )
    folder = dest / "regions"
    folder.mkdir()
    for name, box in p["regions"].items():
        items = []
        for key, file in [
            ("oldPNG", dest / "historical-spatial-4x.png"),
            ("newPNG", dest / "new-spatial-4x.png"),
            ("oldSVG", OUT / "historical/vector/final-4x.png"),
            ("newSVG", dest / "vector-2048/final-4x.png"),
        ]:
            path = folder / (name + "-" + key + ".png")
            Image.open(file).crop(tuple(v * 4 for v in box)).save(path)
            items.append((path, key))
        board(items, folder / (name + "-spatial4x.png"))
        # Clearly different physical footprints at true one-image-pixel per output pixel.
        for key, file, factor in [("1024", old, 1), ("2048", new, 2)]:
            Image.open(file).crop(tuple(v * factor for v in box)).save(
                folder / (name + "-native-" + key + ".png")
            )
    # No registration or 3D mask clipping. Content differences require human review.
    masks = {}
    for name, file in [
        ("historical", old),
        ("new_downsample", dest / "2048-downsample-Lanczos.png"),
    ]:
        a = np.asarray(Image.open(file).convert("L")) < 200
        ys, xs = np.where(a)
        masks[name] = {
            "topology": topology(a),
            "ink_bbox_1024": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
            if len(xs)
            else None,
        }
    save(
        dest / "manifest.json",
        {
            "publication_ready": False,
            "actual_png": facts,
            "native_output_dimensions": True,
            "historical_png": pixels(old),
            "request_count": 1,
            "request_id": state["request_id"],
            "model_requested": state.get("model_requested"),
            "model_returned": state.get("model_returned"),
            "usage": state.get("usage"),
            "generation_seconds": state.get("generation_seconds"),
            "download_seconds": state.get("download_seconds"),
            "billing_queried": False,
            "same_display_resampling": "2048 to1024 PIL Lanczos; native files untouched",
            "spatial_crop": "4096 canvas, oldPNG nearest x4/newPNG nearest x2; SVG actual render",
            "alignment": "fixed normalized regions; semantic correspondence not guaranteed",
            "masks": masks,
            "browser": check,
            "gesture_and_visual_review": "pending, not automatically accepted",
        },
    )
    print("Actual native PNG and SVG prepared for visual review:", dest)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["offline", "evaluate"])
    args = ap.parse_args()
    if args.action == "offline":
        offline()
    else:
        evaluate()


if __name__ == "__main__":
    main()
