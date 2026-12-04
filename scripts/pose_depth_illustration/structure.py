"""Geometry-derived visible structural curves for the illustration sample profile.

No pose name, projected control-point template, or traced drawing is used.
"""

from __future__ import annotations

import math
from collections import defaultdict

import numpy as np


def depth_buffer(projected, vertices, faces, direction, view_box, resolution=3):
    left, top, width, height = view_box
    depth = np.full(
        (math.ceil(height * resolution), math.ceil(width * resolution)), np.inf, np.float64
    )
    xy = (projected - np.array([left, top])) * resolution
    z = vertices @ direction
    for face in faces:
        p = xy[face]
        values = z[face]
        lo = np.maximum(np.floor(p.min(axis=0)).astype(int), 0)
        hi = np.minimum(np.ceil(p.max(axis=0)).astype(int), np.array(depth.shape[::-1]) - 1)
        if np.any(hi < lo):
            continue
        denominator = (p[1, 1] - p[2, 1]) * (p[0, 0] - p[2, 0]) + (p[2, 0] - p[1, 0]) * (
            p[0, 1] - p[2, 1]
        )
        if abs(denominator) < 1e-10:
            continue
        yy, xx = np.mgrid[lo[1] : hi[1] + 1, lo[0] : hi[0] + 1]
        a = (
            (p[1, 1] - p[2, 1]) * (xx - p[2, 0]) + (p[2, 0] - p[1, 0]) * (yy - p[2, 1])
        ) / denominator
        b = (
            (p[2, 1] - p[0, 1]) * (xx - p[2, 0]) + (p[0, 0] - p[2, 0]) * (yy - p[2, 1])
        ) / denominator
        c = 1 - a - b
        inside = (a >= -1e-6) & (b >= -1e-6) & (c >= -1e-6)
        interpolated = a * values[0] + b * values[1] + c * values[2]
        region = depth[lo[1] : hi[1] + 1, lo[0] : hi[0] + 1]
        np.minimum(region, np.where(inside, interpolated, np.inf), out=region)
    return depth


def silhouette_chains(vertices, faces, direction):
    tri = vertices[faces]
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]) @ direction
    adjacent = defaultdict(list)
    for i, face in enumerate(faces):
        for a, b in zip(face, np.roll(face, -1), strict=True):
            adjacent[tuple(sorted((int(a), int(b))))].append(i)
    edges = [
        edge for edge, fs in adjacent.items() if len(fs) == 2 and normal[fs[0]] * normal[fs[1]] < 0
    ]
    graph = defaultdict(set)
    for a, b in edges:
        graph[a].add(b)
        graph[b].add(a)
    remaining = set(edges)
    paths = []
    while remaining:
        first = min(remaining)
        start = next((v for v in first if len(graph[v]) != 2), first[0])
        current = start
        path = [start]
        while True:
            candidates = sorted(
                v for v in graph[current] if tuple(sorted((current, v))) in remaining
            )
            if not candidates:
                break
            nxt = candidates[0]
            remaining.remove(tuple(sorted((current, nxt))))
            path.append(nxt)
            current = nxt
            if current == start:
                break
        if len(path) > 2:
            paths.append(np.array(path, dtype=int))
    return paths


