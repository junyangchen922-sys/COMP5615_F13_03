"""Semantic hand-surface details anchored to a posed triangle mesh."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from .hand_asset import SurfacePoint
from .mesh_deform import DeformedHandMesh

HandSide = Literal["left", "right"]
SurfaceName = Literal["palm", "dorsal"]
DetailKind = Literal["joint-crease", "palm-crease", "dorsal-knuckle", "nail", "wrist-crease"]
DetailVisibility = Literal["palm-facing", "dorsal-facing"]
Point2 = tuple[float, float]
Polyline = tuple[Point2, ...]

SURFACE_DETAIL_PROFILE = "surface-hand-details-v2"


@dataclass(frozen=True, slots=True)
class SurfaceCurve:
    curve_id: str
    side: HandSide
    surface: SurfaceName
    kind: DetailKind
    anchors: tuple[SurfacePoint, ...]
    visibility: DetailVisibility
    priority: int


@dataclass(frozen=True, slots=True)
class DeformedSurfaceCurve:
    curve_id: str
    side: HandSide
    surface: SurfaceName
    kind: DetailKind
    points: NDArray[np.float64]
    visibility: DetailVisibility
    priority: int


@dataclass(frozen=True, slots=True)
class SurfaceDetailProfile:
    profile_id: str = SURFACE_DETAIL_PROFILE
    facing_threshold: float = 0.08
    minimum_fragment_length: float = 2.25
    projection_samples_per_unit: float = 4.0
    closest_face_candidates: int = 96


DEFAULT_SURFACE_DETAIL_PROFILE = SurfaceDetailProfile()
_SURFACE_CURVE_CACHE: dict[
    tuple[int, HandSide, SurfaceDetailProfile], tuple[SurfaceCurve, ...]
] = {}


def palm_normal(landmarks: NDArray[np.float64], side: HandSide) -> NDArray[np.float64]:
    """Return the outward palm normal using the runtime hand convention."""
    points = np.asarray(landmarks, dtype=np.float64)
    if points.shape != (21, 3) or not np.all(np.isfinite(points)):
        raise ValueError("hand landmarks must have shape (21, 3) and be finite")
    value = np.cross(points[5] - points[0], points[17] - points[0])
    if side == "right":
        value = -value
    length = float(np.linalg.norm(value))
    if length <= 1e-12:
        raise ValueError(f"{side} palm normal is degenerate")
    return value / length


def build_surface_curves(
    side: HandSide,
    landmarks: NDArray[np.float64],
    mesh: DeformedHandMesh,
    profile: SurfaceDetailProfile = DEFAULT_SURFACE_DETAIL_PROFILE,
) -> tuple[SurfaceCurve, ...]:
    """Create semantic curves and anchor every sample to the posed mesh."""
    posed_points = np.asarray(landmarks, dtype=np.float64)
    source_mesh = mesh.source_mesh
    cache_key: tuple[int, HandSide, SurfaceDetailProfile] | None = None
    if source_mesh is not None and source_mesh.rest_landmarks is not None:
        cache_key = (int(source_mesh.vertices.ctypes.data), side, profile)
        cached = _SURFACE_CURVE_CACHE.get(cache_key)
        if cached is not None:
            return cached
        points = np.asarray(source_mesh.rest_landmarks, dtype=np.float64)
        reference_vertices = source_mesh.vertices
        face_regions = source_mesh.face_regions
    else:
        points = posed_points
        reference_vertices = mesh.vertices
        face_regions = ()
    normal = palm_normal(points, side)
    across = _unit(points[5] - points[17])
    along = _unit(points[9] - points[0])
    candidates: list[
        tuple[str, SurfaceName, DetailKind, NDArray[np.float64], DetailVisibility, int]
    ] = []

    fingers = (
        ("thumb", (1, 2, 3, 4)),
        ("index", (5, 6, 7, 8)),
        ("middle", (9, 10, 11, 12)),
        ("ring", (13, 14, 15, 16)),
        ("pinky", (17, 18, 19, 20)),
    )
    for finger, chain in fingers:
        for offset, joint_index in enumerate(chain[1:-1], start=1):
            previous, center, following = (
                points[chain[offset - 1]],
                points[joint_index],
                points[chain[offset + 1]],
            )
            tangent = _unit(following - previous)
            crease_axis = np.cross(normal, tangent)
            if float(np.linalg.norm(crease_axis)) <= 1e-9:
                crease_axis = across
            else:
                crease_axis = _unit(crease_axis)
            segment = min(
                float(np.linalg.norm(center - previous)),
                float(np.linalg.norm(following - center)),
            )
            half_width = max(0.0018, segment * (0.25 if finger == "thumb" else 0.31))
            curve = _quadratic_samples(
                center - crease_axis * half_width,
                center - tangent * segment * 0.04,
                center + crease_axis * half_width,
                7,
            )
            label = "pip" if offset == 1 else "dip"
            candidates.append(
                (
                    f"{side}-{finger}-{label}-crease",
                    "palm",
                    "joint-crease",
                    curve,
                    "palm-facing",
                    70,
                )
            )

    palm_center = points[0] * 0.45 + points[9] * 0.55
    palm_half_width = float(np.linalg.norm(points[5] - points[17])) * 0.26
    candidates.extend(
        [
            (
                f"{side}-central-palm-crease",
                "palm",
                "palm-crease",
                _quadratic_samples(
                    palm_center + across * palm_half_width,
                    palm_center - along * palm_half_width * 0.12,
                    palm_center - across * palm_half_width,
                    11,
                ),
                "palm-facing",
                85,
            ),
            (
                f"{side}-thenar-crease",
                "palm",
                "palm-crease",
                _quadratic_samples(
                    points[0] * 0.60 + points[1] * 0.40,
                    points[0] * 0.38 + points[2] * 0.32 + points[9] * 0.30,
                    points[0] * 0.28 + points[9] * 0.72,
                    11,
                ),
                "palm-facing",
                90,
            ),
            (
                f"{side}-wrist-crease",
                "palm",
                "wrist-crease",
                _quadratic_samples(
                    points[0] - across * palm_half_width * 0.55 + along * 0.006,
                    points[0] + along * 0.004,
                    points[0] + across * palm_half_width * 0.55 + along * 0.006,
                    7,
                ),
                "palm-facing",
                45,
            ),
        ]
    )

    for finger, chain in fingers[1:]:
        center = points[chain[0]] * 0.35 + points[chain[1]] * 0.65
        axis = _unit(points[chain[1]] - points[chain[0]])
        width_axis = np.cross(normal, axis)
        if float(np.linalg.norm(width_axis)) <= 1e-9:
            width_axis = across
        else:
            width_axis = _unit(width_axis)
        width = float(np.linalg.norm(points[chain[1]] - points[chain[0]])) * 0.22
        candidates.append(
            (
                f"{side}-{finger}-dorsal-knuckle",
                "dorsal",
                "dorsal-knuckle",
                _quadratic_samples(
                    center - width_axis * width,
                    center - axis * width * 0.12,
                    center + width_axis * width,
                    7,
                ),
                "dorsal-facing",
                60,
            )
        )

    for finger, chain in fingers:
        dip, tip = points[chain[-2]], points[chain[-1]]
        axis = _unit(tip - dip)
        width_axis = np.cross(normal, axis)
        if float(np.linalg.norm(width_axis)) <= 1e-9:
            width_axis = across
        else:
            width_axis = _unit(width_axis)
        length = float(np.linalg.norm(tip - dip))
        center = dip * 0.38 + tip * 0.62
        width = length * (0.18 if finger == "thumb" else 0.15)
        candidates.append(
            (
                f"{side}-{finger}-nail",
                "dorsal",
                "nail",
                _quadratic_samples(
                    center - width_axis * width,
                    center + axis * length * 0.08,
                    center + width_axis * width,
                    9,
                ),
                "dorsal-facing",
                50,
            )
        )

    triangles = reference_vertices[mesh.faces]
    face_normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    face_lengths = np.linalg.norm(face_normals, axis=1)
    valid_faces = face_lengths > 1e-12
    face_normals[valid_faces] /= face_lengths[valid_faces, None]
    alignment = face_normals @ normal
    valid_indices = np.flatnonzero(valid_faces)
    surface_faces = {
        "palm": np.flatnonzero(valid_faces & (alignment > 0.05)),
        "dorsal": np.flatnonzero(valid_faces & (alignment < -0.05)),
    }
    for surface in ("palm", "dorsal"):
        if len(surface_faces[surface]) == 0:
            surface_faces[surface] = valid_indices
    surface_centroids = {
        surface: triangles[indices].mean(axis=1) for surface, indices in surface_faces.items()
    }
    result = tuple(
        SurfaceCurve(
            curve_id,
            side,
            surface,
            kind,
            tuple(
                _anchor_point(
                    sample,
                    triangles,
                    *_region_candidates(
                        curve_id,
                        kind,
                        surface_faces[surface],
                        surface_centroids[surface],
                        face_regions,
                    ),
                    profile.closest_face_candidates,
                )
                for sample in curve
            ),
            visibility,
            priority,
        )
        for curve_id, surface, kind, curve, visibility, priority in candidates
    )
    if cache_key is not None:
        _SURFACE_CURVE_CACHE[cache_key] = result
    return result


def deform_surface_curves(
    curves: tuple[SurfaceCurve, ...], mesh: DeformedHandMesh
) -> tuple[DeformedSurfaceCurve, ...]:
    """Evaluate barycentric anchors on the supplied mesh."""
    result: list[DeformedSurfaceCurve] = []
    for curve in curves:
        samples = []
        for anchor in curve.anchors:
            triangle = mesh.vertices[mesh.faces[anchor.triangle]]
            samples.append(np.asarray(anchor.barycentric, dtype=np.float64) @ triangle)
        values = np.asarray(samples, dtype=np.float64)
        values.setflags(write=False)
        result.append(
            DeformedSurfaceCurve(
                curve.curve_id,
                curve.side,
                curve.surface,
                curve.kind,
                values,
                curve.visibility,
                curve.priority,
            )
        )
    return tuple(result)


def select_visible_details(
    curves: tuple[DeformedSurfaceCurve, ...],
    palm_facing_score: float,
    profile: SurfaceDetailProfile = DEFAULT_SURFACE_DETAIL_PROFILE,
) -> tuple[DeformedSurfaceCurve, ...]:
    """Select palm or dorsal semantics from the current camera-facing score."""
    if not math.isfinite(palm_facing_score):
        raise ValueError("palm-facing score must be finite")
    if palm_facing_score > profile.facing_threshold:
        visibility = "palm-facing"
    elif palm_facing_score < -profile.facing_threshold:
        visibility = "dorsal-facing"
    else:
        return tuple(
            sorted(
                (curve for curve in curves if curve.kind == "joint-crease"),
                key=lambda curve: (-curve.priority, curve.curve_id),
            )
        )
    return tuple(
        sorted(
            (curve for curve in curves if curve.visibility == visibility),
            key=lambda curve: (-curve.priority, curve.curve_id),
        )
    )


def clip_detail_paths(
    paths: tuple[Polyline, ...],
    mask: NDArray[np.uint8],
    view_box: tuple[float, float, float, float],
    *,
    pixels_per_unit: int = 4,
    minimum_fragment_length: float = 1.5,
    samples_per_unit: float = 4.0,
) -> tuple[Polyline, ...]:
    """Clip projected polylines to a hand mask and remove tiny remnants."""
    fragments: list[Polyline] = []
    for path in paths:
        dense = _densify(path, samples_per_unit)
        current: list[Point2] = []
        for point in dense:
            if _inside(point, mask, view_box, pixels_per_unit):
                current.append(point)
            else:
                _append_fragment(fragments, current, minimum_fragment_length)
                current = []
        _append_fragment(fragments, current, minimum_fragment_length)
    return tuple(fragments)


def _region_candidates(
    curve_id: str,
    kind: DetailKind,
    accepted: NDArray[np.int64],
    centroids: NDArray[np.float64],
    face_regions: tuple[str, ...],
) -> tuple[NDArray[np.int64], NDArray[np.float64]]:
    """Keep a curve on its bind-pose anatomical region."""
    if not face_regions:
        return accepted, centroids
    region = "wrist" if kind == "wrist-crease" else "palm"
    for finger in ("thumb", "index", "middle", "ring", "pinky"):
        if f"-{finger}-" in curve_id:
            region = finger
            break
    labels = np.asarray(face_regions, dtype=object)
    keep = labels[accepted] == region
    if not np.any(keep) and region == "wrist":
        keep = labels[accepted] == "palm"
    if not np.any(keep):
        return accepted, centroids
    return accepted[keep], centroids[keep]


def _anchor_point(
    point: NDArray[np.float64],
    triangles: NDArray[np.float64],
    accepted: NDArray[np.int64],
    centroids: NDArray[np.float64],
    candidate_count: int,
) -> SurfacePoint:
    distances = np.sum((centroids - point) ** 2, axis=1)
    count = min(candidate_count, len(accepted))
    shortlist = accepted[np.argpartition(distances, count - 1)[:count]]
    best_face = int(shortlist[0])
    best_barycentric = np.asarray([1.0, 0.0, 0.0])
    best_distance = math.inf
    for face_index in shortlist:
        closest, barycentric = _closest_point_triangle(point, triangles[face_index])
        distance = float(np.sum((closest - point) ** 2))
        if distance < best_distance:
            best_face = int(face_index)
            best_barycentric = barycentric
            best_distance = distance
    values = tuple(float(value) for value in best_barycentric)
    return SurfacePoint(best_face, values)  # type: ignore[arg-type]


def _closest_point_triangle(
    point: NDArray[np.float64], triangle: NDArray[np.float64]
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    a, b, c = triangle
    ab, ac, ap = b - a, c - a, point - a
    d1, d2 = float(ab @ ap), float(ac @ ap)
    if d1 <= 0.0 and d2 <= 0.0:
        return a, np.asarray([1.0, 0.0, 0.0])
    bp = point - b
    d3, d4 = float(ab @ bp), float(ac @ bp)
    if d3 >= 0.0 and d4 <= d3:
        return b, np.asarray([0.0, 1.0, 0.0])
    vc = d1 * d4 - d3 * d2
    if vc <= 0.0 and d1 >= 0.0 and d3 <= 0.0:
        v = d1 / (d1 - d3)
        return a + v * ab, np.asarray([1.0 - v, v, 0.0])
    cp = point - c
    d5, d6 = float(ab @ cp), float(ac @ cp)
    if d6 >= 0.0 and d5 <= d6:
        return c, np.asarray([0.0, 0.0, 1.0])
    vb = d5 * d2 - d1 * d6
    if vb <= 0.0 and d2 >= 0.0 and d6 <= 0.0:
        w = d2 / (d2 - d6)
        return a + w * ac, np.asarray([1.0 - w, 0.0, w])
    va = d3 * d6 - d5 * d4
    if va <= 0.0 and (d4 - d3) >= 0.0 and (d5 - d6) >= 0.0:
        w = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        return b + w * (c - b), np.asarray([0.0, 1.0 - w, w])
    denominator = 1.0 / (va + vb + vc)
    v, w = vb * denominator, vc * denominator
    return a + ab * v + ac * w, np.asarray([1.0 - v - w, v, w])


def _quadratic_samples(
    start: NDArray[np.float64],
    control: NDArray[np.float64],
    end: NDArray[np.float64],
    count: int,
) -> NDArray[np.float64]:
    t = np.linspace(0.0, 1.0, count)[:, None]
    return (1.0 - t) ** 2 * start + 2.0 * (1.0 - t) * t * control + t**2 * end


def _unit(value: NDArray[np.float64]) -> NDArray[np.float64]:
    length = float(np.linalg.norm(value))
    if not math.isfinite(length) or length <= 1e-12:
        raise ValueError("surface-detail direction must be finite and non-zero")
    return value / length


def _densify(path: Polyline, samples_per_unit: float) -> Polyline:
    if len(path) < 2:
        return path
    result: list[Point2] = [path[0]]
    for start, end in zip(path, path[1:], strict=False):
        distance = math.dist(start, end)
        steps = max(1, math.ceil(distance * samples_per_unit))
        result.extend(
            (
                start[0] + (end[0] - start[0]) * step / steps,
                start[1] + (end[1] - start[1]) * step / steps,
            )
            for step in range(1, steps + 1)
        )
    return tuple(result)


def _inside(
    point: Point2,
    mask: NDArray[np.uint8],
    view_box: tuple[float, float, float, float],
    pixels_per_unit: int,
) -> bool:
    left, top, _, _ = view_box
    x = int(round((point[0] - left) * pixels_per_unit))
    y = int(round((point[1] - top) * pixels_per_unit))
    return 0 <= x < mask.shape[1] and 0 <= y < mask.shape[0] and mask[y, x] != 0


def _append_fragment(output: list[Polyline], points: list[Point2], minimum_length: float) -> None:
    if len(points) < 2:
        return
    length = sum(math.dist(a, b) for a, b in zip(points, points[1:], strict=False))
    if length >= minimum_length:
        output.append(tuple(points))
