"""Experimental structural SVG from frozen surfaces, with explicit diagnostics."""

from freeze import *
from ownership import surface_points, trace, base_svg
from surface_curves import bind_curves
from xml.etree import ElementTree as ET
from scipy.spatial import cKDTree
from collections import Counter
from fingerspelling_asset_generator.illustration_fidelity import _rounded_command
from pose_phase1.render import raster

NS = "{http://www.w3.org/2000/svg}"


def topology_graph(data):
    """Shared triangle edges distinguish a skin seam from disconnected surfaces."""
    f = data["faces"]
    pairs = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    ids = np.tile(np.arange(len(f)), 3)
    pairs.sort(axis=1)
    order = np.lexsort((pairs[:, 1], pairs[:, 0]))
    pairs = pairs[order]
    ids = ids[order]
    same = np.all(pairs[1:] == pairs[:-1], axis=1)
    a = ids[:-1][same]
    b = ids[1:][same]
    centers = data["rest"][f].mean(1)
    weight = np.linalg.norm(centers[a] - centers[b], axis=1)
    graph = [[] for _ in range(len(f))]
    for i, j, w in zip(a, b, weight):
        graph[i].append((j, w))
        graph[j].append((i, w))
    return graph, centers


def nearby_surface(i, j, graph, centers):
    import heapq

    if i == j:
        return True
    chord = np.linalg.norm(centers[i] - centers[j])
    if chord > 0.012:
        return False
    limit = min(0.012, max(0.003, chord * 1.8))
    best = {i: 0.0}
    queue = [(0.0, i)]
    while queue:
        distance, v = heapq.heappop(queue)
        if v == j:
            return True
        if distance > best[v]:
            continue
        for nxt, w in graph[v]:
            nd = distance + w
            if nd <= limit and nd < best.get(nxt, np.inf):
                best[nxt] = nd
                heapq.heappush(queue, (nd, nxt))
    return False


def boundaries(data, labels):
    owner = data["owner"]
    z = data["depth"]
    names = sorted(set(labels))
    codes = np.array([names.index(n) for n in labels])
    graph, centers = topology_graph(data)
    edges = []
    cache = {}
    for axis in [0, 1]:
        o0 = owner[:-1, :] if axis == 0 else owner[:, :-1]
        o1 = owner[1:, :] if axis == 0 else owner[:, 1:]
        z0 = z[:-1, :] if axis == 0 else z[:, :-1]
        z1 = z[1:, :] if axis == 0 else z[:, 1:]
        valid = (o0 >= 0) & (o1 >= 0) & (o0 != o1)
        gap = np.zeros(o0.shape)
        np.subtract(z0, z1, out=gap, where=valid)
        candidate = valid & (
            (codes[np.maximum(o0, 0)] != codes[np.maximum(o1, 0)]) | (abs(gap) > 0.0015)
        )
        yy, xx = np.where(candidate)
        q0 = np.column_stack([xx, yy])
        q1 = q0 + ([0, 1] if axis == 0 else [1, 0])
        i0 = owner[q0[:, 1], q0[:, 0]]
        i1 = owner[q1[:, 1], q1[:, 0]]
        w0 = surface_points(q0, i0, data)
        w1 = surface_points(q1, i1, data)
        r0 = surface_points(q0, i0, data, True)
        r1 = surface_points(q1, i1, data, True)
        for k, (i, j) in enumerate(zip(i0, i1)):
            key = tuple(sorted([int(i), int(j)]))
            connected = cache.get(key)
            if connected is None:
                connected = nearby_surface(i, j, graph, centers)
                cache[key] = connected
            pair = tuple(sorted([labels[i], labels[j]]))
            mid = (q0[k] + q1[k]) / 2
            ends = (
                [mid + [-0.5, 0], mid + [0.5, 0]]
                if axis == 0
                else [mid + [0, -0.5], mid + [0, 0.5]]
            )
            edges.append(
                {
                    "pair": pair,
                    "kind": "continuous-skin-region-seam"
                    if connected
                    else "visible-surface-boundary",
                    "a": (ends[0] * 512 / owner.shape[0]).tolist(),
                    "b": (ends[1] * 512 / owner.shape[0]).tolist(),
                    "depth_gap_mm": float(abs((w0[k] - w1[k]) @ data["direction"]) * 1000),
                    "rest_gap_mm": float(np.linalg.norm(r0[k] - r1[k]) * 1000),
                    "depth": float(min(w0[k] @ data["direction"], w1[k] @ data["direction"])),
                    "triangles": key,
                }
            )
        # A frontmost patch touching the silhouette must not add a parallel ink rim.
    inset = (
        cv2.distanceTransform((owner >= 0).astype(np.uint8), cv2.DIST_L2, 5) * 512 / owner.shape[0]
    )
    for e in edges:
        q = np.rint((np.array(e["a"]) + e["b"]) * 0.5 * owner.shape[0] / 512).astype(int)
        if e["kind"] == "visible-surface-boundary" and any(p.endswith(":wrist") for p in e["pair"]):
            # The source exporter deliberately leaves the short forearm open.
            # A mesh cut end or wrist-region seam is not a hand structure line.
            e["kind"] = "cuff-cut-not-hand-structure"
        elif e["kind"] == "visible-surface-boundary" and inset[q[1], q[0]] < 1.35:
            e["kind"] = "outer-contour-priority"
    return edges


