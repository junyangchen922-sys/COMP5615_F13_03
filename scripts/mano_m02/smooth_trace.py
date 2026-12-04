"""Bounded smooth ink tracing from saved/generated PNG; no image-model calls."""

import argparse
import json
import shutil
import time
from xml.etree import ElementTree as ET

import cv2
import numpy as np
from common import OUT, ROOT, fresh, load_image, qt_render, read, save, sha
from curves import dense_line, fit, polycommand
from PIL import Image
from scipy.ndimage import map_coordinates

from scripts.g01b.common import square
from scripts.g01b.trace import binary_ink, inspect_svg, vector_paths


def topology(mask):
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    cc, h = cv2.findContours(mask.astype(np.uint8), cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    holes = 0
    if h is not None:
        for r in h[0]:
            depth = 0
            parent = r[3]
            while parent >= 0:
                depth += 1
                parent = h[0][parent][3]
            holes += depth % 2
    return {
        "components": n - 1,
        "holes": int(holes),
        "component_areas": sorted(st[1:, cv2.CC_STAT_AREA].tolist()),
    }


def make_svg(command, meta):
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    r = ET.Element(
        "{http://www.w3.org/2000/svg}svg",
        {"viewBox": "0 0 512 512", "role": "img", "aria-labelledby": "title desc"},
    )
    ET.SubElement(r, "title", {"id": "title"}).text = "Experimental smooth vector hand illustration"
    ET.SubElement(
        r, "desc", {"id": "desc"}
    ).text = "Filled cubic ink boundaries; gesture and anatomy require human review."
    ET.SubElement(r, "metadata").text = json.dumps(meta, sort_keys=True)
    ET.SubElement(r, "path", {"d": command, "fill": "currentColor", "fill-rule": "evenodd"})
    s = ET.tostring(r, encoding="unicode")
    inspect_svg(s)
    return s


def transform_command(cmd, scale):
    # Numeric coordinates only in M/L/C/Z commands emitted by curves.py.
    import re

    return re.sub(r"-?\d+(?:\.\d+)?", lambda m: f"{float(m.group()) * scale:.5f}", cmd)


def trace(image, dest, config, provenance):
    dest = fresh(dest)
    start = time.perf_counter()
    im, transform = square(load_image(image), 1024)
    im.save(dest / "input.png")
    mask, stats = binary_ink(im, config["threshold"], config["min_component_pixels"])
    original_topo = topology(mask)
    if not 0.0001 < mask.mean() < 0.35:
        save(
            dest / "rejection.json",
            {"reason": "blank or overly dense ink", "publication_ready": False},
        )
        raise ValueError("not plausible sparse ink")
    meta = {
        "experiment": "M02-smooth-trace-v04",
        "publication_ready": False,
        "source_png_sha256": sha(image),
        "config": config,
        "provenance": provenance,
        "normalization": transform,
        "representation": (
            "filled ink cubic outlines with evenodd holes; variable stroke widths retained"
        ),
        "no_3d_mask_used": True,
    }
    old, oldinfo = vector_paths(mask, 0.3, 512)
    oldsvg = make_svg(old, {**meta, "variant": "frozen-G01B-polygon-control"})
    (dest / "old.svg").write_text(oldsvg, encoding="utf-8")
    qt_render(oldsvg, dest / "old.png")
    # Estimate an isophote from antialiased grayscale instead of tracing binary stair steps.
    # Fourfold interpolation is an estimate of the existing signal, not recovered detail.
    gray = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2GRAY)
    factor = config["isoline_sampling"]
    up = cv2.resize(
        gray.astype(np.float32), None, fx=factor, fy=factor, interpolation=cv2.INTER_LINEAR
    )
    support = cv2.resize(mask, None, fx=factor, fy=factor, interpolation=cv2.INTER_NEAREST)
    expanded = (up < config["threshold"]).astype(np.uint8)
    # Remove the same isolated components as the old control without dilating/bridging gaps.
    removed = (gray < config["threshold"]) & (mask == 0)
    expanded[
        cv2.resize(
            removed.astype(np.uint8), None, fx=factor, fy=factor, interpolation=cv2.INTER_NEAREST
        )
        > 0
    ] = 0
    boundary_fallback = False
    # Preserve binary contour identities; estimate each existing boundary locally.
    # This avoids a global switch to stair steps when interpolation loses one tiny hole.
    cc, h = cv2.findContours(support, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    source = []
    small = []
    estimation = []
    for c in cc:
        p = (c.reshape(-1, 2) + 0.5) / factor
        if len(p) < 3:
            continue
        tiny = abs(cv2.contourArea(c)) / (factor * factor) < 8
        if tiny:
            source.append(p)
            small.append(True)
            estimation.append({"tiny_protected": True})
            continue
        p = dense_line(np.vstack([p, p[0]]), 0.9)[:-1]
        tangent = np.roll(p, -2, axis=0) - np.roll(p, 2, axis=0)
        normal = np.column_stack([-tangent[:, 1], tangent[:, 0]])
        normal /= np.maximum(np.linalg.norm(normal, axis=1)[:, None], 1e-9)
        offsets = np.linspace(-0.75, 0.75, 31)
        probes = p[:, None, :] + normal[:, None, :] * offsets[None, :, None] - 0.5
        values = map_coordinates(
            gray.astype(float),
            [probes[:, :, 1].ravel(), probes[:, :, 0].ravel()],
            order=1,
            mode="nearest",
        ).reshape(len(p), -1) - config.get("boundary_level", 128)
        crossings = values[:, :-1] * values[:, 1:] <= 0
        loc = offsets[:-1][None, :] - values[:, :-1] / np.where(
            abs(np.diff(values, axis=1)) < 1e-12, 1e-12, np.diff(values, axis=1)
        ) * (offsets[1] - offsets[0])
        score = np.where(crossings, abs(loc), np.inf)
        ix = score.argmin(1)
        ok = np.isfinite(score[np.arange(len(p)), ix])
        move = np.where(ok, loc[np.arange(len(p)), ix], 0)
        p = p + normal * move[:, None]
        source.append(p)
        small.append(False)
        estimation.append(
            {
                "isophote_points": int(ok.sum()),
                "points": len(p),
                "max_adjustment_px": float(abs(move).max()),
            }
        )
    attempts = []
    accepted = None
    for si, sigma in enumerate(
        [config["smoothing_rms_pixels"], config["smoothing_rms_pixels"] * 0.5, 0]
    ):
        paths = []
        infos = []
        for p, tiny in zip(source, small, strict=True):
            if tiny:
                cmd = polycommand(p, True)
                info = {
                    "fallback": True,
                    "reason": "tiny hole/component retained without smoothing",
                    "segments": len(p),
                    "max_sampled_error": 0.0,
                }
            else:
                cmd, info, _ = fit(
                    p, closed=True, error=config["boundary_error_pixels"], sigma=sigma
                )
            paths.append(transform_command(cmd, 0.5))
            infos.append(info)
        svg = make_svg(
            " ".join(paths),
            {**meta, "boundary_estimation_fallback": boundary_fallback, "smoothing_sigma": sigma},
        )
        qt_render(svg, dest / f"candidate-{si}.png")
        cand = (
            np.asarray(Image.open(dest / f"candidate-{si}.png").convert("L")) < config["threshold"]
        )
        top = topology(cand)
        top_pass = (top["components"], top["holes"]) == (
            original_topo["components"],
            original_topo["holes"],
        )
        # An identical component count alone is insufficient; forbid merged input identities.
        ns, sl, _, _ = cv2.connectedComponentsWithStats(mask, 8)
        nc, cl, _, _ = cv2.connectedComponentsWithStats(cand.astype(np.uint8), 8)
        merges = []
        lost = []
        for k in range(1, nc):
            ids, counts = np.unique(sl[cl == k], return_counts=True)
            ids = ids[(ids > 0) & (counts >= 3)]
            if len(ids) > 1:
                merges.append(ids.tolist())
        for k in range(1, ns):
            if not np.any(cand[sl == k]):
                lost.append(k)
        attempts.append(
            {
                "sigma": sigma,
                "topology": top,
                "topology_pass": top_pass,
                "merged_component_ids": merges,
                "lost_components": lost,
                "curve_fallback_count": sum(i["fallback"] for i in infos),
            }
        )
        (dest / f"candidate-{si}.svg").write_text(svg, encoding="utf-8")
        if top_pass and not merges and not lost:
            accepted = (svg, infos, cand, si)
            break
    if accepted is None:
        save(
            dest / "rejection.json",
            {
                **meta,
                "reason": "smooth candidate did not preserve component/hole/identity topology",
                "attempts": attempts,
                "old_svg_is_control_not_success": True,
            },
        )
        print("rejected", dest, flush=True)
        return
    svg, infos, cand, si = accepted
    (dest / "final.svg").write_text(svg, encoding="utf-8")
    shutil.copyfile(dest / f"candidate-{si}.png", dest / "final.png")
    qt_render(svg, dest / "final-4x.png", size=4096)
    qt_render(oldsvg, dest / "old-4x.png", size=4096)
    result = {
        **meta,
        "status": "vectorized_manual_review_pending",
        "topology_source": original_topo,
        "attempts": attempts,
        "boundary_estimation_fallback": boundary_fallback,
        "local_isophote_estimation": estimation,
        "fit_diagnostics": infos,
        "old_polygon": oldinfo,
        "curve_count": len(source),
        "path_cubic_segments": sum(i["segments"] for i in infos),
        "pixel_ink_iou": float(
            (mask.astype(bool) & cand).sum() / max(1, (mask.astype(bool) | cand).sum())
        ),
        "seconds": time.perf_counter() - start,
        "svg_bytes": (dest / "final.svg").stat().st_size,
        "svg_sha256": sha(dest / "final.svg"),
        "self_intersection_gate": "sampled proper self-crossings per path; not a continuous proof",
        "anatomy_validated": False,
    }
    save(dest / "manifest.json", result)
    print(
        dest.name,
        "seconds",
        result["seconds"],
        "fallbacks",
        sum(i["fallback"] for i in infos),
        "topology",
        original_topo["components"],
        original_topo["holes"],
        flush=True,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image")
    ap.add_argument("--output")
    a = ap.parse_args()
    config = read(ROOT / "scripts/mano_m02/trace-v04.json")
    if a.image:
        trace(
            a.image,
            a.output,
            config,
            {"source": "explicit saved PNG; see request manifest for generation provenance"},
        )
    else:
        out = fresh(OUT / "offline-trace-v04")
        for case in ["E_05", "F_05"]:
            trace(
                ROOT / "output/g01b/deliverables" / case / "candidate.png",
                out / case,
                config,
                {"source": "actual historical G01-B PNG, not an M02 generation", "case": case},
            )


if __name__ == "__main__":
    main()
