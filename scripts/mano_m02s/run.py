"""Fixed protocol runner. Offline only; no API imports or network requests."""

import argparse
import time
from xml.etree import ElementTree as ET

import cv2
import numpy as np
from bootstrap import OUT, ROOT, qt_render, read, save, sha
from PIL import Image, ImageDraw, ImageFont
from refit import decode, fit_closed, local_limits
from smooth_trace import make_svg, topology, transform_command

FONT = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 18)


def board(items, path):
    ims = [(im.convert("RGB"), label) for im, label in items]
    out = Image.new(
        "RGB", (sum(im.width for im, _ in ims), max(im.height for im, _ in ims) + 40), "white"
    )
    draw = ImageDraw.Draw(out)
    x = 0
    for im, label in ims:
        out.paste(im, (x, 40))
        draw.text((x + 5, 9), label, font=FONT, fill="black")
        x += im.width
    out.save(path)


def regions(images, case, output, protocol):
    output.mkdir(parents=True, exist_ok=True)
    for name, box in protocol["regions"][case].items():
        parts = [(Image.open(p).crop(tuple(v * 4 for v in box)), label) for p, label in images]
        board(parts, output / (name + ".png"))


def identity(a, b):
    ns, sl = cv2.connectedComponents(a.astype(np.uint8), 8)
    nc, cl = cv2.connectedComponents(b.astype(np.uint8), 8)
    merges = []
    lost = []
    splits = []
    for j in range(1, nc):
        ids, counts = np.unique(sl[cl == j], return_counts=True)
        ids = ids[(ids > 0) & (counts >= 2)]
        if len(ids) > 1:
            merges.append(ids.tolist())
    for j in range(1, ns):
        ids, counts = np.unique(cl[sl == j], return_counts=True)
        ids = ids[(ids > 0) & (counts >= 2)]
        if not len(ids):
            lost.append(j)
        if len(ids) > 1:
            splits.append(j)
    return {"merges": merges, "lost": lost, "splits": splits}


def topology_gate(a, b):
    x, y = topology(a), topology(b)
    ink = identity(a, b)
    # Include background component identities: catches a moved/disappearing hole
    # even when another new hole keeps the total count unchanged.
    white = identity(~a, ~b)
    okay = (x["components"], x["holes"]) == (y["components"], y["holes"])
    okay = okay and not any(ink.values()) and not any(white.values())
    return {"passed": okay, "before": x, "after": y, "ink_identity": ink, "white_identity": white}


def svg_stats(svg):
    d = " ".join(e.attrib["d"] for e in ET.fromstring(svg).iter() if e.tag.endswith("path"))
    return {
        "subpaths": d.count("M"),
        "cubic_segments": d.count("C"),
        "line_segments": d.count("L"),
        "control_nodes": d.count("M") + d.count("L") + 3 * d.count("C"),
        "bytes": len(svg.encode()),
    }


def baseline(protocol):
    dest = OUT / "baseline"
    dest.mkdir(exist_ok=False)
    for case, files in protocol["inputs"].items():
        d = dest / case
        d.mkdir()
        for name in ("png", "old_svg", "m02_svg"):
            assert sha(ROOT / files[name]["path"]) == files[name]["sha256"]
        Image.open(ROOT / files["png"]["path"]).save(d / "source.png")
        Image.open(d / "source.png").resize((4096, 4096), Image.Resampling.NEAREST).save(
            d / "source-4x.png"
        )
        metrics = {}
        for key in ("old_svg", "m02_svg"):
            s = (ROOT / files[key]["path"]).read_text()
            qt_render(s, d / (key + ".png"))
            qt_render(s, d / (key + "-4x.png"), 4096)
            metrics[key] = svg_stats(s)
        gray = np.asarray(Image.open(d / "source.png").convert("L"))
        metrics["raw_png_topology_threshold_200"] = topology(gray < 200)
        metrics["raw_png_topology_threshold_128"] = topology(gray < 128)
        save(d / "metrics.json", metrics)
        regions(
            [
                (d / "source-4x.png", "PNG pixels 4x"),
                (d / "old_svg-4x.png", "Old polygon: actual 4x"),
                (d / "m02_svg-4x.png", "M02 frozen: actual 4x"),
            ],
            case,
            d / "regions",
            protocol,
        )
        board(
            [
                (Image.open(d / "source.png"), "Fixed actual G01-B PNG"),
                (Image.open(d / "old_svg.png"), "Frozen polygon SVG"),
                (Image.open(d / "m02_svg.png"), "Frozen M02 SVG"),
            ],
            d / "full.png",
        )