def mark_intersections(edges, data, labels):
    """Actual triangle intersections, separate from camera occlusion.

    A projected collision is relevant only near the visible boundary depth.
    Same-region self intersection is not exhaustively tested; recorded limitation.
    """
    from pose_phase0.metrics import poly
    from vtkmodules.vtkFiltersModeling import vtkCollisionDetectionFilter
    from vtkmodules.vtkCommonMath import vtkMatrix4x4
    from vtkmodules.util.numpy_support import vtk_to_numpy

    reports = {}
    labels = np.array(labels)
    tri = data["vertices"][data["faces"]]
    normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1)[:, None], 1e-12)
    for pair in sorted(
        set(tuple(e["pair"]) for e in edges if e["kind"] == "visible-surface-boundary")
    ):
        if pair[0] == pair[1]:
            reports["/".join(pair)] = {
                "status": "same-region self-intersections not exhaustively tested"
            }
            continue
        flt = vtkCollisionDetectionFilter()
        for i, p in enumerate(pair):
            flt.SetInputData(i, poly(data["vertices"], data["faces"][labels == p]))
            m = vtkMatrix4x4()
            m.Identity()
            flt.SetMatrix(i, m)
        flt.SetCollisionModeToAllContacts()
        flt.SetBoxTolerance(0)
        flt.SetCellTolerance(0)
        flt.Update()
        out = flt.GetContactsOutput()
        points = (
            vtk_to_numpy(out.GetPoints().GetData()) if out.GetNumberOfPoints() else np.empty((0, 3))
        )
        excluded_shared_topology = 0
        if len(points):
            # Shared edges/vertices of one manifold are not penetration evidence.
            c0 = vtk_to_numpy(flt.GetContactCells(0))
            c1 = vtk_to_numpy(flt.GetContactCells(1))
            f0 = data["faces"][labels == pair[0]][c0]
            f1 = data["faces"][labels == pair[1]][c1]
            shared = np.any(f0[:, :, None] == f1[:, None, :], axis=(1, 2))
            lines = vtk_to_numpy(out.GetLines().GetData()).reshape(-1, 3)
            assert len(lines) == len(c0) and np.all(lines[:, 0] == 2)
            excluded_shared_topology = int(shared.sum())
            points = points[lines[~shared, 1:].reshape(-1)]
        q = (
            lr._project_vertices(
                points, data["origin"], data["right"], data["up"], float(data["scale"]), (256, 160)
            )
            if len(points)
            else np.empty((0, 2))
        )
        row = {
            "status": "tested",
            "contact_segments_raw": int(flt.GetNumberOfContacts()),
            "excluded_shared_topology": excluded_shared_topology,
            "contact_segments": len(points) // 2,
            "projected_points": q.tolist(),
        }
        reports["/".join(pair)] = row
        if not len(points):
            continue
        tree = cKDTree(q)
        depth = points @ data["direction"]
        for e in edges:
            if tuple(e["pair"]) != pair or e["kind"] != "visible-surface-boundary":
                continue
            near = tree.query_ball_point((np.array(e["a"]) + e["b"]) / 2, r=1.0)
            if len(near) and np.min(abs(depth[near] - e["depth"])) < 0.002:
                e["kind"] = "known-intersection-no-contact-line"
                i, j = e["triangles"]
                e["normal_discontinuity_deg"] = float(
                    np.degrees(np.arccos(np.clip(normals[i] @ normals[j], -1, 1)))
                )
    return reports


