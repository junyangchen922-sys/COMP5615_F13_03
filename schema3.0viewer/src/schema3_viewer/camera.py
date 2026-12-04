"""Deterministic camera fitting for Schema 3.0 skeletons."""

from __future__ import annotations

import math
from dataclasses import dataclass

from cv_experiment.schema3 import GEOMETRY_EPSILON_M, Vec3

Point3 = tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class _Bounds:
    target: Point3
    radius: float


@dataclass(frozen=True, slots=True)
class CameraPose:
    """A signer-facing camera position, target, and view-up direction."""

    position: Point3
    target: Point3
    view_up: Point3
    distance: float


def fit_camera(
    points: tuple[Vec3, ...], *, fov_degrees: float = 30.0, padding: float = 1.25
) -> CameraPose:
    """Fit a negative-Z camera to the axis-aligned bounds of every point."""
    if not math.isfinite(fov_degrees) or not 0.0 < fov_degrees < 180.0:
        raise ValueError("camera field of view must be finite and between 0 and 180 degrees")
    if not math.isfinite(padding) or padding <= 0.0:
        raise ValueError("camera padding must be finite and positive")

    bounds = _measure_bounds(points)
    effective_radius = max(bounds.radius, GEOMETRY_EPSILON_M)
    half_fov_radians = math.radians(fov_degrees) / 2.0
    if not math.isfinite(half_fov_radians) or half_fov_radians <= 0.0:
        raise ValueError("camera half-FOV radians must be finite and positive")
    tan_half_fov = math.tan(half_fov_radians)
    if not math.isfinite(tan_half_fov) or tan_half_fov <= 0.0:
        raise ValueError("camera half-FOV tangent must be finite and positive")
    distance = _positive_product_division(effective_radius, padding, tan_half_fov)
    position = (bounds.target[0], bounds.target[1], bounds.target[2] - distance)
    if not all(math.isfinite(value) for value in (*position, *bounds.target)):
        raise ValueError("derived camera position and target must be finite")
    return CameraPose(
        position=position,
        target=bounds.target,
        view_up=(0.0, 1.0, 0.0),
        distance=distance,
    )


def _measure_bounds(points: tuple[Vec3, ...]) -> _Bounds:
    if not points:
        raise ValueError("camera fitting requires at least one point")
    if not all(math.isfinite(value) for point in points for value in (point.x, point.y, point.z)):
        raise ValueError("camera bounds require finite point coordinates")

    minimum = (
        min(point.x for point in points),
        min(point.y for point in points),
        min(point.z for point in points),
    )
    maximum = (
        max(point.x for point in points),
        max(point.y for point in points),
        max(point.z for point in points),
    )
    target = (
        _midpoint(minimum[0], maximum[0]),
        _midpoint(minimum[1], maximum[1]),
        _midpoint(minimum[2], maximum[2]),
    )
    half_extents = (
        _half_span(minimum[0], maximum[0]),
        _half_span(minimum[1], maximum[1]),
        _half_span(minimum[2], maximum[2]),
    )
    radius = math.hypot(*half_extents)
    if not all(math.isfinite(value) for value in (*target, radius)):
        raise ValueError("derived bounds center and radius must be finite")
    return _Bounds(target=target, radius=radius)


def _midpoint(low: float, high: float) -> float:
    span = high - low
    if math.isfinite(span):
        return low + span / 2.0
    return low / 2.0 + high / 2.0


def _half_span(low: float, high: float) -> float:
    span = high - low
    if math.isfinite(span):
        return span / 2.0
    return abs(high / 2.0 - low / 2.0)


def _positive_product_division(value: float, multiplier: float, divisor: float) -> float:
    value_mantissa, value_exponent = math.frexp(value)
    multiplier_mantissa, multiplier_exponent = math.frexp(multiplier)
    divisor_mantissa, divisor_exponent = math.frexp(divisor)
    scaled_mantissa, scaled_exponent = math.frexp(
        value_mantissa * multiplier_mantissa / divisor_mantissa
    )
    exponent = value_exponent + multiplier_exponent - divisor_exponent + scaled_exponent
    try:
        result = math.ldexp(scaled_mantissa, exponent)
    except OverflowError:
        result = math.inf
    if math.isfinite(result) and result > 0.0:
        return result
    raise ValueError("derived camera distance must be representable as a finite positive float")
