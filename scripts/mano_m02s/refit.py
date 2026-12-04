"""Refit actual M/L/C/Z ink boundaries, with local separation bounds and no deletion."""

import re
from xml.etree import ElementTree as ET

import numpy as np
from bootstrap import ROOT  # noqa: F401
from curves import dense_line
from fingerspelling_asset_generator.contour_vectorizer import count_path_self_intersections
from scipy.spatial import cKDTree


def bezier(q, t):
    t = np.asarray(t)[:, None]
    return (
        (1 - t) ** 3 * q[0] + 3 * t * (1 - t) ** 2 * q[1] + 3 * t * t * (1 - t) * q[2] + t**3 * q[3]
    )


def decode(svg):
    paths = []
    for element in ET.fromstring(svg).iter():
        if element.tag.split("}")[-1] != "path":
            continue
        tokens = re.findall(r"[MLCZ]|-?\d+(?:\.\d+)?", element.attrib["d"])
        i = 0
        points = []
        commands = []
        while i < len(tokens):
            op = tokens[i]
            i += 1
            if op in ("M", "L"):
                q = np.array([float(tokens[i]), float(tokens[i + 1])]) * 2
                i += 2
                if op == "M":
                    points = [q]
                    commands = ["M " + ",".join(map(str, q))]
                else:
                    points.append(q)
                    commands.append("L " + ",".join(map(str, q)))
            elif op == "C":
                q = np.vstack([points[-1], np.asarray(tokens[i : i + 6], float).reshape(3, 2) * 2])
                i += 6
                n = max(3, int(np.linalg.norm(np.diff(q, axis=0), axis=1).sum() / 0.15) + 1)
                points.extend(bezier(q, np.linspace(0, 1, n))[1:])
                commands.append("C " + " ".join(f"{p[0]},{p[1]}" for p in q[1:]))
            elif op == "Z":
                points.append(points[0])
                commands.append("Z")
                p = dense_line(np.asarray(points), 0.25)[:-1]
                paths.append((p, " ".join(commands)))
            else:
                raise ValueError("Unsupported command; cannot silently reinterpret SVG")
    return paths


def local_limits(paths, cap, fraction):
    points = np.vstack([p for p, _ in paths])
    ids = np.concatenate([np.full(len(p), i) for i, (p, _) in enumerate(paths)])
    local = np.concatenate([np.arange(len(p)) for p, _ in paths])
    sizes = np.array([len(p) for p, _ in paths])
    distance, index = cKDTree(points).query(points, k=min(96, len(points)))
    arc = np.abs(local[:, None] - local[index])
    arc = np.minimum(arc, sizes[ids[:, None]] - arc)
    same = ids[:, None] == ids[index]
    # Do not mistake consecutive points of the same boundary for an opposing edge.
    exempt = same & (arc < np.maximum(3, np.minimum(16, sizes[ids, None] * 0.22)))
    separation = np.min(np.where(exempt, np.inf, distance), axis=1)
    limits = np.minimum(cap, np.maximum(0.025, separation * fraction))
    return np.split(limits, np.cumsum(sizes)[:-1])


def unit(p):
    return p / max(float(np.linalg.norm(p)), 1e-12)


def fit_closed(points, limits):
    p = np.asarray(points)
    n = len(p)
    tangents = np.array([unit(p[(i + 2) % n] - p[(i - 2) % n]) for i in range(n)])
    pp = np.vstack([p, p[0]])
    ll = np.r_[limits, limits[0]]
    tangents = np.vstack([tangents, tangents[0]])
    segments = []

    def recurse(a, b):
        x = pp[a : b + 1]
        tol = ll[a : b + 1]
        length = np.linalg.norm(np.diff(x, axis=0), axis=1)
        u = np.r_[0, np.cumsum(length)]
        u /= max(u[-1], 1e-10)
        t0, t1 = tangents[a], tangents[b]
        b1 = 3 * u * (1 - u) ** 2
        b2 = 3 * u * u * (1 - u)
        rest = (
            x - (1 - u * u * (3 - 2 * u))[:, None] * x[0] - (u * u * (3 - 2 * u))[:, None] * x[-1]
        )
        mat = np.stack([b1[:, None] * t0, -b2[:, None] * t1], axis=2).reshape(-1, 2)
        handles = np.linalg.lstsq(mat, rest.reshape(-1), rcond=None)[0]
        chord = np.linalg.norm(x[-1] - x[0])
        if np.any(handles < 0) or np.any(handles > max(length.sum(), chord) * 2):
            handles = np.array([chord / 3, chord / 3])
        q = np.vstack([x[0], x[0] + handles[0] * t0, x[-1] - handles[1] * t1, x[-1]])
        delta = np.linalg.norm(bezier(q, u) - x, axis=1) / tol
        if delta.max() <= 1 or b - a <= 2:
            samples = bezier(q, np.linspace(0, 1, max(12, int(length.sum() * 8))))
            dist, ix = cKDTree(x).query(samples)
            # Sampling adds <=0.125 px discretization; exact matched-point bound above remains.
            reverse = dist - np.minimum(0.13, tol[ix] * 0.5)
            if (reverse <= tol[ix]).all() or b - a <= 2:
                segments.append(q)
                return
        split = a + int(np.argmax(delta[1:-1])) + 1
        if split <= a or split >= b:
            split = (a + b) // 2
        recurse(a, split)
        recurse(split, b)

    breaks = np.unique(np.linspace(0, n, 5, dtype=int))
    for a, b in zip(breaks[:-1], breaks[1:], strict=True):
        recurse(a, b)
    dense = np.vstack(
        [
            bezier(
                q,
                np.linspace(
                    0, 1, max(8, int(np.linalg.norm(np.diff(q, axis=0), axis=1).sum() * 8))
                ),
            )[:-1]
            for q in segments
        ]
    )
    tree = cKDTree(p)
    dist, ix = tree.query(dense)
    crossings = count_path_self_intersections(tuple(map(tuple, np.vstack([dense, dense[0]]))))
    reverse_ratio = np.max(np.maximum(0, dist - 0.13) / limits[ix])
    forward = float(cKDTree(dense).query(p)[0].max())
    info = {
        "segments": len(segments),
        "sampled_self_crossings": int(crossings),
        "max_reverse_bound_ratio": float(reverse_ratio),
        "max_forward_sample_distance": forward,
        "limit_min": float(limits.min()),
        "limit_max": float(limits.max()),
    }
    if crossings or reverse_ratio > 1.05:
        return None, info
    text = f"M {segments[0][0, 0]:.5f},{segments[0][0, 1]:.5f}"
    text += "".join(" C " + " ".join(f"{x:.5f},{y:.5f}" for x, y in q[1:]) for q in segments) + " Z"
    return text, info