def visible_structure(
    projected, mesh, direction, combined_depth, own_depth, view_box, resolution=3
):
    import cv2

    mask = np.asarray(np.isfinite(own_depth), np.uint8)
    inside_distance = cv2.distanceTransform(mask, cv2.DIST_L2, 5) / resolution
    retained = []
    labels = np.full(len(mesh.vertices), "unknown", dtype=object)
    if mesh.source_mesh is not None and mesh.source_mesh.face_regions:
        labels[mesh.faces.ravel()] = np.repeat(mesh.source_mesh.face_regions, 3)
    candidates = 0
    for indices in silhouette_chains(mesh.vertices, mesh.faces, direction):
        xy = projected[indices]
        zz = mesh.vertices[indices] @ direction
        points = []
        depths = []
        regions = []
        for segment_index, (p, q, z0, z1) in enumerate(zip(xy, xy[1:], zz, zz[1:], strict=False)):
            n = max(2, int(np.linalg.norm(q - p) * 4))
            t = np.linspace(0, 1, n, endpoint=False)
            points.extend(p + (q - p) * t[:, None])
            depths.extend(z0 + (z1 - z0) * t)
            regions.extend([labels[indices[segment_index]]] * n)
        if not points:
            continue
        candidates += 1
        points = np.array(points)
        depths = np.array(depths)
        pixels = np.rint((points - np.array(view_box[:2])) * resolution).astype(int)
        valid = (
            (pixels[:, 0] >= 0)
            & (pixels[:, 0] < combined_depth.shape[1])
            & (pixels[:, 1] >= 0)
            & (pixels[:, 1] < combined_depth.shape[0])
        )
        px = np.clip(pixels[:, 0], 0, combined_depth.shape[1] - 1)
        py = np.clip(pixels[:, 1], 0, combined_depth.shape[0] - 1)
        # The mask is only a duplicate-outer-line filter; true visibility uses depth.
        nearest_error = np.full(len(points), np.inf)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                local = combined_depth[
                    np.clip(py + dy, 0, combined_depth.shape[0] - 1),
                    np.clip(px + dx, 0, combined_depth.shape[1] - 1),
                ]
                nearest_error = np.minimum(nearest_error, np.abs(depths - local))
        depth_visible = valid & (nearest_error < 0.0015)
        valid = depth_visible & (inside_distance[py, px] > 1.05)
        # Bridge sub-pixel visibility sampling holes, never anatomical occlusion gaps.
        valid = (
            cv2.morphologyEx(
                valid.astype(np.uint8)[None, :], cv2.MORPH_CLOSE, np.ones((1, 3), np.uint8)
            )[0]
            > 0
        )
        breaks = np.flatnonzero(np.diff(np.r_[False, valid, False]))
        for a, b in zip(breaks[::2], breaks[1::2], strict=True):
            part = points[a:b]
            if len(part) < 3:
                continue
            length = np.linalg.norm(np.diff(part, axis=0), axis=1).sum()
            if length < 5.0:
                continue
            endpoint_inset = min(
                inside_distance[py[a], px[a]], inside_distance[py[b - 1], px[b - 1]]
            )
            # Classify a short interior rim by actual foreground/background
            # depth on opposite sides, instead of rejecting every isolated rim.
            tangents = np.gradient(part, axis=0)
            tangents /= np.maximum(np.linalg.norm(tangents, axis=1)[:, None], 1e-9)
            across = np.column_stack([-tangents[:, 1], tangents[:, 0]])
            sample_z = []
            for sign in (-1, 1):
                qp = np.rint(
                    (part + sign * across * 1.0 - np.array(view_box[:2])) * resolution
                ).astype(int)
                sample_z.append(
                    combined_depth[
                        np.clip(qp[:, 1], 0, combined_depth.shape[0] - 1),
                        np.clip(qp[:, 0], 0, combined_depth.shape[1] - 1),
                    ]
                )
            finite_pair = np.isfinite(sample_z[0]) & np.isfinite(sample_z[1])
            jumps = np.zeros(len(part))
            jumps[finite_pair] = np.abs(sample_z[0][finite_pair] - sample_z[1][finite_pair])
            digit_region = (
                np.mean(np.isin(np.array(regions[a:b]), ["index", "middle", "ring", "pinky"])) > 0.7
            )
            occlusion_rim = digit_region and np.mean(jumps > 0.002) > 0.25
            extent = float(np.linalg.norm(np.ptp(part, axis=0)))
            if extent < 1.5 or (length > 2.8 * extent and not occlusion_rim):
                continue  # folded-back narrow groove loops are not finger edges
            if length < 10.0 and endpoint_inset > 2.0 and not occlusion_rim:
                # An isolated short grazing patch cannot explain a finger boundary.
                # Keep short lines connected to the silhouette, and long internal folds.
                continue
            # The outer-duplicate inset previously chopped off the connecting
            # end of a real finger boundary. Extend only along its existing
            # mesh chain, for <=1.25 SVG units, while depth-visible. This
            # neither bridges occluded gaps nor invents inter-finger seams.
            aa, bb = a, b
            while (
                aa > 0
                and depth_visible[aa - 1]
                and np.linalg.norm(points[aa - 1] - points[a]) <= 1.25
            ):
                aa -= 1
            while (
                bb < len(points)
                and depth_visible[bb]
                and np.linalg.norm(points[bb] - points[b - 1]) <= 1.25
            ):
                bb += 1
            part = points[aa:bb]
            reduced = cv2.approxPolyDP(part.astype(np.float32), 0.22, False).reshape(-1, 2)
            retained.append(tuple((float(x), float(y)) for x, y in reduced))
    return tuple(retained), {
        "silhouette_candidates": candidates,
        "visible_structural_paths": len(retained),
        "depth_method": "barycentric-triangle-zbuffer-v1",
        "endpoint_policy": "same-silhouette-chain-visible-extension-at-most-1.25",
    }
