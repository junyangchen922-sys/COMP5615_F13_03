"""Classify visible region boundaries using paired surface/rest coordinates."""

from freeze import *
from xml.etree import ElementTree as ET
from fingerspelling_asset_generator.illustration_fidelity import _rounded_command
from pose_phase1.render import raster


def surface_points(pixels, face_ids, data, rest=False):
    f = data["faces"][face_ids]
    tri = data["projected"][f]
    q = np.asarray(pixels) * 512 / data["owner"].shape[0]
    a = tri[:, 1] - tri[:, 0]
    b = tri[:, 2] - tri[:, 0]
    v = q - tri[:, 0]
    den = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    u = (v[:, 0] * b[:, 1] - v[:, 1] * b[:, 0]) / den
    w = (a[:, 0] * v[:, 1] - a[:, 1] * v[:, 0]) / den
    weights = np.column_stack([1 - u - w, u, w])
    return np.sum(data["rest" if rest else "vertices"][f] * weights[:, :, None], axis=1)


def classify(data, labels):
    owner = data["owner"]
    names = sorted(set(labels))
    codes = np.array([names.index(n) + 1 for n in labels])
    parts = np.zeros(owner.shape, np.int32)
    parts[owner >= 0] = codes[owner[owner >= 0]]
    edges = []
    rows = []
    for axis in [0, 1]:
        p0 = parts[:-1, :] if axis == 0 else parts[:, :-1]
        p1 = parts[1:, :] if axis == 0 else parts[:, 1:]
        yy, xx = np.where((p0 != p1) & (p0 > 0) & (p1 > 0))
        q0 = np.column_stack([xx, yy])
        q1 = q0 + ([0, 1] if axis == 0 else [1, 0])
        i0 = owner[q0[:, 1], q0[:, 0]]
        i1 = owner[q1[:, 1], q1[:, 0]]
        w0 = surface_points(q0, i0, data)
        w1 = surface_points(q1, i1, data)
        r0 = surface_points(q0, i0, data, True)
        r1 = surface_points(q1, i1, data, True)
        restgap = np.linalg.norm(r0 - r1, axis=1)
        depthgap = abs((w0 - w1) @ data["direction"])
        worldgap = np.linalg.norm(w0 - w1, axis=1)
        lab0 = parts[q0[:, 1], q0[:, 0]]
        lab1 = parts[q1[:, 1], q1[:, 0]]
        for k in range(len(xx)):
            pair = tuple(sorted([names[lab0[k] - 1], names[lab1[k] - 1]]))
            kind = (
                "connected-surface"
                if restgap[k] < 0.005
                else "visible-occlusion"
                if depthgap[k] > 0.0015
                else "contact-or-intersection-unknown"
            )
            mid = (q0[k] + q1[k]) / 2
            ends = (
                [mid + [-0.5, 0], mid + [0.5, 0]]
                if axis == 0
                else [mid + [0, -0.5], mid + [0, 0.5]]
            )
            edges.append(
                {
                    "pair": pair,
                    "kind": kind,
                    "a": (ends[0] * 512 / owner.shape[0]).tolist(),
                    "b": (ends[1] * 512 / owner.shape[0]).tolist(),
                    "depth_gap_mm": float(depthgap[k] * 1000),
                    "rest_gap_mm": float(restgap[k] * 1000),
                    "triangles": [int(i0[k]), int(i1[k])],
                }
            )
    return edges


def trace(edges):
    """Trace maximal graph chains, starting at true endpoints/junctions.

    Never join separate components or cross a visibility classification gap.
    """
    from collections import defaultdict

    graph = defaultdict(list)
    ends = []
    for i, e in enumerate(edges):
        ab = tuple(tuple(np.round(e[k], 6)) for k in ("a", "b"))
        ends.append(ab)
        for p in ab:
            graph[p].append(i)
    unused = set(range(len(edges)))
    paths = []

    def walk(p, j):
        points = [p]
        while j in unused:
            unused.remove(j)
            a, b = ends[j]
            p = b if p == a else a
            points.append(p)
            if len(graph[p]) != 2:
                break
            options = [i for i in graph[p] if i in unused]
            if not options:
                break
            j = options[0]
        if len(points) > 1:
            paths.append(np.array(points))

    for p in sorted(graph):
        if len(graph[p]) != 2:
            for j in graph[p]:
                if j in unused:
                    walk(p, j)
    while unused:
        j = min(unused)
        walk(ends[j][0], j)
    return paths


def base_svg(path):
    root = ET.parse(path).getroot()
    for g in root.iter():
        for e in list(g):
            if e.get("class") == "visible-structure" or e.get("id", "").endswith(
                ("-anatomical-details", "-bound-standard-details")
            ):
                g.remove(e)
    return root


if __name__ == "__main__":
    d = dict(np.load(P / "frontmost.npz"))
    d["direction"] = np.load(P / "input.npz")["direction"]
    edges = classify(d, read(P / "face-labels.json"))
    (P / "boundary-samples.json").write_text(json.dumps(edges), encoding="utf8")
    report = {}
    for e in edges:
        key = "/".join(e["pair"])
        r = report.setdefault(key, {})
        r[e["kind"]] = r.get(e["kind"], 0) + 1
    print(json.dumps(report, indent=2))
    (P / "boundary-summary.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    source = ROOT / "output/pose-depth-illustration/real/E_05/render-only/structure.svg"
    root = base_svg(source)
    ns = "{http://www.w3.org/2000/svg}"
    g = ET.SubElement(
        root,
        ns + "g",
        {
            "stroke": "currentColor",
            "fill": "none",
            "stroke-width": "1.8",
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
        },
    )
    lines = []
    for pair in sorted(set(tuple(e["pair"]) for e in edges)):
        group = [e for e in edges if tuple(e["pair"]) == pair and e["kind"] == "visible-occlusion"]
        for line in trace(group):
            if np.linalg.norm(np.diff(line, axis=0), axis=1).sum() < 3:
                continue
            line = cv2.approxPolyDP(line.astype(np.float32), 0.35, False).reshape(-1, 2)
            ET.SubElement(
                g,
                ns + "path",
                {"d": _rounded_command(tuple(map(tuple, line))), "data-regions": " / ".join(pair)},
            )
            lines.append({"pair": pair, "points": line.tolist()})
    svg = ET.tostring(root, encoding="unicode")
    (P / "ownership-structure.svg").write_text(svg, encoding="utf8")
    raster(svg, P / "ownership-structure.png")
    (P / "ownership-lines.json").write_text(json.dumps(lines, indent=2), encoding="utf8")
    diagnostic = base_svg(source)
    gg = ET.SubElement(diagnostic, ns + "g", {"fill": "none", "stroke-width": "1.2"})
    for kind, color in [
        ("visible-occlusion", "#08794c"),
        ("contact-or-intersection-unknown", "#cc2639"),
        ("connected-surface", "#aaaaaa"),
    ]:
        for pair in sorted(set(tuple(e["pair"]) for e in edges)):
            for line in trace([e for e in edges if tuple(e["pair"]) == pair and e["kind"] == kind]):
                if len(line) < 3:
                    continue
                ET.SubElement(
                    gg,
                    ns + "path",
                    {"d": _rounded_command(tuple(map(tuple, line))), "stroke": color},
                )
    raster(ET.tostring(diagnostic, encoding="unicode"), P / "boundary-classification.png")
