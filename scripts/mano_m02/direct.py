# ruff: noqa: E402
"""MANO direct structure adapter: silhouette candidates and local depth clipping.

Reuses the existing frontmost triangle rasterizer and boundary graph tracer.
No old face anchors, anatomical skin curves or collision optimization are loaded.
"""

import collections
import json
import sys
import time
from xml.etree import ElementTree as ET

import cv2
import numpy as np
from common import OUT, ROOT, fresh, qt_render, read, save, sha
from curves import fit
from line_readability import freeze as legacy
from PIL import Image

# The historical ownership module uses a script-local import. Bind only that dependency.
previous = sys.modules.get("freeze")
sys.modules["freeze"] = legacy
from line_readability.ownership import trace

sys.path.insert(0, str(ROOT / "scripts/line_readability"))
from line_readability.render import boundaries

sys.path.pop(0)
if previous is not None:
    sys.modules["freeze"] = previous
else:
    sys.modules.pop("freeze", None)
from mano_m01a.diagnostics import proper_crossings, self_hits

from scripts.g01b.trace import inspect_svg

NS = "http://www.w3.org/2000/svg"


def svg(paths, metadata):
    ET.register_namespace("", NS)
    root = ET.Element(
        "{" + NS + "}svg",
        {"viewBox": "0 0 512 512", "role": "img", "aria-labelledby": "title desc"},
    )
    ET.SubElement(root, "title", {"id": "title"}).text = "MANO experimental visible structure"
    ET.SubElement(root, "desc", {"id": "desc"}).text = (
        "Frozen single hand. Native folds and intersections are not "
        "repaired. No anatomy acceptance."
    )
    ET.SubElement(root, "metadata").text = json.dumps(metadata, sort_keys=True)
    for command, width, kind in paths:
        ET.SubElement(
            root,
            "path",
            {
                "d": command,
                "fill": "none",
                "stroke": "currentColor",
                "stroke-width": str(width),
                "stroke-linejoin": "round",
                "stroke-linecap": "round",
                "data-layer": kind,
            },
        )
    result = ET.tostring(root, encoding="unicode")
    inspect_svg(result)
    return result


def barycentric(q, tri):
    a = tri[:, 1] - tri[:, 0]
    b = tri[:, 2] - tri[:, 0]
    v = q - tri[:, 0]
    den = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    den = np.where(abs(den) < 1e-12, 1e-12, den)
    u = (v[:, 0] * b[:, 1] - v[:, 1] * b[:, 0]) / den
    w = (a[:, 0] * v[:, 1] - a[:, 1] * v[:, 0]) / den
    return np.stack([1 - u - w, u, w], axis=1)


