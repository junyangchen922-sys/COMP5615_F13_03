"""Build evidence boards from actual immutable inputs, without generating or retracing."""

import json
import shutil

import cv2
import numpy as np
from common import OUT, ROOT, read, save, sha
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree

from scripts.g01b.common import qt_render


def board(items, dest):
    images = [Image.open(p).convert("RGB") for p, label in items]
    w = sum(im.width for im in images)
    h = max(im.height for im in images) + 42
    out = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(out)
    x = 0
    for im, (_, label) in zip(images, items, strict=True):
        out.paste(im, (x, 42))
        draw.text((x + 4, 8), label, fill="black")
        x += im.width
    out.save(dest)


def crop(file, box, dest, factor=4):
    im = Image.open(file)
    r = im.width / 1024
    im.crop(tuple(round(v * r) for v in box)).resize(
        ((box[2] - box[0]) * factor, (box[3] - box[1]) * factor), Image.Resampling.LANCZOS
    ).save(dest)


def main():
    out = OUT / "review"
    out.mkdir(exist_ok=False)
    prep = ROOT / "output/mano-m02r/prepared-2048"
    original = ROOT / "output/mano-m02r/comparison/actual-original-2048.png"
    entries = {
        "photo": prep / "photo.png",
        "shaded": prep / "shaded.png",
        "structure": prep / "structure.png",
        "PNG2048": original,
    }
    svgpaths = {
        "SVG-M02": ROOT / "output/mano-m02r/comparison/vector-2048/final.svg",
        "SVG-RV-B": ROOT / "output/mano-m02rv/RV-B/candidate-0.svg",
    }
    for n, f in svgpaths.items():
        for size in [1024, 2048, 4096]:
            qt_render(f.read_text(encoding="utf8"), out / f"{n}-{size}.png", size)
        entries[n] = out / f"{n}-1024.png"
    labels = {
        "photo": "Source photo (different framing)",
        "shaded": "ACTUAL Hands Rigged reference",
        "structure": "ACTUAL structure reference",
        "PNG2048": "Qwen original2048 (shown1024)",
        "SVG-M02": "M02 frozen SVG",
        "SVG-RV-B": "RV-B native SVG (not accepted)",
    }
    full = []
    local = []
    rootbox = [520, 443, 620, 620]
    for n, f in entries.items():
        im = Image.open(f).convert("RGB").resize((1024, 1024), Image.Resampling.LANCZOS)
        fullpath = out / (n + "-full.png")
        im.save(fullpath)
        annotated = im.copy()
        d = ImageDraw.Draw(annotated)
        box = [390, 420, 635, 730] if n == "photo" else rootbox
        d.rectangle(box, outline="#d63934", width=3)
        d.text((box[0], box[1] - 18), "OPEN-HAND THUMB", fill="#d63934")
        annotated.save(out / (n + "-identity.png"))
        display = annotated.resize((512, 512), Image.Resampling.LANCZOS)
        display.save(out / (n + "-board.png"))
        full.append((out / (n + "-board.png"), labels[n]))
        source = out / f"{n}-4096.png" if n in svgpaths else f
        loc = out / (n + "-thumb.png")
        if n == "photo":
            # Different crop and scale explicitly marked; no alignment or anatomical measurement.
            Image.open(f).crop(box).resize((400, 708), Image.Resampling.LANCZOS).save(loc)
        else:
            crop(source, rootbox, loc)
        local.append((loc, n + (" independent crop" if n == "photo" else " same crop / scale")))
    board(full, out / "five-stage-full.png")
    board(local, out / "five-stage-thumb.png")
    # Same-mesh display-only controls; output original outer/structure, do not add lines.
    shaded = prep / "shaded.png"
    outline = ROOT / "output/line-readability/outline.png"
    structure = prep / "structure.png"
    display = []
    for n, f in [
        ("shaded", shaded),
        ("outer", outline),
        ("structure", structure),
        ("thumb-part", OUT / "controlled/baseline/parts.png"),
        ("joints", OUT / "controlled/baseline/thumb-joints.png"),
    ]:
        dest = out / (n + "-display-thumb.png")
        crop(f, rootbox, dest)
        display.append((dest, n))
    board(display, out / "display-control.png")
    for group, names in [
        ("camera", ["camera-10", "baseline", "camera+10"]),
        ("thumb", ["thumb-8", "baseline", "thumb+8"]),
    ]:
        full = []
        local = []
        for name in names:
            f = OUT / "controlled" / name / "shaded.png"
            full.append((f, name))
            dest = out / (name + "-crop.png")
            crop(f, rootbox, dest)
            local.append((dest, name))
        board(full, out / (group + "-full.png"))
        board(local, out / (group + "-local.png"))
    # Frozen MANO AH2 references, separate framing and pose, never a matched cross-model test.
    mano = ROOT / "output/mano-m02/references-v02/open"
    mm = read(mano / "prepared.json")
    frozen = ROOT / "output/mano-m02/frozen-v01/open/manifest.json"
    assert sha(frozen) == mm["frozen_pose_manifest_sha256"]
    for n, r in mm["files"].items():
        assert sha(mano / n) == r["sha256"]
    fm = read(frozen)
    assert fm["betas"] == [0.0] * 10
    source = ROOT / "output/mano-m01ah/real-v01/E_05/01_left/left_AH2.npz"
    assert sha(source) == fm["input_sha256"]
    items = []
    for n in ["photo", "shaded", "structure"]:
        f = mano / (n + ".png")
        dest = out / ("MANO-" + n + ".png")
        shutil.copyfile(f, dest)
        items.append((dest, "MANO AH2 " + n + " / DIFFERENT framing"))
    board(items, out / "MANO-preparation-only.png")
    save(
        out / "MANO-reference.json",
        {
            "source": str(source),
            "source_sha256": sha(source),
            "MANO_asset_sha256": fm["MANO_RIGHT_sha256"],
            "betas": fm["betas"],
            "projection": fm["interpolation"],
            "prepared_sha256": sha(mano / "prepared.json"),
            "note": "Existing full HaMeR AH2 pose, not B1 rejected optimization. Single hand, crop and perspective differ from original paired Hands Rigged reference. Not generated.",
        },
    )
    # Local PNG->SVG displacement; rough raster metrics only, no semantic identity assignment.
    png = np.asarray(Image.open(original).convert("L"))
    box = [v * 2 for v in rootbox]
    a = png[box[1] : box[3], box[0] : box[2]]
    stats = {}
    for n in svgpaths:
        b = np.asarray(Image.open(out / f"{n}-2048.png").convert("L"))[
            box[1] : box[3], box[0] : box[2]
        ]

        def edges(x):
            return np.column_stack(np.where(cv2.Canny(x, 100, 200) > 0))

        x, y = edges(a), edges(b)
        ds = np.r_[cKDTree(x).query(y)[0], cKDTree(y).query(x)[0]]
        stats[n] = {
            "symmetric_Canny_edge_distance_native_px": {
                "median": float(np.median(ds)),
                "p95": float(np.percentile(ds, 95)),
                "max": float(ds.max()),
            },
            "note": "Crop contains thumb plus adjacent lines; edge sampling is not anatomical correspondence",
        }
    source_image = np.asarray(Image.open(prep / "shaded.png").convert("RGB"))
    replay = np.asarray(Image.open(OUT / "controlled/baseline/shaded.png").convert("RGB"))
    stats["shaded_replay"] = {
        "pixels_equal": bool(np.array_equal(source_image, replay)),
        "max_channel_difference": int(np.abs(source_image.astype(int) - replay.astype(int)).max()),
    }
    old = read(ROOT / "output/line-readability/manifest.json")
    stats["left_thumb_structure_chains"] = [x for x in old["chains"] if "left:thumb" in x["pair"]]
    statefile = (
        ROOT
        / "output/mano-m02r/requests/a14fe48f94d4508dfd39673a842f413319c1ea710601070ddd50e338344b484f/state.json"
    )
    state = read(statefile)
    assert (
        sha(prep / "prepared.json") == state["prepared_sha256"]
        and sha(prep / "config.json") == state["config_sha256"]
    )
    stats["request"] = {
        k: state[k]
        for k in [
            "status",
            "request_id",
            "fingerprint",
            "model_requested",
            "model_returned",
            "region",
            "usage",
            "post_attempts",
        ]
    }
    stats["request"]["state_sha256"] = sha(statefile)
    stats["rois"] = {
        "normalized1024_model_and_output": rootbox,
        "photo_independent": [390, 420, 635, 730],
        "note": "Expanded root evaluation crop includes CMC below initial preview; diagnostic only, no algorithm changes.",
    }
    save(out / "evidence.json", stats)
    paths = [
        "five-stage-full.png",
        "five-stage-thumb.png",
        "display-control.png",
        "camera-local.png",
        "camera-full.png",
        "thumb-local.png",
        "thumb-full.png",
        "MANO-preparation-only.png",
    ]
    html = '<!doctype html><meta charset="utf-8"><style>body{font-family:Segoe UI;margin:24px}img{max-width:none}</style><h1>M03-T / Offline source and thumb diagnosis</h1><p>Photo crops are NOT registered. Shared model/structure crops use the same camera. All variants diagnostic only; no API calls.</p>'
    for p in paths:
        html += f'<h2>{p}</h2><a href="{p}"><img src="{p}"></a>'
    (out / "index.html").write_text(html, encoding="utf8")
    print(
        json.dumps(
            {k: v for k, v in stats.items() if k in ["SVG-M02", "SVG-RV-B", "shaded_replay"]},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
