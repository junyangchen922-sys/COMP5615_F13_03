"""Deterministic contour cleanup and bounded-error cubic Bézier fitting."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

Point2 = tuple[float, float]
Polyline = tuple[Point2, ...]
Winding = Literal["clockwise-screen"]


class ContourVectorizationError(ValueError):
    """Raised when a contour cannot satisfy the vector export contract."""


@dataclass(frozen=True, slots=True)
class ContourProfile:
    profile_id: str
    max_fit_error: float
    minimum_fragment_length: float
    collinear_error: float
    protected_turn_deg: float
    maximum_section_points: int
    outer_stroke_width: float
    detail_stroke_width: float
    flatten_step: float


DEFAULT_CONTOUR_PROFILE = ContourProfile(
    profile_id="semantic-bezier-contour-v1",
    max_fit_error=0.75,
    minimum_fragment_length=1.5,
    collinear_error=0.04,
    protected_turn_deg=38.0,
    maximum_section_points=18,
    outer_stroke_width=2.8,
    detail_stroke_width=1.35,
    flatten_step=0.5,
)


@dataclass(frozen=True, slots=True)
class CubicBezier:
    start: Point2
    control1: Point2
    control2: Point2
    end: Point2


@dataclass(frozen=True, slots=True)
class ContourSection:
    start_index: int
    end_index: int
    feature: str
    points: Polyline


@dataclass(frozen=True, slots=True)
class VectorPath:
    path_id: str
    segments: tuple[CubicBezier, ...]
    closed: bool
    winding: Winding
    source_point_count: int
    max_fit_error: float
    fallback_used: bool


@dataclass(frozen=True, slots=True)
class VectorPathValidation:
    path_id: str
    closed: bool
    self_intersection_count: int
    maximum_source_error: float
    minimum_segment_length: float
    valid: bool


def clean_mask_contours(
    contours: tuple[Polyline, ...],
    profile: ContourProfile = DEFAULT_CONTOUR_PROFILE,
) -> tuple[Polyline, ...]:
    """Normalize closed contours and remove only low-curvature raster noise."""
    _validate_profile(profile)
    cleaned: list[Polyline] = []
    for contour in contours:
        points = _open_points(contour)
        if len(points) < 3:
            continue
        points = _deduplicate(points)
        if len(points) < 3:
            continue
        changed = True
        while changed and len(points) > 3:
            changed = False
            keep: list[Point2] = []
            for index, point in enumerate(points):
                previous = points[index - 1]
                following = points[(index + 1) % len(points)]
                distance = _point_segment_distance(point, previous, following)
                turn = _turn_degrees(previous, point, following)
                if distance <= profile.collinear_error and turn <= 12.0:
                    changed = True
                    continue
                keep.append(point)
            if len(keep) < 3:
                break
            points = keep
        if len(points) < 3:
            continue
        points = _rotate_to_stable_seam(tuple(points))
        if _signed_area(points) < 0.0:
            points = (points[0],) + tuple(reversed(points[1:]))
        cleaned.append(points + (points[0],))
    return tuple(
        sorted(
            cleaned,
            key=lambda line: (
                -abs(_signed_area(line[:-1])),
                line[0][0],
                line[0][1],
            ),
        )
    )


def split_at_semantic_features(
    contour: Polyline,
    profile: ContourProfile = DEFAULT_CONTOUR_PROFILE,
) -> tuple[ContourSection, ...]:
    """Split a closed outline at stable curvature and directional extrema."""
    points = _open_points(contour)
    if len(points) < 3:
        raise ContourVectorizationError("closed contour requires at least three points")
    features: dict[int, str] = {0: "stable-seam"}
    coordinates = np.asarray(points, dtype=np.float64)
    extrema = (
        (int(np.argmin(coordinates[:, 0])), "left-extreme"),
        (int(np.argmax(coordinates[:, 0])), "right-extreme"),
        (int(np.argmin(coordinates[:, 1])), "top-extreme"),
        (int(np.argmax(coordinates[:, 1])), "bottom-extreme"),
    )
    for index, label in extrema:
        features.setdefault(index, label)
    for index, point in enumerate(points):
        turn = _turn_degrees(points[index - 1], point, points[(index + 1) % len(points)])
        if turn >= profile.protected_turn_deg:
            features.setdefault(index, "curvature-feature")

    ordered = _merge_nearby_features(points, features, profile.minimum_fragment_length)
    ordered = _insert_section_limits(ordered, len(points), profile.maximum_section_points)
    sections: list[ContourSection] = []
    for offset, start in enumerate(ordered):
        end = ordered[(offset + 1) % len(ordered)]
        indices = _cyclic_indices(start, end, len(points))
        section_points = tuple(points[index] for index in indices)
        sections.append(
            ContourSection(
                start,
                end,
                features.get(start, "length-split"),
                section_points,
            )
        )
    return tuple(sections)


def fit_cubic_beziers(
    points: Polyline,
    max_error: float,
) -> tuple[CubicBezier, ...]:
    """Fit an open point sequence recursively with a bidirectional error bound."""
    if not math.isfinite(max_error) or max_error <= 0.0:
        raise ContourVectorizationError("max_error must be finite and positive")
    array = np.asarray(points, dtype=np.float64)
    if array.ndim != 2 or array.shape[1:] != (2,) or len(array) < 2:
        raise ContourVectorizationError("Bézier fitting requires at least two 2D points")
    if not np.all(np.isfinite(array)):
        raise ContourVectorizationError("Bézier input points must be finite")
    return tuple(_fit_recursive(array, max_error, 0))


def vectorize_contours(
    contours: tuple[Polyline, ...],
    *,
    side: Literal["left", "right"],
    profile: ContourProfile = DEFAULT_CONTOUR_PROFILE,
) -> tuple[VectorPath, ...]:
    """Convert ordered mask contours to validated, stable cubic paths."""
    cleaned = clean_mask_contours(contours, profile)
    if not cleaned:
        raise ContourVectorizationError("no usable contour remains after cleanup")
    paths: list[VectorPath] = []
    for contour_index, contour in enumerate(cleaned, start=1):
        sections = split_at_semantic_features(contour, profile)
        segments = tuple(
            segment
            for section in sections
            for segment in fit_cubic_beziers(section.points, profile.max_fit_error)
        )
        path = _make_path(
            f"{side}-bezier-contour-{contour_index:03d}",
            segments,
            contour,
            profile,
            fallback_used=False,
        )
        validation = validate_vector_path(path, contour, profile)
        if validation.self_intersection_count:
            segments = _linear_cubics(contour)
            path = _make_path(
                path.path_id,
                segments,
                contour,
                profile,
                fallback_used=True,
            )
            validation = validate_vector_path(path, contour, profile)
        if not validation.valid:
            raise ContourVectorizationError(
                f"{path.path_id} failed vector validation: "
                f"closed={validation.closed}, "
                f"intersections={validation.self_intersection_count}, "
                f"error={validation.maximum_source_error:.6f}"
            )
        paths.append(path)
    return tuple(paths)


def validate_vector_path(
    path: VectorPath,
    source: Polyline,
    profile: ContourProfile = DEFAULT_CONTOUR_PROFILE,
) -> VectorPathValidation:
    """Validate closure, self-intersection and source-to-curve error."""
    flattened = flatten_vector_path(path, profile.flatten_step)
    closed = path.closed and _distance(flattened[0], flattened[-1]) <= 1e-7
    intersections = count_path_self_intersections(flattened)
    maximum_error = _bidirectional_polyline_error(source, flattened)
    minimum_length = min(
        (_cubic_chord_length(segment) for segment in path.segments),
        default=0.0,
    )
    valid = (
        closed
        and intersections == 0
        and maximum_error <= profile.max_fit_error + 1e-7
        and bool(path.segments)
    )
    return VectorPathValidation(
        path.path_id,
        closed,
        intersections,
        maximum_error,
        minimum_length,
        valid,
    )


def validate_vector_paths(
    paths: tuple[VectorPath, ...],
    sources: tuple[Polyline, ...],
    profile: ContourProfile = DEFAULT_CONTOUR_PROFILE,
) -> tuple[VectorPathValidation, ...]:
    if len(paths) != len(sources):
        raise ContourVectorizationError("path and source contour counts must match")
    return tuple(
        validate_vector_path(path, source, profile)
        for path, source in zip(paths, sources, strict=True)
    )


def flatten_vector_path(path: VectorPath, maximum_step: float = 0.25) -> Polyline:
    """Sample a cubic path densely enough for deterministic QA and previews."""
    if not math.isfinite(maximum_step) or maximum_step <= 0.0:
        raise ContourVectorizationError("maximum_step must be finite and positive")
    points: list[Point2] = []
    for segment_index, segment in enumerate(path.segments):
        chord = _control_polygon_length(segment)
        steps = max(2, int(math.ceil(chord / maximum_step)))
        for sample_index in range(steps + 1):
            if segment_index and sample_index == 0:
                continue
            value = sample_index / steps
            point = _evaluate(segment, value)
            points.append((float(point[0]), float(point[1])))
    if path.closed and points and _distance(points[0], points[-1]) > 1e-9:
        points.append(points[0])
    return tuple(points)


def count_path_self_intersections(polyline: Polyline) -> int:
    """Count proper intersections using a deterministic uniform-grid broad phase."""
    segments = tuple(zip(polyline, polyline[1:], strict=False))
    if len(segments) < 3:
        return 0
    lengths = [_distance(start, end) for start, end in segments]
    positive = [length for length in lengths if length > 1e-9]
    if not positive:
        return 0
    cell_size = max(float(np.median(positive)) * 4.0, 0.5)
    points = np.asarray(polyline, dtype=np.float64)
    origin = np.min(points, axis=0)
    grid: dict[tuple[int, int], list[int]] = {}
    candidates: set[tuple[int, int]] = set()
    for index, (start, end) in enumerate(segments):
        minimum = np.floor((np.minimum(start, end) - origin) / cell_size).astype(np.int64)
        maximum = np.floor((np.maximum(start, end) - origin) / cell_size).astype(np.int64)
        for x_cell in range(int(minimum[0]), int(maximum[0]) + 1):
            for y_cell in range(int(minimum[1]), int(maximum[1]) + 1):
                cell = (x_cell, y_cell)
                for previous in grid.get(cell, ()):
                    candidates.add((previous, index))
                grid.setdefault(cell, []).append(index)

    closed = _distance(polyline[0], polyline[-1]) <= 1e-9
    count = 0
    for first_index, second_index in sorted(candidates):
        if second_index == first_index + 1:
            continue
        if closed and first_index == 0 and second_index == len(segments) - 1:
            continue
        if _proper_intersection(
            *segments[first_index],
            *segments[second_index],
        ):
            count += 1
    return count


def _make_path(
    path_id: str,
    segments: tuple[CubicBezier, ...],
    source: Polyline,
    profile: ContourProfile,
    *,
    fallback_used: bool,
) -> VectorPath:
    provisional = VectorPath(
        path_id,
        segments,
        True,
        "clockwise-screen",
        len(_open_points(source)),
        0.0,
        fallback_used,
    )
    flattened = flatten_vector_path(provisional, profile.flatten_step)
    error = _bidirectional_polyline_error(source, flattened)
    return VectorPath(
        path_id,
        segments,
        True,
        "clockwise-screen",
        len(_open_points(source)),
        error,
        fallback_used,
    )


def _fit_recursive(
    points: NDArray[np.float64],
    max_error: float,
    depth: int,
) -> list[CubicBezier]:
    if len(points) == 2:
        return [_linear_cubic(points[0], points[1])]
    parameters = _chord_parameters(points)
    tangent_start = _unit2(points[1] - points[0])
    tangent_end = _unit2(points[-1] - points[-2])
    chord = float(np.linalg.norm(points[-1] - points[0]))
    alpha = max(chord / 3.0, 1e-6)
    segment = CubicBezier(
        _tuple2(points[0]),
        _tuple2(points[0] + tangent_start * alpha),
        _tuple2(points[-1] - tangent_end * alpha),
        _tuple2(points[-1]),
    )
    point_errors = np.linalg.norm(
        np.asarray([_evaluate(segment, value) for value in parameters]) - points,
        axis=1,
    )
    curve_error = _curve_to_polyline_error(segment, points)
    maximum = max(float(np.max(point_errors)), curve_error)
    if maximum <= max_error:
        return [segment]
    if depth >= 24:
        return [_linear_cubic(points[index], points[index + 1]) for index in range(len(points) - 1)]
    split = int(np.argmax(point_errors))
    if split <= 0 or split >= len(points) - 1:
        split = len(points) // 2
    return _fit_recursive(points[: split + 1], max_error, depth + 1) + _fit_recursive(
        points[split:], max_error, depth + 1
    )


def _curve_to_polyline_error(
    segment: CubicBezier,
    points: NDArray[np.float64],
) -> float:
    maximum = 0.0
    for value in np.linspace(0.0, 1.0, 33):
        point = _evaluate(segment, float(value))
        maximum = max(maximum, _array_polyline_distance(point, points))
    return maximum


def _bidirectional_polyline_error(first: Polyline, second: Polyline) -> float:
    first_array = np.asarray(first, dtype=np.float64)
    second_array = np.asarray(second, dtype=np.float64)
    if len(first_array) < 2 or len(second_array) < 2:
        return math.inf
    maximum = 0.0
    for point in first_array:
        maximum = max(maximum, _array_polyline_distance(point, second_array))
    for point in second_array:
        maximum = max(maximum, _array_polyline_distance(point, first_array))
    return maximum


def _array_polyline_distance(
    point: NDArray[np.float64],
    polyline: NDArray[np.float64],
) -> float:
    starts = polyline[:-1]
    deltas = polyline[1:] - starts
    squared = np.einsum("ij,ij->i", deltas, deltas)
    relative = point - starts
    numerators = np.einsum("ij,ij->i", relative, deltas)
    parameters = np.divide(
        numerators,
        squared,
        out=np.zeros_like(numerators),
        where=squared > 1e-18,
    )
    parameters = np.clip(parameters, 0.0, 1.0)
    nearest = starts + parameters[:, np.newaxis] * deltas
    return float(np.min(np.linalg.norm(nearest - point, axis=1)))


def _linear_cubics(contour: Polyline) -> tuple[CubicBezier, ...]:
    return tuple(
        _linear_cubic(
            np.asarray(start, dtype=np.float64),
            np.asarray(end, dtype=np.float64),
        )
        for start, end in zip(contour, contour[1:], strict=False)
    )


def _linear_cubic(
    start: NDArray[np.float64],
    end: NDArray[np.float64],
) -> CubicBezier:
    delta = end - start
    return CubicBezier(
        _tuple2(start),
        _tuple2(start + delta / 3.0),
        _tuple2(start + delta * (2.0 / 3.0)),
        _tuple2(end),
    )


def _evaluate(segment: CubicBezier, value: float) -> NDArray[np.float64]:
    start = np.asarray(segment.start)
    control1 = np.asarray(segment.control1)
    control2 = np.asarray(segment.control2)
    end = np.asarray(segment.end)
    inverse = 1.0 - value
    return (
        inverse**3 * start
        + 3.0 * inverse**2 * value * control1
        + 3.0 * inverse * value**2 * control2
        + value**3 * end
    )


def _chord_parameters(points: NDArray[np.float64]) -> NDArray[np.float64]:
    distances = np.linalg.norm(np.diff(points, axis=0), axis=1)
    cumulative = np.concatenate((np.asarray([0.0]), np.cumsum(distances)))
    if cumulative[-1] <= 1e-12:
        raise ContourVectorizationError("point sequence has zero length")
    return cumulative / cumulative[-1]


def _merge_nearby_features(
    points: Polyline,
    features: dict[int, str],
    minimum_length: float,
) -> tuple[int, ...]:
    ordered = sorted(features)
    if len(ordered) <= 1:
        return tuple(ordered)
    changed = True
    while changed and len(ordered) > 1:
        changed = False
        kept: list[int] = []
        for index in ordered:
            if not kept:
                kept.append(index)
                continue
            distance = _cyclic_arc_length(points, kept[-1], index)
            if distance < minimum_length and index != 0:
                changed = True
                continue
            kept.append(index)
        if len(kept) > 1 and _cyclic_arc_length(points, kept[-1], kept[0]) < minimum_length:
            kept.pop()
            changed = True
        ordered = kept
    return tuple(ordered or [0])


def _insert_section_limits(
    features: tuple[int, ...],
    point_count: int,
    maximum_points: int,
) -> tuple[int, ...]:
    result: set[int] = set(features)
    ordered = tuple(sorted(features))
    for offset, start in enumerate(ordered):
        end = ordered[(offset + 1) % len(ordered)]
        indices = _cyclic_indices(start, end, point_count)
        if len(indices) <= maximum_points:
            continue
        chunks = math.ceil((len(indices) - 1) / (maximum_points - 1))
        for chunk in range(1, chunks):
            result.add(indices[round(chunk * (len(indices) - 1) / chunks)])
    return tuple(sorted(result))


def _cyclic_indices(start: int, end: int, count: int) -> tuple[int, ...]:
    if start < end:
        return tuple(range(start, end + 1))
    return tuple(range(start, count)) + tuple(range(0, end + 1))


def _cyclic_arc_length(points: Polyline, start: int, end: int) -> float:
    indices = _cyclic_indices(start, end, len(points))
    return sum(
        _distance(points[first], points[second])
        for first, second in zip(indices, indices[1:], strict=False)
    )


def _open_points(contour: Polyline) -> Polyline:
    points = tuple((float(point[0]), float(point[1])) for point in contour)
    if len(points) >= 2 and _distance(points[0], points[-1]) <= 1e-9:
        points = points[:-1]
    return points


def _deduplicate(points: Polyline) -> Polyline:
    result: list[Point2] = []
    for point in points:
        if not result or _distance(result[-1], point) > 1e-9:
            result.append(point)
    if len(result) > 1 and _distance(result[0], result[-1]) <= 1e-9:
        result.pop()
    return tuple(result)


def _rotate_to_stable_seam(points: Polyline) -> Polyline:
    index = min(range(len(points)), key=lambda item: (points[item][0], points[item][1]))
    return points[index:] + points[:index]


def _signed_area(points: Polyline) -> float:
    return 0.5 * sum(
        start[0] * end[1] - end[0] * start[1]
        for start, end in zip(points, points[1:] + points[:1], strict=True)
    )


def _turn_degrees(previous: Point2, point: Point2, following: Point2) -> float:
    incoming = np.asarray(point) - np.asarray(previous)
    outgoing = np.asarray(following) - np.asarray(point)
    left = _unit2(incoming)
    right = _unit2(outgoing)
    return math.degrees(math.acos(float(np.clip(np.dot(left, right), -1.0, 1.0))))


def _point_segment_distance(point: Point2, start: Point2, end: Point2) -> float:
    target = np.asarray(point, dtype=np.float64)
    first = np.asarray(start, dtype=np.float64)
    delta = np.asarray(end, dtype=np.float64) - first
    squared = float(np.dot(delta, delta))
    if squared <= 1e-18:
        return float(np.linalg.norm(target - first))
    parameter = float(np.dot(target - first, delta) / squared)
    parameter = min(1.0, max(0.0, parameter))
    return float(np.linalg.norm(target - (first + parameter * delta)))


def _proper_intersection(
    first_start: Point2,
    first_end: Point2,
    second_start: Point2,
    second_end: Point2,
    tolerance: float = 1e-9,
) -> bool:
    values = (
        _orientation(first_start, first_end, second_start),
        _orientation(first_start, first_end, second_end),
        _orientation(second_start, second_end, first_start),
        _orientation(second_start, second_end, first_end),
    )
    return values[0] * values[1] < -tolerance and values[2] * values[3] < -tolerance


def _orientation(start: Point2, end: Point2, point: Point2) -> float:
    return (end[0] - start[0]) * (point[1] - start[1]) - (end[1] - start[1]) * (point[0] - start[0])


def _control_polygon_length(segment: CubicBezier) -> float:
    return (
        _distance(segment.start, segment.control1)
        + _distance(segment.control1, segment.control2)
        + _distance(segment.control2, segment.end)
    )


def _cubic_chord_length(segment: CubicBezier) -> float:
    return _distance(segment.start, segment.end)


def _distance(first: Point2, second: Point2) -> float:
    return math.dist(first, second)


def _tuple2(value: NDArray[np.float64]) -> Point2:
    return float(value[0]), float(value[1])


def _unit2(value: NDArray[np.float64]) -> NDArray[np.float64]:
    length = float(np.linalg.norm(value))
    if not math.isfinite(length) or length <= 1e-12:
        raise ContourVectorizationError("contour direction must be finite and non-zero")
    return value / length


def _validate_profile(profile: ContourProfile) -> None:
    positive = (
        profile.max_fit_error,
        profile.minimum_fragment_length,
        profile.collinear_error,
        profile.outer_stroke_width,
        profile.detail_stroke_width,
        profile.flatten_step,
    )
    if any(not math.isfinite(value) or value <= 0.0 for value in positive):
        raise ContourVectorizationError("contour profile values must be positive")
    if not 0.0 < profile.protected_turn_deg < 180.0:
        raise ContourVectorizationError("protected turn must be between 0 and 180")
    if profile.maximum_section_points < 3:
        raise ContourVectorizationError("maximum section points must be at least three")