def run(case, out, protocol):
    start = time.perf_counter()
    frozen = OUT / "frozen-v01" / case
    dest = fresh(out / case)
    d = dict(np.load(frozen / "input.npz"))
    m = read(frozen / "manifest.json")
    assert sha(frozen / "input.npz") == m["frozen_arrays_sha256"]
    q = d["projected"]
    f = d["faces"]
    size = protocol["render"]["raster_size"]
    z = d["visibility_depth"]
    pseudo = np.column_stack([q, z])
    depth, owner = legacy.raster_faces(q, pseudo, f, np.array([0, 0, 1]), size)
    mask = (owner >= 0).astype(np.uint8)
    Image.fromarray(mask * 255).save(dest / "mask.png")
    raster_seconds = time.perf_counter() - start
    # Same frontmost ownership and perspective-correct vertex normals provide shaded evidence.
    v = d["camera_vertices"]
    tri = v[f]
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    vn = np.zeros_like(v)
    for i in range(3):
        np.add.at(vn, f[:, i], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1)[:, None], 1e-12)
    yy, xx = np.where(owner >= 0)
    ids = owner[yy, xx]
    w = barycentric(np.column_stack([xx, yy]) * 512 / size, q[f[ids]])
    if m["interpolation"] == "perspective":
        w /= d["camera_z"][f[ids]]
        w /= w.sum(1)[:, None]
    normal = (vn[f[ids]] * w[:, :, None]).sum(1)
    normal /= np.maximum(np.linalg.norm(normal, axis=1)[:, None], 1e-12)
    # Outward winding is preserved; view space has y down and camera at negative Z.
    light = np.array([-0.35, -0.45, -1.0])
    light /= np.linalg.norm(light)
    intensity = 0.38 + 0.62 * np.maximum(0, normal @ light)
    shaded = np.full((size, size, 3), 255, np.uint8)
    shaded[yy, xx] = np.clip(intensity[:, None] * np.array([210, 205, 194]), 0, 255).astype(
        np.uint8
    )
    Image.fromarray(shaded).save(dest / "shaded.png")
    # Manifold silhouette edges, never all triangular seams or curvature ridges.
    faceq = q[f]
    signed = np.cross(faceq[:, 1] - faceq[:, 0], faceq[:, 2] - faceq[:, 0])
    adj = collections.defaultdict(list)
    for i, face in enumerate(f):
        for a, b in zip(face, np.roll(face, -1), strict=True):
            adj[tuple(sorted([int(a), int(b)]))].append(i)
    inset = cv2.distanceTransform(mask, cv2.DIST_L2, 5) * 512 / size
    fragments = []
    candidate_count = 0
    hidden = 0
    outer = 0
    visible_native = []
    for (a, b), ids0 in adj.items():
        if len(ids0) != 2 or signed[ids0[0]] * signed[ids0[1]] >= 0:
            continue
        candidate_count += 1
        n = max(2, int(np.linalg.norm(q[b] - q[a]) / 0.2) + 1)
        t = np.linspace(0, 1, n)
        xy = q[a] + t[:, None] * (q[b] - q[a])
        zd = z[a] + t * (z[b] - z[a])
        pix = np.rint(xy * size / 512).astype(int)
        valid = np.all((pix >= 0) & (pix < size), axis=1)
        pix = np.clip(pix, 0, size - 1)
        front = depth[pix[:, 1], pix[:, 0]]
        # Match raster samples on the candidate front face, avoiding fixed world tolerances.
        bt = barycentric(pix * 512 / size, np.repeat(q[f[ids0[:1]]], n, axis=0))
        ref = (bt * z[f[ids0[0]]]).sum(1)
        tol = 2e-8 if m["interpolation"] == "perspective" else 2e-5
        vis = (
            valid
            & np.isfinite(front)
            & (
                (abs(zd - front) < tol)
                | (abs(ref - front) < tol)
                | (np.isin(owner[pix[:, 1], pix[:, 0]], ids0))
            )
        )
        inn = inset[pix[:, 1], pix[:, 0]] > 1.1
        hidden += int((~vis).sum())
        outer += int((vis & ~inn).sum())
        keep = vis & inn
        for j in range(n - 1):
            if keep[j] and keep[j + 1]:
                fragments.append({"a": xy[j].tolist(), "b": xy[j + 1].tolist()})
        visible_native.append(
            {
                "vertices": [a, b],
                "adjacent_faces": ids0,
                "samples": n,
                "kept": int(keep.sum()),
                "hidden": int((~vis).sum()),
            }
        )
    # Sample endpoints share exact mesh endpoints; tracer never bridges a hidden interval.
    # Compare frontmost patches in native rest-surface space using the existing
    # geodesic continuity classifier. This recovers occlusion edges between digits,
    # while rejecting skinning-region seams on one continuous surface.
    native_depth = (
        np.where(np.isfinite(depth), -1 / np.minimum(depth, -1e-12), np.inf)
        if m["interpolation"] == "perspective"
        else depth
    )
    bd = boundaries(
        {
            "owner": owner,
            "depth": native_depth,
            "faces": f,
            "rest": d["rest"],
            "vertices": v,
            "projected": q,
            "direction": np.array([0, 0, 1]),
        },
        m["face_regions"],
    )
    collision_start = time.perf_counter()
    strict_pairs = {
        tuple(sorted((a, b))) for a, b in self_hits(v, f) if proper_crossings(v[f[a]], v[f[b]])
    }
    for e in bd:
        if (
            e["kind"] == "visible-surface-boundary"
            and tuple(sorted(e["triangles"])) in strict_pairs
        ):
            e["kind"] = "actual-intersection-not-anatomical-boundary"
    collision_seconds = time.perf_counter() - collision_start
    keep_edges = [e for e in bd if e["kind"] == "visible-surface-boundary"]
    diag = shaded.copy()
    for e in bd:
        if e["kind"] == "actual-intersection-not-anatomical-boundary":
            cv2.line(
                diag,
                tuple(np.rint(np.array(e["a"]) * 2).astype(int)),
                tuple(np.rint(np.array(e["b"]) * 2).astype(int)),
                (220, 30, 30),
                3,
            )
    Image.fromarray(diag).save(dest / "excluded-collision-boundaries.png")
    lines = []
    for pair in sorted(set(tuple(e["pair"]) for e in keep_edges)):
        lines.extend(trace([e for e in keep_edges if tuple(e["pair"]) == pair]))
    save(
        dest / "boundary-diagnostics.json",
        {
            "classification_counts": dict(collections.Counter(e["kind"] for e in bd)),
            "edges": bd,
            "silhouette_edge_debug_only": True,
            "perspective_note": (
                "frontmost ownership is perspective-correct; geodesic gating uses "
                "rest-surface interpolation, with local projection approximation"
            ),
        },
    )
    inner = []
    diagnostics = []
    for line in lines:
        length = float(np.linalg.norm(np.diff(line, axis=0), axis=1).sum())
        if length < protocol["render"]["minimum_structure_length"]:
            continue
        cmd, info, _ = fit(line, closed=False, error=0.22, sigma=0.10)
        inner.append((cmd, protocol["render"]["structure_width"], "visible-structure"))
        diagnostics.append({"points": line.tolist(), "length": length, **info})
    contours, _ = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    outerpaths = []
    fits = []
    for c in contours:
        p = c.reshape(-1, 2) * 512 / size
        if len(p) < 4:
            continue
        cmd, info, _ = fit(p, closed=True, error=protocol["render"]["fit_error_canvas"], sigma=0.12)
        outerpaths.append((cmd, protocol["render"]["outer_width"], "outer-contour"))
        fits.append(info)
    meta = {
        "experiment": "M02-V-v01",
        "publication_ready": False,
        "input_lock_sha256": sha(OUT / "frozen-v01/lock.json"),
        "case": case,
        "source": m["source"],
        "source_sha256": m["input_sha256"],
        "known_geometry_issues": m["known_issues"],
        "details_status": "not_available_MANO_validated_anchors",
        "details_fallback": False,
        "topology_transfer": False,
        "visibility": (
            "legacy frontmost raster + rest-geodesic discontinuity, explicitly"
            " clipped vector fragments"
        ),
        "intersections_not_repaired": True,
        "collision_boundary_policy": (
            "Observed strict triangle-pair crossing boundaries omitted from "
            "structure and marked red in a separate diagnostic; geometry "
            "remains invalid"
        ),
        "excluded_collision_boundary_samples": sum(
            e["kind"] == "actual-intersection-not-anatomical-boundary" for e in bd
        ),
        "camera_manifest_sha256": sha(frozen / "manifest.json"),
    }
    for name, paths in [
        ("01-outer", outerpaths),
        ("02-structure", outerpaths + inner),
        ("03-details-unavailable", outerpaths + inner),
        ("04-final", outerpaths + inner),
    ]:
        s = svg(paths, meta)
        (dest / (name + ".svg")).write_text(s, encoding="utf-8")
        qt_render(s, dest / (name + ".png"))
    np.savez_compressed(dest / "visibility.npz", owner=owner, depth=depth)
    save(
        dest / "lines.json",
        {"structure": diagnostics, "contour_fits": fits, "mesh_candidate_edges": visible_native},
    )
    save(
        dest / "manifest.json",
        {
            **meta,
            "candidate_edges": candidate_count,
            "kept_structure_paths": len(inner),
            "hidden_samples": hidden,
            "outer_priority_samples": outer,
            "raster_seconds": raster_seconds,
            "collision_check_seconds": collision_seconds,
            "total_seconds": time.perf_counter() - start,
            "files": {p.name: sha(p) for p in dest.glob("*.svg")},
        },
    )
    print(case, "structure", len(inner), "seconds", time.perf_counter() - start, flush=True)


def main():
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default=str(OUT / "direct-v01"))
    args = ap.parse_args()
    out = fresh(args.output)
    p = read(OUT / "frozen-v01/protocol.json")
    for case in p["cases"]:
        run(case["id"], out, p)


if __name__ == "__main__":
    main()