def structure_lines(edges, include_defect_junctions=False):
    result = []
    diag = []
    for pair in sorted(set(tuple(e["pair"]) for e in edges)):
        eligible = [
            e
            for e in edges
            if tuple(e["pair"]) == pair
            and (
                e["kind"] == "visible-surface-boundary"
                or (
                    include_defect_junctions
                    and e["kind"] == "known-intersection-no-contact-line"
                    and e.get("normal_discontinuity_deg", 0) >= 25
                )
            )
        ]
        for line in trace(eligible):
            length = float(np.linalg.norm(np.diff(line, axis=0), axis=1).sum())
            # Pixel staircase simplification <= 0.25 SVG units, not anatomical smoothing.
            simplified = cv2.approxPolyDP(line.astype(np.float32), 0.25, False).reshape(-1, 2)
            keep = length >= 3 and len(simplified) > 1
            diag.append(
                {
                    "pair": pair,
                    "length": length,
                    "kept": keep,
                    "reason": "retained" if keep else "fragment shorter than 3 SVG units",
                    "start": line[0].tolist(),
                    "end": line[-1].tolist(),
                }
            )
            if keep:
                vertices = set(map(tuple, np.round(line, 6)))
                defect = any(
                    e["kind"] == "known-intersection-no-contact-line"
                    and tuple(np.round(e["a"], 6)) in vertices
                    and tuple(np.round(e["b"], 6)) in vertices
                    for e in eligible
                )
                result.append(
                    {
                        "pair": pair,
                        "points": simplified.tolist(),
                        "contains_known_3d_intersection": defect,
                        "is_validated_contact": False,
                    }
                )
    # At folded tips, a short same-digit depth rim can run alongside a
    # stronger inter-digit occlusion. Do not double-ink that narrow strip.
    between = [r for r in result if r["pair"][0] != r["pair"][1]]
    retained = []
    for row in result:
        suppress = False
        if row["pair"][0] == row["pair"][1]:
            q = np.array(row["points"])
            for other in between:
                if row["pair"][0] not in other["pair"]:
                    continue
                p = np.array(other["points"])
                dense = np.concatenate(
                    [
                        np.linspace(a, b, max(2, int(np.linalg.norm(b - a) * 4)))
                        for a, b in zip(p[:-1], p[1:])
                    ]
                )
                d = cKDTree(dense).query(q)[0]
                u = q[-1] - q[0]
                v = p[-1] - p[0]
                if (
                    np.mean(d < 2.0) > 0.60
                    and abs(u @ v) / max(np.linalg.norm(u) * np.linalg.norm(v), 1e-12) > 0.75
                ):
                    suppress = True
                    diag.append(
                        {
                            "pair": row["pair"],
                            "kept": False,
                            "reason": "same-digit rim duplicates adjacent inter-digit boundary",
                            "points": row["points"],
                        }
                    )
                    break
        if not suppress:
            retained.append(row)
    return retained, diag


