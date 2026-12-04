"""Conservative boundary recovery after a frozen smooth trace is rejected.

No threshold relaxation: retain foreground/background identities and holes in
actual default-Qt renders. Failed smoothing affects its boundary, not the PNG.
"""

import re
import time
from pathlib import Path
from xml.etree import ElementTree as ET

import cv2
import numpy as np
from PIL import Image

from scripts.g01b.common import qt_render
from scripts.g01b.trace import binary_ink, vector_paths

from .common import read, sha, write

VERSION = "demo-m02-v04-boundary-recovery-v1"


class StructureGate:
    """Complementary FG8/BG4 topology, including both directions of identity mapping."""

    def __init__(self, mask):
        self.shape = mask.shape
        self.sources = [self.labels(mask, 8), self.labels(~mask.astype(bool), 4)]

    @staticmethod
    def labels(mask, connectivity):
        n, labels = cv2.connectedComponents(mask.astype("uint8"), connectivity=connectivity)
        return n, labels

    def check(self, mask):
        if mask.shape != self.shape or not mask.any():
            return False
        for (ns, source), (current, connectivity) in zip(
            self.sources, [(mask, 8), (~mask.astype(bool), 4)], strict=True
        ):
            nc, target = self.labels(current, connectivity)
            if ns != nc or ns * nc > 1_000_000:
                return False
            pairs = np.bincount((source.ravel() * nc + target.ravel()), minlength=ns * nc)
            overlap = pairs.reshape(ns, nc)[1:, 1:]
            if np.any(overlap.sum(0) == 0) or np.any(overlap.sum(1) == 0):
                return False
            # Ignore isolated AA-edge overlap for association, not component existence.
            if np.any((overlap >= 3).sum(0) > 1) or np.any((overlap >= 3).sum(1) > 1):
                return False
        return True


def subpaths(svg):
    root = ET.fromstring(svg)
    commands = " ".join(e.get("d", "") for e in root.iter() if e.tag.endswith("path"))
    return re.findall(r"M\s[^M]+", commands)


def recover(dest, source_png, provenance):
    # Loaded only by the existing worker after its frozen v04 attempt.
    from smooth_trace import make_svg

    dest = Path(dest)
    start = time.perf_counter()
    rejected = read(dest / "rejection.json")
    if "attempts" not in rejected:
        raise ValueError("Blank/dense image rejection cannot use boundary recovery")
    config = rejected["config"]
    with Image.open(dest / "input.png") as im:
        mask, _ = binary_ink(im.convert("RGB"), config["threshold"], config["min_component_pixels"])
    gate = StructureGate(mask)
    meta = {
        "experiment": VERSION,
        "publication_ready": False,
        "source_png_sha256": sha(source_png),
        "provenance": provenance,
        "normalization": rejected["normalization"],
        "config": config,
        "primary_rejection": "rejection.json",
        "primary_rejection_sha256": sha(dest / "rejection.json"),
        "representation": "filled cubic and conservative polygon boundaries; evenodd holes",
        "no_3d_mask_used": True,
        "no_morphology_or_new_generation": True,
    }
    work = dest / "boundary-recovery"
    work.mkdir()
    render_file = work / "trial.png"

    def evaluate(paths):
        svg = make_svg(" ".join(paths), meta)
        qt_render(svg, render_file)
        with Image.open(render_file) as im:
            candidate = np.asarray(im.convert("L")) < config["threshold"]
        return gate.check(candidate), svg

    # Prove a conservative baseline works first. It is never silently assumed valid.
    paths = None
    for epsilon in [0.3, 0.0]:
        command, polygon_info = vector_paths(mask, epsilon, 512)
        trial = re.findall(r"M\s[^M]+", command)
        passed, _ = evaluate(trial)
        if passed:
            paths = trial
            break
    if paths is None:
        raise ValueError("Conservative vector boundary failed structure/render checks")
    polygon_paths = paths.copy()
    source_contours, _ = cv2.findContours(
        cv2.resize(mask, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST),
        cv2.RETR_TREE,
        cv2.CHAIN_APPROX_SIMPLE,
    )
    if len(source_contours) != len(paths):
        raise ValueError("Cannot verify contour correspondence")
    # Same cv2 contour traversal as frozen v04; check count and bounding boxes too.
    smooth = subpaths((dest / "candidate-0.svg").read_text(encoding="utf-8"))
    if len(smooth) != len(paths):
        raise ValueError("Frozen candidate has incompatible contour count")
    if len(paths) > 256:
        raise ValueError("Too many contours for bounded boundary recovery")
    order = sorted(
        range(len(paths)), key=lambda i: cv2.arcLength(source_contours[i], True), reverse=True
    )
    outcomes = []
    for i in order:
        if "C " not in smooth[i]:
            outcomes.append(
                {"contour": i, "smooth": False, "reason": "original small/polygon boundary"}
            )
            continue
        values = np.array(re.findall(r"-?\d+(?:\.\d+)?", smooth[i]), float).reshape(-1, 2)
        x, y, w, h = cv2.boundingRect(source_contours[i])
        bounds = np.array([x, y, x + w, y + h]) / 8.0
        observed = np.r_[values.min(0), values.max(0)]
        if np.max(abs(bounds - observed)) > 2.0:
            outcomes.append(
                {"contour": i, "smooth": False, "reason": "uncertain boundary association"}
            )
            continue
        trial = paths.copy()
        trial[i] = smooth[i]
        passed, _ = evaluate(trial)
        outcomes.append(
            {"contour": i, "smooth": passed, "reason": "structure and default-Qt render check"}
        )
        if passed:
            paths = trial
    retained = [row["contour"] for row in outcomes if row["smooth"]]
    fallback = [i for i in range(len(paths)) if i not in retained]
    meta.update(
        status="vectorized_boundary_fallback_review_pending",
        smoothed_contours=retained,
        conservative_contours=fallback,
        extra_conservative_contours=[
            r["contour"]
            for r in outcomes
            if not r["smooth"] and r["reason"] != "original small/polygon boundary"
        ],
        source_foreground_components=gate.sources[0][0] - 1,
        source_background_regions=gate.sources[1][0] - 1,
        conservative_contour_boxes=[cv2.boundingRect(source_contours[i]) for i in fallback],
        box_coordinates="4x normalized mask pixels; divide by 4 for 1024 input.png",
        topology_gate="FG8/BG4 counts and bidirectional identities in default Qt at 1024",
        limitation="Conservative boundaries may retain sampling steps; not anatomical validation",
    )
    passed, svg = evaluate(paths)
    if not passed:
        raise ValueError("Final assembled vector failed structure checks")
    # Render the deliverable, not a privileged Qt mode or a hidden bitmap substitute.
    (dest / "final.svg").write_text(svg, encoding="utf-8")
    qt_render(svg, dest / "final.png")
    qt_render(svg, dest / "final-2048.png", size=2048)
    qt_render(svg, dest / "final-4x.png", size=4096)
    result = {
        **meta,
        "outcomes": outcomes,
        "polygon_baseline": polygon_info,
        "seconds": time.perf_counter() - start,
        "svg_bytes": (dest / "final.svg").stat().st_size,
        "svg_sha256": sha(dest / "final.svg"),
        "source_ink_pixels": int(mask.sum()),
        "boundary_count": len(paths),
        "cubic_commands": svg.count("C "),
        "polygon_only_boundaries": len(fallback),
        "preserved_original_polygon_paths": len(polygon_paths),
    }
    write(dest / "manifest.json", result)
    return dest / "final.svg"
