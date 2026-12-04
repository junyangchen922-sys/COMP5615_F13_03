"""Deterministic projection and static SVG hand-asset generation."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Literal
from xml.etree import ElementTree

from cv_experiment.schema3 import GEOMETRY_EPSILON_M, SignSkeleton, Vec3

SVG_NAMESPACE = "http://www.w3.org/2000/svg"
STYLE_PROFILE = "skeleton-outline-debug-v1"
ElementTree.register_namespace("", SVG_NAMESPACE)

Point2 = tuple[float, float]
Point3 = tuple[float, float, float]
HandSelection = Literal["left", "right", "both"]


@dataclass(frozen=True, slots=True)
class LayoutProfile:
    """A versioned, corpus-wide SVG framing contract."""

    profile_id: str = "bsl-upper-body-v1"
    view_box: tuple[float, float, float, float] = (0.0, 0.0, 512.0, 512.0)
    safe_area: tuple[float, float, float, float] = (32.0, 32.0, 480.0, 480.0)
    anchor_position: Point2 = (256.0, 176.0)
    shoulder_width_units: float = 180.0


DEFAULT_LAYOUT_PROFILE = LayoutProfile()


@dataclass(frozen=True, slots=True)
class CameraSnapshot:
    """Serializable camera state; projection uses orientation, not interactive zoom/pan."""

    position: Point3
    focal_point: Point3
    view_up: Point3
    direction: Point3
    projection: Literal["orthographic"] = "orthographic"
    parallel_scale: float | None = None


@dataclass(frozen=True, slots=True)
class ProjectedSkeleton:
    """Two hands projected into one normalized SVG coordinate frame."""

    left_hand: tuple[Point2, ...]
    right_hand: tuple[Point2, ...]
    anchor: Point2
    scale: float
    view_box: tuple[float, float, float, float]
    safe_area: tuple[float, float, float, float]
    bounds: tuple[float, float, float, float]
    clipped: bool
    layout_profile: str
    camera: CameraSnapshot


@dataclass(frozen=True, slots=True)
class SvgRenderOptions:
    asset_id: str
    title: str
    description: str
    hand: HandSelection
    style_profile: str = STYLE_PROFILE

    def __post_init__(self) -> None:
        if self.hand not in ("left", "right", "both"):
            raise ValueError("hand must be left, right, or both")
        for field_name, value in (
            ("asset_id", self.asset_id),
            ("title", self.title),
            ("description", self.description),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be non-empty")


def project_skeleton(
    skeleton: SignSkeleton,
    camera: CameraSnapshot,
    profile: LayoutProfile = DEFAULT_LAYOUT_PROFILE,
) -> ProjectedSkeleton:
    """Project a skeleton using camera orientation and a fixed shoulder reference."""
    if not isinstance(skeleton, SignSkeleton):
        raise TypeError("project_skeleton requires a SignSkeleton")
    direction = _unit(camera.direction, "camera direction")
    requested_up = _unit(camera.view_up, "camera view-up")
    right = _unit(_cross(direction, requested_up), "camera orientation")
    up = _unit(_cross(right, direction), "camera orientation")
    _require_finite(camera.position, "camera position")
    _require_finite(camera.focal_point, "camera focal point")
    if camera.parallel_scale is not None and not math.isfinite(camera.parallel_scale):
        raise ValueError("camera parallel scale must be finite")

    left_shoulder = skeleton.body.left_shoulder
    right_shoulder = skeleton.body.right_shoulder
    shoulder_delta = _subtract(right_shoulder, left_shoulder)
    shoulder_width = math.hypot(*shoulder_delta)
    if not math.isfinite(shoulder_width) or shoulder_width <= GEOMETRY_EPSILON_M:
        raise ValueError("shoulder reference must have a finite non-zero width")
    if not math.isfinite(profile.shoulder_width_units) or profile.shoulder_width_units <= 0:
        raise ValueError("layout shoulder width must be finite and positive")
    scale = profile.shoulder_width_units / shoulder_width
    anchor_world = Vec3(
        (left_shoulder.x + right_shoulder.x) / 2.0,
        (left_shoulder.y + right_shoulder.y) / 2.0,
        (left_shoulder.z + right_shoulder.z) / 2.0,
    )

    def project(point: Vec3) -> Point2:
        delta = _subtract(point, anchor_world)
        return (
            profile.anchor_position[0] + _dot(delta, right) * scale,
            profile.anchor_position[1] - _dot(delta, up) * scale,
        )

    left = tuple(project(point) for point in skeleton.left_hand.landmarks)
    right_hand = tuple(project(point) for point in skeleton.right_hand.landmarks)
    values = left + right_hand
    if not values or not all(math.isfinite(value) for point in values for value in point):
        raise ValueError("projected hand coordinates must be finite and non-empty")
    bounds = (
        min(point[0] for point in values),
        min(point[1] for point in values),
        max(point[0] for point in values),
        max(point[1] for point in values),
    )
    safe_left, safe_top, safe_right, safe_bottom = profile.safe_area
    clipped = (
        bounds[0] < safe_left
        or bounds[1] < safe_top
        or bounds[2] > safe_right
        or bounds[3] > safe_bottom
    )
    return ProjectedSkeleton(
        left_hand=left,
        right_hand=right_hand,
        anchor=profile.anchor_position,
        scale=scale,
        view_box=profile.view_box,
        safe_area=profile.safe_area,
        bounds=bounds,
        clipped=clipped,
        layout_profile=profile.profile_id,
        camera=camera,
    )


def render_svg(projected: ProjectedSkeleton, options: SvgRenderOptions) -> str:
    """Render deterministic static hand line art with inheritable color."""
    root = ElementTree.Element(
        _tag("svg"),
        {
            "viewBox": _format_viewbox(projected.view_box),
            "preserveAspectRatio": "xMidYMid meet",
            "role": "img",
            "aria-labelledby": "asset-title asset-desc",
        },
    )
    ElementTree.SubElement(root, _tag("title"), {"id": "asset-title"}).text = options.title
    ElementTree.SubElement(root, _tag("desc"), {"id": "asset-desc"}).text = (
        options.description
    )
    metadata = ElementTree.SubElement(root, _tag("metadata"))
    metadata.text = json.dumps(
        {
            "asset_id": options.asset_id,
            "manifest": "manifest.json",
            "metadata_schema": "fingerspelling-svg-metadata/1.0",
            "style_profile": options.style_profile,
            "publication_ready": False,
            "rendering_stage": "skeleton-debug",
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    art = ElementTree.SubElement(
        root,
        _tag("g"),
        {
            "id": "sign-art",
            "class": "sign-art",
            "fill": "none",
            "stroke": "currentColor",
            "stroke-width": "3.5",
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
        },
    )
    if options.hand in ("left", "both"):
        _append_hand(art, "left", projected.left_hand)
    if options.hand in ("right", "both"):
        _append_hand(art, "right", projected.right_hand)
    text = ElementTree.tostring(root, encoding="unicode", short_empty_elements=True)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + text + "\n"


def validate_svg_text(text: str) -> None:
    """Reject malformed, active, externally linked, or fixed-color SVG."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("SVG must be non-empty text")
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError as error:
        raise ValueError(f"SVG XML is invalid: {error}") from error
    if _local_name(root.tag) != "svg":
        raise ValueError("document root must be svg")
    if root.attrib.get("viewBox") != "0 0 512 512":
        raise ValueError("SVG viewBox must be 0 0 512 512")
    if "width" in root.attrib or "height" in root.attrib:
        raise ValueError("SVG must not fix width or height")
    forbidden_tags = {"script", "foreignObject", "image", "use"}
    required = {"title": False, "desc": False, "metadata": False}
    has_current_color = False
    for element in root.iter():
        name = _local_name(element.tag)
        if name in forbidden_tags:
            raise ValueError(f"SVG element {name} is not allowed")
        if name in required:
            required[name] = True
        for key, value in element.attrib.items():
            if key.lower().startswith("on"):
                raise ValueError("SVG event handlers are not allowed")
            if key.lower().endswith("href"):
                raise ValueError("SVG external references are not allowed")
            if value == "currentColor":
                has_current_color = True
    if not all(required.values()):
        raise ValueError("SVG requires title, desc, and metadata")
    if not has_current_color:
        raise ValueError("SVG visible art must inherit currentColor")
    if re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\s*\(|\bblack\b|\bwhite\b", text):
        raise ValueError("SVG must not contain fixed colors")


def _append_hand(parent: ElementTree.Element, side: str, points: tuple[Point2, ...]) -> None:
    group = ElementTree.SubElement(
        parent, _tag("g"), {"id": f"hand-{side}", "class": f"hand hand-{side}"}
    )
    # One continuous contour avoids the internal overlap lines produced by drawing each
    # landmark chain as a separate capsule. A rigged-mesh backend can replace this path
    # later without changing the public hand group or outline IDs.
    palm_width = max(_distance_2d(points[5], points[17]), 12.0)
    fingers: list[tuple[str, tuple[Point2, ...], tuple[Point2, ...], Point2]] = []
    specifications = (
        ("thumb", (1, 2, 3, 4), 0.105),
        ("index", (5, 6, 7, 8), 0.090),
        ("middle", (9, 10, 11, 12), 0.095),
        ("ring", (13, 14, 15, 16), 0.085),
        ("pinky", (17, 18, 19, 20), 0.075),
    )
    for index, (name, indices, width_ratio) in enumerate(specifications):
        centres = tuple(points[landmark] for landmark in indices)
        first_side, second_side = _capsule_sides(
            centres, max(palm_width * width_ratio, 2.4)
        )
        if index == 0:
            neighbor = points[5]
            previous, following = (
                (first_side, second_side)
                if _distance_2d(first_side[0], neighbor)
                > _distance_2d(second_side[0], neighbor)
                else (second_side, first_side)
            )
        else:
            neighbor = points[specifications[index - 1][1][0]]
            previous, following = (
                (first_side, second_side)
                if _distance_2d(first_side[0], neighbor)
                <= _distance_2d(second_side[0], neighbor)
                else (second_side, first_side)
            )
        fingers.append((name, previous, following, centres[-1]))

    across_palm = _subtract_2d(points[1], points[17])
    across_length = math.hypot(*across_palm)
    if across_length <= 1e-9:
        across_unit = (1.0, 0.0)
    else:
        across_unit = (across_palm[0] / across_length, across_palm[1] / across_length)
    wrist_offset = palm_width * 0.28
    wrist_thumb = (
        points[0][0] + across_unit[0] * wrist_offset,
        points[0][1] + across_unit[1] * wrist_offset,
    )
    wrist_pinky = (
        points[0][0] - across_unit[0] * wrist_offset,
        points[0][1] - across_unit[1] * wrist_offset,
    )

    command = f"M {_number(wrist_thumb[0])} {_number(wrist_thumb[1])}"
    for _name, previous, following, tip in fingers:
        command += " L " + " L ".join(
            f"{_number(point[0])} {_number(point[1])}" for point in previous
        )
        command += (
            f" Q {_number(tip[0])} {_number(tip[1])} "
            f"{_number(following[-1][0])} {_number(following[-1][1])}"
        )
        command += " L " + " L ".join(
            f"{_number(point[0])} {_number(point[1])}"
            for point in reversed(following[:-1])
        )
    command += f" L {_number(wrist_pinky[0])} {_number(wrist_pinky[1])} Z"
    ElementTree.SubElement(
        group,
        _tag("path"),
        {"id": f"{side}-hand-outline", "class": "hand-outline", "d": command},
    )


def _capsule_sides(
    centres: tuple[Point2, ...],
    half_width: float,
) -> tuple[tuple[Point2, ...], tuple[Point2, ...]]:
    left: list[Point2] = []
    right: list[Point2] = []
    for index, centre in enumerate(centres):
        previous = centres[max(0, index - 1)]
        following = centres[min(len(centres) - 1, index + 1)]
        dx, dy = following[0] - previous[0], following[1] - previous[1]
        length = math.hypot(dx, dy)
        if length <= 1e-9:
            normal = (0.0, 1.0)
        else:
            normal = (-dy / length, dx / length)
        taper = 1.0 - 0.25 * index / max(len(centres) - 1, 1)
        width = half_width * taper
        left.append((centre[0] + normal[0] * width, centre[1] + normal[1] * width))
        right.append((centre[0] - normal[0] * width, centre[1] - normal[1] * width))
    return tuple(left), tuple(right)


def _distance_2d(start: Point2, end: Point2) -> float:
    return math.hypot(end[0] - start[0], end[1] - start[1])


def _subtract_2d(first: Point2, second: Point2) -> Point2:
    return first[0] - second[0], first[1] - second[1]


def _tag(name: str) -> str:
    return f"{{{SVG_NAMESPACE}}}{name}"


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _format_viewbox(values: tuple[float, float, float, float]) -> str:
    return " ".join(_number(value) for value in values)


def _number(value: float) -> str:
    rounded = round(value, 3)
    if rounded == 0:
        return "0"
    return f"{rounded:.3f}".rstrip("0").rstrip(".")


def _subtract(left: Vec3, right: Vec3) -> Point3:
    return (left.x - right.x, left.y - right.y, left.z - right.z)


def _dot(left: Point3, right: Point3) -> float:
    return left[0] * right[0] + left[1] * right[1] + left[2] * right[2]


def _cross(left: Point3, right: Point3) -> Point3:
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )


def _unit(value: Point3, label: str) -> Point3:
    _require_finite(value, label)
    length = math.hypot(*value)
    if not math.isfinite(length) or length <= 1e-9:
        raise ValueError(f"{label} is degenerate")
    return (value[0] / length, value[1] / length, value[2] / length)


def _require_finite(value: Point3, label: str) -> None:
    if len(value) != 3 or not all(math.isfinite(item) for item in value):
        raise ValueError(f"{label} must contain three finite values")
