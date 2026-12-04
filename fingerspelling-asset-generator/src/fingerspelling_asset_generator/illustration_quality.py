"""Deterministic, headless quality metrics for projected hand illustrations."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from typing import Any, cast

import cv2
import numpy as np
from numpy.typing import NDArray

from .contour_vectorizer import count_path_self_intersections
from .line_art_renderer import DetailLine, Point2, Polyline, ProjectedLineArt

QUALITY_SCHEMA = "fingerspelling-illustration-quality/1.0"
DEFAULT_RASTER_SIZE = 512
DEFAULT_SUPERSAMPLING = 4


@dataclass(frozen=True, slots=True)
class HandQualityMetrics:
    """Geometry and detail metrics for one projected hand."""

    contour_count: int
    contour_point_count: int
    closed_contour_count: int
    self_intersection_count: int
    detail_count: int
    joint_crease_count: int
    palm_crease_count: int
    detail_outside_mask_samples: int
    silhouette_area: float
    safe_margin: float
    bounds: tuple[float, float, float, float]
    clipped: bool


@dataclass(frozen=True, slots=True)
class IllustrationQualityReport:
    """Serializable baseline metrics for one projected two-hand illustration."""

    schema: str
    layout_profile: str
    view_box: tuple[float, float, float, float]
    scale: float
    left: HandQualityMetrics
    right: HandQualityMetrics
    overlap_area_ratio: float
    minimum_contour_distance: float
    total_self_intersections: int
    total_detail_outside_mask_samples: int
    clipped: bool

    def to_dict(self) -> dict[str, Any]:
        """Return a stable JSON-compatible representation with fixed precision."""
        return _rounded(asdict(self))

    def to_json(self) -> str:
        """Serialize deterministically for golden fixtures and manifests."""
        return (
            json.dumps(
                self.to_dict(),
                ensure_ascii=False,
                sort_keys=True,
                indent=2,
            )
            + "\n"
        )


def analyze_projected_line_art(
    line_art: ProjectedLineArt,
    *,
    pixels_per_unit: int = DEFAULT_SUPERSAMPLING,
) -> IllustrationQualityReport:
    """Measure geometry without Qt, a display server, or a GPU."""
    if pixels_per_unit <= 0:
        raise ValueError("pixels_per_unit must be positive")
    left_mask = _rasterize_contours(line_art.left, line_art.view_box, pixels_per_unit)
    right_mask = _rasterize_contours(line_art.right, line_art.view_box, pixels_per_unit)
    left = _hand_metrics(
        line_art.left,
        line_art.left_details,
        line_art.bounds["left"],
        line_art.clipped["left"],
        line_art.safe_area,
        line_art.view_box,
        left_mask,
        pixels_per_unit,
    )
    right = _hand_metrics(
        line_art.right,
        line_art.right_details,
        line_art.bounds["right"],
        line_art.clipped["right"],
        line_art.safe_area,
        line_art.view_box,
        right_mask,
        pixels_per_unit,
    )
    overlap = int(np.count_nonzero((left_mask != 0) & (right_mask != 0)))
    smaller_area = min(
        int(np.count_nonzero(left_mask)),
        int(np.count_nonzero(right_mask)),
    )
    overlap_ratio = overlap / smaller_area if smaller_area else 0.0
    self_intersections = left.self_intersection_count + right.self_intersection_count
    outside = left.detail_outside_mask_samples + right.detail_outside_mask_samples
    return IllustrationQualityReport(
        schema=QUALITY_SCHEMA,
        layout_profile=line_art.layout_profile,
        view_box=line_art.view_box,
        scale=line_art.scale,
        left=left,
        right=right,
        overlap_area_ratio=overlap_ratio,
        minimum_contour_distance=minimum_polyline_distance(line_art.left, line_art.right),
        total_self_intersections=self_intersections,
        total_detail_outside_mask_samples=outside,
        clipped=left.clipped or right.clipped,
    )


def rasterize_projected_line_art(
    line_art: ProjectedLineArt,
    *,
    output_size: int = DEFAULT_RASTER_SIZE,
    supersampling: int = DEFAULT_SUPERSAMPLING,
) -> NDArray[np.uint8]:
    """Create a deterministic white-background RGB preview using only OpenCV."""
    if output_size <= 0 or supersampling <= 0:
        raise ValueError("output_size and supersampling must be positive")
    left, top, width, height = line_art.view_box
    if width <= 0 or height <= 0:
        raise ValueError("view_box width and height must be positive")
    target = output_size * supersampling
    image = np.full((target, target, 3), 255, dtype=np.uint8)
    scale_x = target / width
    scale_y = target / height

    def points(polyline: Polyline) -> NDArray[np.int32]:
        result = np.asarray(
            [
                [
                    round((point[0] - left) * scale_x),
                    round((point[1] - top) * scale_y),
                ]
                for point in polyline
            ],
            dtype=np.int32,
        )
        return result.reshape((-1, 1, 2))

    outer_width = max(1, round(3.5 * (scale_x + scale_y) / 2.0))
    detail_width = max(1, round(1.5 * (scale_x + scale_y) / 2.0))
    for contours, details in (
        (line_art.left, line_art.left_details),
        (line_art.right, line_art.right_details),
    ):
        for contour in contours:
            cv2.polylines(
                image,
                [points(contour)],
                isClosed=True,
                color=(0, 0, 0),
                thickness=outer_width,
                lineType=cv2.LINE_AA,
            )
        for detail in details:
            sampled = _sample_detail(detail)
            cv2.polylines(
                image,
                [points(sampled)],
                isClosed=False,
                color=(0, 0, 0),
                thickness=detail_width,
                lineType=cv2.LINE_AA,
            )
    if supersampling > 1:
        image = cv2.resize(
            image,
            (output_size, output_size),
            interpolation=cv2.INTER_AREA,
        )
    image.setflags(write=False)
    return cast(NDArray[np.uint8], image)


def encode_png(image: NDArray[np.uint8]) -> bytes:
    """Encode an RGB preview to PNG without Qt."""
    array = np.asarray(image, dtype=np.uint8)
    if array.ndim != 3 or array.shape[2] != 3:
        raise ValueError("preview image must have shape (height, width, 3)")
    success, encoded = cv2.imencode(".png", array)
    if not success:
        raise ValueError("OpenCV could not encode the preview PNG")
    return bytes(encoded)


def count_polyline_self_intersections(polyline: Polyline) -> int:
    """Count non-adjacent proper intersections with a spatial broad phase."""
    return count_path_self_intersections(polyline)


def minimum_polyline_distance(
    left_lines: tuple[Polyline, ...],
    right_lines: tuple[Polyline, ...],
) -> float:
    """Return the exact minimum distance using chunked vector operations."""
    left_segments = np.asarray(
        [segment for line in left_lines for segment in zip(line, line[1:], strict=False)],
        dtype=np.float64,
    )
    right_segments = np.asarray(
        [segment for line in right_lines for segment in zip(line, line[1:], strict=False)],
        dtype=np.float64,
    )
    if not len(left_segments) or not len(right_segments):
        raise ValueError("both polyline sets must contain at least one segment")
    if _segment_sets_intersect(left_segments, right_segments):
        return 0.0
    return min(
        _points_to_segments_minimum(left_segments[:, 0], right_segments),
        _points_to_segments_minimum(left_segments[:, 1], right_segments),
        _points_to_segments_minimum(right_segments[:, 0], left_segments),
        _points_to_segments_minimum(right_segments[:, 1], left_segments),
    )


def _segment_sets_intersect(
    first: NDArray[np.float64],
    second: NDArray[np.float64],
    *,
    chunk_size: int = 128,
    tolerance: float = 1e-9,
) -> bool:
    second_start = second[:, 0]
    second_end = second[:, 1]
    second_delta = second_end - second_start
    for offset in range(0, len(first), chunk_size):
        chunk = first[offset : offset + chunk_size]
        first_start = chunk[:, 0][:, np.newaxis, :]
        first_end = chunk[:, 1][:, np.newaxis, :]
        first_delta = first_end - first_start
        relative_start = second_start[np.newaxis, :, :] - first_start
        relative_end = second_end[np.newaxis, :, :] - first_start
        first_cross_start = _cross2(first_delta, relative_start)
        first_cross_end = _cross2(first_delta, relative_end)

        second_origins = second_start[np.newaxis, :, :]
        second_vectors = second_delta[np.newaxis, :, :]
        second_cross_start = _cross2(
            second_vectors,
            first_start - second_origins,
        )
        second_cross_end = _cross2(
            second_vectors,
            first_end - second_origins,
        )
        straddles_first = ((first_cross_start <= tolerance) & (first_cross_end >= -tolerance)) | (
            (first_cross_end <= tolerance) & (first_cross_start >= -tolerance)
        )
        straddles_second = (
            (second_cross_start <= tolerance) & (second_cross_end >= -tolerance)
        ) | ((second_cross_end <= tolerance) & (second_cross_start >= -tolerance))
        first_min = np.minimum(first_start, first_end)
        first_max = np.maximum(first_start, first_end)
        second_min = np.minimum(second_start, second_end)[np.newaxis, :, :]
        second_max = np.maximum(second_start, second_end)[np.newaxis, :, :]
        bounds_overlap = np.all(
            (first_max + tolerance >= second_min) & (second_max + tolerance >= first_min),
            axis=2,
        )
        if np.any(straddles_first & straddles_second & bounds_overlap):
            return True
    return False


def _points_to_segments_minimum(
    points: NDArray[np.float64],
    segments: NDArray[np.float64],
    *,
    chunk_size: int = 128,
) -> float:
    starts = segments[:, 0]
    deltas = segments[:, 1] - starts
    squared = np.einsum("ij,ij->i", deltas, deltas)
    best = math.inf
    for offset in range(0, len(points), chunk_size):
        chunk = points[offset : offset + chunk_size]
        relative = chunk[:, np.newaxis, :] - starts[np.newaxis, :, :]
        numerators = np.einsum("bij,ij->bi", relative, deltas)
        parameters = np.divide(
            numerators,
            squared[np.newaxis, :],
            out=np.zeros_like(numerators),
            where=squared[np.newaxis, :] > 1e-18,
        )
        parameters = np.clip(parameters, 0.0, 1.0)
        nearest = starts[np.newaxis, :, :] + parameters[:, :, np.newaxis] * deltas[np.newaxis, :, :]
        best = min(
            best,
            float(np.min(np.linalg.norm(relative - (nearest - starts), axis=2))),
        )
    return best


def _cross2(
    first: NDArray[np.float64],
    second: NDArray[np.float64],
) -> NDArray[np.float64]:
    return first[..., 0] * second[..., 1] - first[..., 1] * second[..., 0]


def _hand_metrics(
    contours: tuple[Polyline, ...],
    details: tuple[DetailLine, ...],
    bounds: tuple[float, float, float, float],
    clipped: bool,
    safe_area: tuple[float, float, float, float],
    view_box: tuple[float, float, float, float],
    mask: NDArray[np.uint8],
    pixels_per_unit: int,
) -> HandQualityMetrics:
    closed = sum(len(contour) >= 4 and _same_point(contour[0], contour[-1]) for contour in contours)
    intersections = sum(count_polyline_self_intersections(contour) for contour in contours)
    outside_samples = sum(
        _detail_outside_samples(detail, mask, view_box, pixels_per_unit) for detail in details
    )
    area = float(np.count_nonzero(mask)) / float(pixels_per_unit**2)
    return HandQualityMetrics(
        contour_count=len(contours),
        contour_point_count=sum(len(contour) for contour in contours),
        closed_contour_count=closed,
        self_intersection_count=intersections,
        detail_count=len(details),
        joint_crease_count=sum(detail.kind == "joint-crease" for detail in details),
        palm_crease_count=sum(detail.kind == "palm-crease" for detail in details),
        detail_outside_mask_samples=outside_samples,
        silhouette_area=area,
        safe_margin=_safe_margin(bounds, safe_area),
        bounds=bounds,
        clipped=clipped,
    )


def _rasterize_contours(
    contours: tuple[Polyline, ...],
    view_box: tuple[float, float, float, float],
    pixels_per_unit: int,
) -> NDArray[np.uint8]:
    left, top, width, height = view_box
    mask = np.zeros(
        (math.ceil(height * pixels_per_unit), math.ceil(width * pixels_per_unit)),
        dtype=np.uint8,
    )
    polygons = [
        np.rint(
            (np.asarray(contour, dtype=np.float64) - np.asarray([left, top])) * pixels_per_unit
        ).astype(np.int32)
        for contour in contours
        if len(contour) >= 3
    ]
    if polygons:
        cv2.fillPoly(mask, polygons, (255,))
    return mask


def _detail_outside_samples(
    detail: DetailLine,
    mask: NDArray[np.uint8],
    view_box: tuple[float, float, float, float],
    pixels_per_unit: int,
) -> int:
    left, top, _, _ = view_box
    outside = 0
    for x_value, y_value in _sample_detail(detail):
        x = round((x_value - left) * pixels_per_unit)
        y = round((y_value - top) * pixels_per_unit)
        if not (0 <= x < mask.shape[1] and 0 <= y < mask.shape[0]):
            outside += 1
        elif mask[y, x] == 0:
            outside += 1
    return outside


def _sample_detail(detail: DetailLine, steps: int = 17) -> Polyline:
    if len(detail.points) != 3:
        return detail.points
    start = np.asarray(detail.points[0], dtype=np.float64)
    control = np.asarray(detail.points[1], dtype=np.float64)
    end = np.asarray(detail.points[2], dtype=np.float64)
    result: list[Point2] = []
    for value in np.linspace(0.0, 1.0, steps):
        point = (1.0 - value) ** 2 * start + 2.0 * (1.0 - value) * value * control + value**2 * end
        result.append((float(point[0]), float(point[1])))
    return tuple(result)


def _safe_margin(
    bounds: tuple[float, float, float, float],
    safe_area: tuple[float, float, float, float],
) -> float:
    return min(
        bounds[0] - safe_area[0],
        bounds[1] - safe_area[1],
        safe_area[2] - bounds[2],
        safe_area[3] - bounds[3],
    )


def _same_point(first: Point2, second: Point2, tolerance: float = 1e-9) -> bool:
    return math.isclose(first[0], second[0], abs_tol=tolerance) and math.isclose(
        first[1], second[1], abs_tol=tolerance
    )


def _proper_segment_intersection(
    first_start: Point2,
    first_end: Point2,
    second_start: Point2,
    second_end: Point2,
    tolerance: float = 1e-9,
) -> bool:
    first_cross = _orientation(first_start, first_end, second_start)
    second_cross = _orientation(first_start, first_end, second_end)
    third_cross = _orientation(second_start, second_end, first_start)
    fourth_cross = _orientation(second_start, second_end, first_end)
    return first_cross * second_cross < -tolerance and third_cross * fourth_cross < -tolerance


def _segments_intersect_or_touch(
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
    if values[0] * values[1] < -tolerance and values[2] * values[3] < -tolerance:
        return True
    for value, point, start, end in (
        (values[0], second_start, first_start, first_end),
        (values[1], second_end, first_start, first_end),
        (values[2], first_start, second_start, second_end),
        (values[3], first_end, second_start, second_end),
    ):
        if abs(value) <= tolerance and _point_on_segment(point, start, end, tolerance):
            return True
    return False


def _orientation(start: Point2, end: Point2, point: Point2) -> float:
    return (end[0] - start[0]) * (point[1] - start[1]) - (end[1] - start[1]) * (point[0] - start[0])


def _point_on_segment(
    point: Point2,
    start: Point2,
    end: Point2,
    tolerance: float,
) -> bool:
    return (
        min(start[0], end[0]) - tolerance <= point[0] <= max(start[0], end[0]) + tolerance
        and min(start[1], end[1]) - tolerance <= point[1] <= max(start[1], end[1]) + tolerance
    )


def _point_segment_distance(point: Point2, start: Point2, end: Point2) -> float:
    point_array = np.asarray(point, dtype=np.float64)
    start_array = np.asarray(start, dtype=np.float64)
    delta = np.asarray(end, dtype=np.float64) - start_array
    squared = float(np.dot(delta, delta))
    if squared <= 1e-18:
        return float(np.linalg.norm(point_array - start_array))
    parameter = float(np.dot(point_array - start_array, delta) / squared)
    parameter = min(1.0, max(0.0, parameter))
    nearest = start_array + parameter * delta
    return float(np.linalg.norm(point_array - nearest))


def _rounded(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, dict):
        return {key: _rounded(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_rounded(item) for item in value]
    return value