def project_details(data, resource, structure):
    paths = []
    diag = []
    samples = []
    for line in structure:
        q = np.array(line["points"])
        for a, b in zip(q[:-1], q[1:]):
            samples.extend(np.linspace(a, b, max(2, int(np.linalg.norm(b - a) * 4))))
    all_structure = np.array(samples)
    tree = cKDTree(all_structure) if len(all_structure) else None
    normal_by_side = {}
    for side in SIDES:
        tri = data[side + "_vertices"][data[side + "_faces"]]
        normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        normal /= np.maximum(np.linalg.norm(normal, axis=1)[:, None], 1e-12)
        normal_by_side[side] = normal
        for curve in resource["hands"][side]:
            ids = np.array([p["triangle"] for p in curve["anchors"]])
            bary = np.array([p["barycentric"] for p in curve["anchors"]])
            points = np.sum(tri[ids] * bary[:, :, None], axis=1)
            xy = lr._project_vertices(
                points, data["origin"], data["right"], data["up"], float(data["scale"]), (256, 160)
            )
            px = np.rint(xy * data["owner"].shape[0] / 512).astype(int)
            bounds = (px >= 0).all(1) & (px < data["owner"].shape[0]).all(1)
            px = px.clip(0, data["owner"].shape[0] - 1)
            norm = normal[ids] @ data["direction"]
            facing = norm < (-0.28 if curve["kind"] == "nail" else -0.12)
            gap = points @ data["direction"] - data["depth"][px[:, 1], px[:, 0]]
            visible = bounds & facing & (gap < 0.0008) & (gap > -0.003)
            # Visibility runs remain separate. Partial grazing nails do not become tiny loops.
            cuts = np.flatnonzero(np.diff(np.r_[False, visible, False]))
            reasons = Counter()
            kept = []
            for start, end in zip(cuts[::2], cuts[1::2]):
                part = xy[start:end]
                if len(part) < 3:
                    reasons["undersampled"] += 1
                    continue
                length = np.linalg.norm(np.diff(part, axis=0), axis=1).sum()
                if length < 3:
                    reasons["short-fragment"] += 1
                    continue
                if curve["kind"] == "nail" and (
                    len(part) < len(xy) * 0.55 or min(np.ptp(part, axis=0)) < 1.7
                ):
                    reasons["grazing-or-fragmentary-nail"] += 1
                    continue
                if tree is not None and np.mean(tree.query(part)[0] < 1.1) > 0.40:
                    reasons["structure-priority"] += 1
                    continue
                line = cv2.approxPolyDP(part.astype(np.float32), 0.10, False).reshape(-1, 2)
                kept.append(line.tolist())
                paths.append(
                    {
                        "id": curve["id"],
                        "kind": curve["kind"],
                        "side": side,
                        "points": line.tolist(),
                    }
                )
            diag.append(
                {
                    "id": curve["id"],
                    "kind": curve["kind"],
                    "candidate_samples": len(xy),
                    "facing_samples": int(facing.sum()),
                    "visible_samples": int(visible.sum()),
                    "retained_fragments": len(kept),
                    "rejections": dict(reasons),
                    "projected_candidate": xy.tolist(),
                    "visible_mask": visible.tolist(),
                    "facing_mask": facing.tolist(),
                    "depth_visible_mask": (bounds & (gap < 0.0008) & (gap > -0.003)).tolist(),
                    "signed_front_depth_gap_mm": [
                        float(g * 1000) if np.isfinite(g) else None for g in gap
                    ],
                    "bound_triangle_ids": ids.tolist(),
                }
            )
    return paths, diag


def save_layer(root, path, metadata):
    md = next(e for e in root.iter() if e.tag.endswith("metadata"))
    record = json.loads(md.text)
    record.update(metadata, publication_ready=False, default_changed=False)
    md.text = json.dumps(record, sort_keys=True)
    svg = ET.tostring(root, encoding="unicode")
    assert "clipPath" not in svg and "currentColor" in svg
    path.write_text(svg, encoding="utf8")
    raster(svg, path.with_suffix(".png"))