def candidate(case, name, config, protocol):
    dest = OUT / name / case
    dest.mkdir(parents=True, exist_ok=False)
    files = protocol["inputs"][case]
    original = (ROOT / files["m02_svg"]["path"]).read_text()
    start = time.perf_counter()
    paths = decode(original)
    limits = local_limits(paths, config["max_move_px"], config["clearance_fraction"])
    cmds = []
    infos = []
    for i, ((p, command), limit) in enumerate(zip(paths, limits, strict=True)):
        fit, info = fit_closed(p, limit)
        info["contour_index"] = i
        info["micro_region"] = abs(cv2.contourArea(p.astype(np.float32))) < 8
        info["fallback_to_original_contour"] = fit is None
        info["fallback_reason"] = "sampled self-crossing or movement bound" if fit is None else None
        cmds.append(transform_command(fit or command, 0.5))
        infos.append(info)
    fit_time = time.perf_counter() - start
    meta = {
        "experiment": "M02-S-v01",
        "variant": name,
        "publication_ready": False,
        "source_png_sha256": files["png"]["sha256"],
        "m02_svg_sha256": files["m02_svg"]["sha256"],
        "protocol_sha256": sha(ROOT / "scripts/mano_m02s/protocol.json"),
        "config": config,
        "no_deletion": True,
        "no_API": True,
        "fallback_contours": [
            i["contour_index"] for i in infos if i["fallback_to_original_contour"]
        ],
    }
    svg = make_svg(" ".join(cmds), meta)
    (dest / "candidate.svg").write_text(svg, encoding="utf-8")
    qt_render(svg, dest / "candidate.png")
    qt_render(svg, dest / "candidate-4x.png", 4096)
    a = np.asarray(Image.open(OUT / "baseline" / case / "m02_svg.png").convert("L")) < 200
    b = np.asarray(Image.open(dest / "candidate.png").convert("L")) < 200
    gate = topology_gate(a, b)
    info = {
        **meta,
        "fit_seconds": fit_time,
        "total_seconds": time.perf_counter() - start,
        "stats": svg_stats(svg),
        "contours": infos,
        "topology_gate": gate,
        "status": "candidate_pending_visual_review"
        if gate["passed"]
        else "rejected_structure_loss",
    }
    save(dest / "manifest.json", info)
    if not gate["passed"]:
        save(dest / "rejection.json", {"reason": "component/hole identity changed", "gate": gate})
    regions(
        [
            (OUT / "baseline" / case / "source-4x.png", "PNG pixels 4x"),
            (OUT / "baseline" / case / "old_svg-4x.png", "Old SVG: actual 4x"),
            (OUT / "baseline" / case / "m02_svg-4x.png", "M02: actual 4x"),
            (dest / "candidate-4x.png", name + ": actual 4x"),
        ],
        case,
        dest / "regions",
        protocol,
    )
    board(
        [
            (Image.open(OUT / "baseline" / case / "source.png"), "Original PNG"),
            (Image.open(OUT / "baseline" / case / "m02_svg.png"), "M02 frozen"),
            (Image.open(dest / "candidate.png"), name + " candidate"),
        ],
        dest / "full.png",
    )
    print(
        case,
        name,
        info["status"],
        info["stats"],
        "fallbacks",
        len(meta["fallback_contours"]),
        "seconds",
        info["total_seconds"],
        flush=True,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["baseline", "candidates"])
    args = ap.parse_args()
    protocol = read(ROOT / "scripts/mano_m02s/protocol.json")
    if args.action == "baseline":
        baseline(protocol)
    else:
        for name, config in protocol["candidates"].items():
            for case in protocol["inputs"]:
                candidate(case, name, config, protocol)


if __name__ == "__main__":
    main()
