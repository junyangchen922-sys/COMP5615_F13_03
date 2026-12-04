"""Deterministic black-ink outline tracing, not embedded raster or semantic proof."""

import json
import time
from pathlib import Path
from xml.etree import ElementTree as ET

import cv2
import numpy as np
from PIL import Image

from .common import ROUTE, load_image, qt_render, read, sha, square, write_json


def binary_ink(image, threshold, min_component):
    rgb = np.asarray(image)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    mask = (gray < threshold).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    removed = []
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] < min_component:
            mask[labels == i] = 0
            removed.append(int(stats[i, cv2.CC_STAT_AREA]))
    return mask, {
        "removed_component_areas": removed,
        "original_components": n - 1,
        "gray_fraction": float(np.mean((gray > 40) & (gray < 220))),
        "color_fraction": float(np.mean(np.ptp(rgb.astype(int), axis=2) > 25)),
    }


def vector_paths(mask, epsilon_px, viewbox):
    # Upsampling before boundary extraction limits half-pixel erosion of thin ink.
    factor = 4
    expanded = cv2.resize(mask, None, fx=factor, fy=factor, interpolation=cv2.INTER_NEAREST)
    contours, hierarchy = cv2.findContours(expanded, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    scale = viewbox / mask.shape[1] / factor
    paths = []
    points = 0
    for contour in contours:
        curve = cv2.approxPolyDP(contour, epsilon_px * factor, True).reshape(-1, 2)
        if len(curve) < 3:
            continue
        xy = (curve.astype(float) + 0.5) * scale
        paths.append("M " + " L ".join(f"{x:.4f},{y:.4f}" for x, y in xy) + " Z")
        points += len(curve)
    return " ".join(paths), {
        "contours": len(paths),
        "vertices": points,
        "method": (
            "OpenCV binary ink contours, 4x boundary sampling, closed polygons, evenodd holes"
        ),
        "representation": (
            "filled ink outlines; not anatomical layers or editable centreline strokes"
        ),
        "morphology": "none; no gap bridging",
        "epsilon_px": epsilon_px,
    }


def inspect_svg(svg):
    root = ET.fromstring(svg)
    forbidden = {"image", "script", "foreignObject", "use", "clipPath", "filter"}
    names = {e.tag.split("}")[-1] for e in root.iter()}
    if (
        names & forbidden
        or "data:image" in svg
        or "http://" in svg.replace("http://www.w3.org/2000/svg", "")
    ):
        raise ValueError("Forbidden embedded or active SVG content")
    if root.attrib.get("viewBox") != "0 0 512 512" or "currentColor" not in svg:
        raise ValueError("SVG canvas/currentColor contract failed")
    for e in root.iter():
        if any(k.startswith("on") or k.split("}")[-1] == "href" for k in e.attrib):
            raise ValueError("SVG external/event content is forbidden")
    metadata = next(e for e in root if e.tag.endswith("metadata"))
    if json.loads(metadata.text)["publication_ready"] is not False:
        raise ValueError("Experiment cannot be publication ready")
    return {
        "real_vector_paths": "path" in names,
        "embedded_raster": False,
        "currentColor": True,
        "publication_ready": False,
    }


def trace_image(image_path, dest, config, provenance):
    dest = Path(dest)
    if dest.exists():
        raise FileExistsError("Trace output exists; use a new directory")
    dest.mkdir(parents=True)
    start = time.perf_counter()
    image, transform = square(load_image(image_path), 1024)
    image.save(dest / "input.png")
    mask, stats = binary_ink(image, config["threshold"], config["min_component_pixels"])
    coverage = float(mask.mean())
    if not 0.0001 < coverage < 0.35:
        write_json(
            dest / "rejection.json",
            {"reason": "not plausible sparse black line art", "ink_fraction": coverage},
        )
        raise ValueError("Blank or overly dense candidate; no success claim")
    path, detail = vector_paths(mask, config["epsilon_px"], config["viewbox"])
    meta = {
        "route": ROUTE,
        "trace_implementation_sha256": sha(Path(__file__)),
        "publication_ready": False,
        "source_png_sha256": sha(image_path),
        "trace_config": config,
        "normalization": transform,
        "provenance": provenance,
        "language": provenance.get("language", "unspecified"),
        "letter": provenance.get("letter"),
        "hand": "both",
        "variant": "experimental-raster-trace",
        "licence_spdx": "NOASSERTION",
        "consultant_signoff": "pending",
        "pipeline_version": ROUTE,
        "pose_dataset_version": provenance.get("prepared_sha256"),
        "manual_review_required": [
            "finger count",
            "gesture meaning",
            "left/right identity",
            "contact and occlusion",
            "palm/back cues",
            "source rights",
        ],
    }
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    root = ET.Element(
        "{http://www.w3.org/2000/svg}svg",
        {"viewBox": "0 0 512 512", "role": "img", "aria-labelledby": "title desc"},
    )
    ET.SubElement(root, "title", {"id": "title"}).text = "Experimental hand line illustration"
    ET.SubElement(
        root, "desc", {"id": "desc"}
    ).text = (
        "Review-only vector tracing. Gesture, hand anatomy and contact require human validation."
    )
    ET.SubElement(root, "metadata").text = json.dumps(meta, sort_keys=True)
    ET.SubElement(root, "path", {"d": path, "fill": "currentColor", "fill-rule": "evenodd"})
    svg = ET.tostring(root, encoding="unicode")
    checks = inspect_svg(svg)
    (dest / "final.svg").write_text(svg, encoding="utf8")
    qt_render(svg, dest / "qt.png")
    rendered = np.asarray(Image.open(dest / "qt.png").convert("L")) < config["threshold"]
    source_mask = mask.astype(bool)
    union = np.count_nonzero(source_mask | rendered)
    iou = float(np.count_nonzero(source_mask & rendered) / max(union, 1))
    Image.fromarray(np.where(source_mask, 0, 255).astype(np.uint8)).save(dest / "threshold.png")
    mismatch = np.full((*mask.shape, 3), 255, np.uint8)
    mismatch[source_mask & rendered] = [70, 70, 70]
    mismatch[source_mask & ~rendered] = [220, 40, 40]
    mismatch[~source_mask & rendered] = [30, 100, 220]
    Image.fromarray(mismatch).save(dest / "trace-difference.png")
    result = {
        **meta,
        "status": "vectorized_manual_review_pending",
        "trace": detail,
        "raster_checks": stats,
        "ink_fraction": coverage,
        "qt_source_ink_iou": iou,
        "technical_similarity_warning": iou < 0.95,
        "anatomy_automatically_validated": False,
        "checks": checks,
        "seconds": time.perf_counter() - start,
        "svg_sha256": sha(dest / "final.svg"),
        "svg_bytes": (dest / "final.svg").stat().st_size,
    }
    write_json(dest / "manifest.json", result)
    return result


def trace_download(target, dest):
    target = Path(target)
    state = read(target / "state.json")
    if state["status"] != "downloaded":
        raise ValueError("A successfully downloaded API image is required")
    row = state["generated_images"][0]
    image = target / row["file"]
    if sha(image) != row["sha256"]:
        raise ValueError("Generated PNG hash changed")
    prepared = Path(state["prepared_directory"])
    if sha(prepared / "prepared.json") != state["prepared_sha256"]:
        raise ValueError("Preparation manifest changed")
    config = read(prepared / "config.json")
    return trace_image(
        image,
        dest,
        config["trace"],
        {
            "origin": "actual_dashscope_image_edit",
            "request_id": state["request_id"],
            "model_requested": state["model_requested"],
            "model_returned": state["model_returned"],
            "region": state["region"],
            "request_fingerprint": state["fingerprint"],
            "request_implementation_sha256": state.get("implementation_sha256"),
            "prepared_sha256": state["prepared_sha256"],
            "case": state["case"],
        },
    )