def run(dest=P, source=None):
    source = source or ROOT / "output/pose-depth-illustration/real/E_05/render-only/structure.svg"
    start = time.perf_counter()
    data = dict(np.load(dest / "input.npz"))
    data.update(dict(np.load(dest / "frontmost.npz")))
    labels = read(dest / "face-labels.json")
    edges = boundaries(data, labels)
    boundary_s = time.perf_counter() - start
    print("topological boundary seconds", boundary_s, flush=True)
    t0 = time.perf_counter()
    intersections = mark_intersections(edges, data, labels)
    collision_s = time.perf_counter() - t0
    shade = cv2.imread(str(source.with_name("shaded.png")))
    if shade is not None:
        for pair in intersections.values():
            for point in pair.get("projected_points", []):
                cv2.circle(
                    shade, tuple(np.rint(np.array(point) * 2).astype(int)), 2, (0, 0, 220), -1
                )
        cv2.imwrite(str(dest / "intersection-locations.png"), shade)
    lines, chain_diag = structure_lines(edges, include_defect_junctions=True)
    conservative, conservative_diag = structure_lines(edges)
    resourcepath = P / "standard-curves-v2.json"
    if not resourcepath.exists():
        asset = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
        resourcepath.write_text(json.dumps(bind_curves(asset), indent=2), encoding="utf8")
    resource = read(resourcepath)
    t0 = time.perf_counter()
    details, detail_diag = project_details(data, resource, lines)
    detail_s = time.perf_counter() - t0
    meta = {
        "experimental_renderer": "surface-ownership-and-standard-cues/1",
        "input_sha256": sha(dest / "input.npz"),
        "strict_outer_source_sha256": sha(source),
        "standard_curve_resource_sha256": sha(resourcepath),
        "intersection_policy": "faithfully render measured visible surface junction with normal jump >=25 degrees; mark existing 3D defect, never validated contact; also supply omission variant",
        "stroke_hierarchy": {"outer": 2.4, "structure": 1.8, "surface_cue": 1.15},
        "fallback": False,
    }
    root = base_svg(source)
    save_layer(root, dest / "outline.svg", meta)
    group = ET.SubElement(
        root,
        NS + "g",
        {
            "id": "visible-surface-structure",
            "stroke": "currentColor",
            "fill": "none",
            "stroke-width": "1.8",
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
        },
    )
    for i, line in enumerate(lines):
        ET.SubElement(
            group,
            NS + "path",
            {
                "id": "structure-" + str(i + 1),
                "data-geometry-defect": "known-3d-intersection"
                if line["contains_known_3d_intersection"]
                else "not-identified",
                "d": _rounded_command(tuple(map(tuple, line["points"]))),
                "data-regions": "/".join(line["pair"]),
            },
        )
    save_layer(root, dest / "structure.svg", meta)
    group = ET.SubElement(
        root,
        NS + "g",
        {
            "id": "bound-standard-cues",
            "stroke": "currentColor",
            "fill": "none",
            "stroke-width": "1.15",
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
        },
    )
    for i, line in enumerate(details):
        ET.SubElement(
            group,
            NS + "path",
            {
                "id": line["id"] + "-" + str(i),
                "class": line["kind"],
                "d": _rounded_command(tuple(map(tuple, line["points"]))),
            },
        )
    save_layer(root, dest / "final.svg", meta)
    omission = base_svg(source)
    cg = ET.SubElement(
        omission,
        NS + "g",
        {
            "stroke": "currentColor",
            "fill": "none",
            "stroke-width": "1.8",
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
        },
    )
    for line in conservative:
        ET.SubElement(cg, NS + "path", {"d": _rounded_command(tuple(map(tuple, line["points"])))})
    save_layer(
        omission,
        dest / "structure-conservative.svg",
        dict(meta, intersection_policy="omit known mesh intersection boundary; do not bridge gaps"),
    )
    # A colored diagnostic is separate from the currentColor deliverable.
    diagnostic = base_svg(source)
    dg = ET.SubElement(
        diagnostic,
        NS + "g",
        {
            "fill": "none",
            "stroke-width": "1.8",
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
        },
    )
    for kind, color in [
        ("visible-surface-boundary", "#078250"),
        ("known-intersection-no-contact-line", "#d3263e"),
    ]:
        for pair in sorted(set(tuple(e["pair"]) for e in edges)):
            for path in trace([e for e in edges if tuple(e["pair"]) == pair and e["kind"] == kind]):
                ET.SubElement(
                    dg,
                    NS + "path",
                    {"stroke": color, "d": _rounded_command(tuple(map(tuple, path)))},
                )
    raster(ET.tostring(diagnostic, encoding="unicode"), dest / "boundary-provenance.png")
    report = {
        "metadata": meta,
        "timing_s": {
            "ownership_extraction": boundary_s,
            "intersection_diagnostic": collision_s,
            "details_projection": detail_s,
            "total_without_frozen_zbuffer": time.perf_counter() - start,
        },
        "classification": dict(Counter(e["kind"] for e in edges)),
        "chains": chain_diag,
        "conservative_chains": conservative_diag,
        "structure_provenance": lines,
        "detail_diagnostics": detail_diag,
        "limitations": [
            "Same-region self intersections not exhaustively tested",
            "Native thenar groove and folded-finger intersections retained in geometry",
            "Strict cached outer contours retained bit-for-bit as path commands; no altered fit thresholds",
            "No physical contact inference from projected adjacency",
        ],
    }
    for name, value in [
        ("manifest.json", report),
        ("classified-boundaries.json", edges),
        ("intersections.json", intersections),
        ("structure-lines.json", lines),
        ("detail-lines.json", details),
    ]:
        (dest / name).write_text(json.dumps(value, indent=2), encoding="utf8")
    print(report["classification"], report["timing_s"], flush=True)


if __name__ == "__main__":
    run()
