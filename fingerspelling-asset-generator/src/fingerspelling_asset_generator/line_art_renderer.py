"""CPU outline and anatomical detail rendering for posed hand meshes."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from typing import Literal, cast
from xml.etree import ElementTree

import cv2
import numpy as np
from cv_experiment.schema3 import GEOMETRY_EPSILON_M, SignSkeleton
from numpy.typing import NDArray

from .contour_vectorizer import (
    DEFAULT_CONTOUR_PROFILE,
    ContourProfile,
    VectorPath,
    vectorize_contours,
)
from .mesh_deform import DeformedHandMesh
from .surface_details import (
    DEFAULT_SURFACE_DETAIL_PROFILE,
    SURFACE_DETAIL_PROFILE,
    DetailKind,
    build_surface_curves,
    clip_detail_paths,
    deform_surface_curves,
    palm_normal,
    select_visible_details,
)
from .svg_asset import (
    SVG_NAMESPACE,
    CameraSnapshot,
    HandSelection,
    LayoutProfile,
    SvgRenderOptions,
)

Point2 = tuple[float, float]
Polyline = tuple[Point2, ...]
HandName = Literal["left", "right"]
STYLE_PROFILE = "rigged-hand-illustration-v1"
BEZIER_STYLE_PROFILE = "rigged-hand-illustration-v3"
DETAIL_PROFILE = "procedural-hand-details-v1"
DEFAULT_ILLUSTRATION_LAYOUT = LayoutProfile(
    profile_id="bsl-hand-illustration-v1",
    anchor_position=(256.0, 160.0),
    shoulder_width_units=295.0,
)
_PIXELS_PER_UNIT = 4
ElementTree.register_namespace("", SVG_NAMESPACE)


@dataclass(frozen=True, slots=True)
class DetailLine:
    line_id: str
    kind: DetailKind
    points: Polyline


@dataclass(frozen=True, slots=True)
class ProjectedLineArt:
    left: tuple[Polyline, ...]
    right: tuple[Polyline, ...]
    left_details: tuple[DetailLine, ...]
    right_details: tuple[DetailLine, ...]
    anchor: Point2
    scale: float
    view_box: tuple[float, float, float, float]
    safe_area: tuple[float, float, float, float]
    bounds: dict[str, tuple[float, float, float, float]]
    clipped: dict[str, bool]
    layout_profile: str
    camera: CameraSnapshot
    detail_profile: str = DETAIL_PROFILE
    presentation_order: str = "keep-all"
    depth_inferred: bool = False
    diagnostics: dict[str, object] = field(default_factory=dict)
    visibility_regions: dict[str, tuple[Polyline, ...]] = field(default_factory=dict)

    def selected(self, hand: HandSelection) -> tuple[Polyline, ...]:
        if hand == "left":
            return self.left
        if hand == "right":
            return self.right
        return self.left + self.right


def project_mesh_line_art(
    skeleton: SignSkeleton,
    camera: CameraSnapshot,
    left_mesh: DeformedHandMesh,
    right_mesh: DeformedHandMesh,
    profile: LayoutProfile = DEFAULT_ILLUSTRATION_LAYOUT,
    detail_profile: str = SURFACE_DETAIL_PROFILE,
) -> ProjectedLineArt:
    """Project mesh outlines, semantic details and local hand occlusion."""
    direction = _unit(np.asarray(camera.direction, dtype=np.float64), "camera direction")
    requested_up = _unit(np.asarray(camera.view_up, dtype=np.float64), "camera view-up")
    right = _unit(np.cross(direction, requested_up), "camera orientation")
    up = _unit(np.cross(right, direction), "camera orientation")
    shoulders = np.asarray(
        [
            [getattr(point, axis) for axis in "xyz"]
            for point in (skeleton.body.left_shoulder, skeleton.body.right_shoulder)
        ],
        dtype=np.float64,
    )
    shoulder_width = float(np.linalg.norm(shoulders[1] - shoulders[0]))
    if not math.isfinite(shoulder_width) or shoulder_width <= GEOMETRY_EPSILON_M:
        raise ValueError("shoulder reference must have a finite non-zero width")
    scale = profile.shoulder_width_units / shoulder_width
    anchor_world = shoulders.mean(axis=0)

    def render(side: HandName, mesh: DeformedHandMesh, landmarks):
        projected = _project_vertices(
            mesh.vertices, anchor_world, right, up, scale, profile.anchor_position
        )
        outlines, mask = _projected_union_outlines(
            projected,
            mesh.faces,
            profile.view_box,
            true_union=detail_profile != DETAIL_PROFILE,
        )
        hand_points = np.asarray(
            [[point.x, point.y, point.z] for point in landmarks], dtype=np.float64
        )
        diagnostic: dict[str, object] = {}
        if detail_profile == SURFACE_DETAIL_PROFILE:
            details = _project_surface_detail_lines(
                side,
                hand_points,
                mesh,
                projected,
                direction,
                anchor_world,
                right,
                up,
                scale,
                profile.anchor_position,
                profile.view_box,
                mask,
                diagnostic,
            )
            fallback_used = len(details) < 3
            if fallback_used:
                details = _project_detail_lines(
                    side,
                    hand_points,
                    direction,
                    anchor_world,
                    right,
                    up,
                    scale,
                    profile.anchor_position,
                    profile.view_box,
                    mask,
                )
            diagnostic["fallback_used"] = fallback_used
        elif detail_profile == DETAIL_PROFILE:
            details = _project_detail_lines(
                side,
                hand_points,
                direction,
                anchor_world,
                right,
                up,
                scale,
                profile.anchor_position,
                profile.view_box,
                mask,
            )
            diagnostic = {"fallback_used": False, "legacy_profile": True}
        else:
            raise ValueError(f"unsupported detail profile: {detail_profile}")
        return outlines, details, projected, mask, diagnostic

    left, left_details, left_projected, left_mask, left_diagnostic = render(
        "left", left_mesh, skeleton.left_hand.landmarks
    )
    right_lines, right_details, right_projected, right_mask, right_diagnostic = render(
        "right", right_mesh, skeleton.right_hand.landmarks
    )
    presentation_order = "keep-all"
    depth_inferred = False
    occlusion: dict[str, object] = {"method": "none"}
    visibility_regions: dict[str, tuple[Polyline, ...]] = {}
    if detail_profile == SURFACE_DETAIL_PROFILE:
        (
            left_details,
            right_details,
            visibility_regions,
            occlusion,
        ) = _apply_inter_hand_occlusion(
            left,
            left_details,
            left_projected,
            left_mesh,
            left_mask,
            right_lines,
            right_details,
            right_projected,
            right_mesh,
            right_mask,
            direction,
            profile.view_box,
        )
        presentation_order = "local-depth-v1"
        depth_inferred = True
    bounds = {"left": _bounds(left), "right": _bounds(right_lines)}
    clipped = {side: _outside(bounds[side], profile.safe_area) for side in ("left", "right")}
    diagnostics: dict[str, object] = {
        "left": left_diagnostic,
        "right": right_diagnostic,
        "occlusion": occlusion,
    }
    return ProjectedLineArt(
        left,
        right_lines,
        left_details,
        right_details,
        profile.anchor_position,
        scale,
        profile.view_box,
        profile.safe_area,
        bounds,
        clipped,
        profile.profile_id,
        camera,
        detail_profile,
        presentation_order,
        depth_inferred,
        diagnostics,
        visibility_regions,
    )


def _projected_depth_map(
    projected: NDArray[np.float64],
    vertices: NDArray[np.float64],
    faces: NDArray[np.int64],
    direction: NDArray[np.float64],
    view_box: tuple[float, float, float, float],
    pixels_per_unit: int = 2,
) -> NDArray[np.float32]:
    left, top, width, height = view_box
    result = np.full(
        (math.ceil(height * pixels_per_unit), math.ceil(width * pixels_per_unit)),
        np.inf,
        dtype=np.float32,
    )
    triangles = np.rint((projected[faces] - np.asarray([left, top])) * pixels_per_unit).astype(
        np.int32
    )
    depths = np.mean((vertices @ direction)[faces], axis=1)
    for index in np.argsort(depths)[::-1]:
        cv2.fillConvexPoly(result, triangles[index], (float(depths[index]),))
    return result


def _apply_inter_hand_occlusion(
    left_lines: tuple[Polyline, ...],
    left_details: tuple[DetailLine, ...],
    left_projected: NDArray[np.float64],
    left_mesh: DeformedHandMesh,
    left_mask: NDArray[np.uint8],
    right_lines: tuple[Polyline, ...],
    right_details: tuple[DetailLine, ...],
    right_projected: NDArray[np.float64],
    right_mesh: DeformedHandMesh,
    right_mask: NDArray[np.uint8],
    direction: NDArray[np.float64],
    view_box: tuple[float, float, float, float],
) -> tuple[
    tuple[DetailLine, ...],
    tuple[DetailLine, ...],
    dict[str, tuple[Polyline, ...]],
    dict[str, object],
]:
    del left_lines, right_lines, left_mask, right_mask
    pixels_per_unit = 2
    left_depth = _projected_depth_map(
        left_projected, left_mesh.vertices, left_mesh.faces, direction, view_box, pixels_per_unit
    )
    right_depth = _projected_depth_map(
        right_projected, right_mesh.vertices, right_mesh.faces, direction, view_box, pixels_per_unit
    )
    left_present = np.isfinite(left_depth)
    right_present = np.isfinite(right_depth)
    overlap = left_present & right_present
    margin = 0.0015
    left_mean = float(np.mean(left_mesh.vertices @ direction))
    right_mean = float(np.mean(right_mesh.vertices @ direction))
    tie_left = left_mean <= right_mean
    delta = np.zeros_like(left_depth)
    delta[overlap] = left_depth[overlap] - right_depth[overlap]
    left_wins = overlap & (delta < -margin)
    right_wins = overlap & (delta > margin)
    ties = overlap & ~left_wins & ~right_wins
    if tie_left:
        left_wins |= ties
    else:
        right_wins |= ties
    left_visible = np.asarray(
        (left_present & (~overlap | left_wins)) * 255, dtype=np.uint8
    )
    right_visible = np.asarray(
        (right_present & (~overlap | right_wins)) * 255, dtype=np.uint8
    )

    def clip_details(
        details: tuple[DetailLine, ...], visible: NDArray[np.uint8]
    ) -> tuple[DetailLine, ...]:
        result: list[DetailLine] = []
        for detail in details:
            fragments = clip_detail_paths(
                (detail.points,),
                visible,
                view_box,
                pixels_per_unit=pixels_per_unit,
                minimum_fragment_length=2.25,
                samples_per_unit=4.0,
            )
            if fragments:
                result.append(
                    DetailLine(detail.line_id, detail.kind, max(fragments, key=_polyline_length))
                )
        return tuple(result)

    clipped_left_details = clip_details(left_details, left_visible)
    clipped_right_details = clip_details(right_details, right_visible)
    visibility = {
        "left": _mask_region_paths(left_visible, view_box, pixels_per_unit),
        "right": _mask_region_paths(right_visible, view_box, pixels_per_unit),
    }
    diagnostic: dict[str, object] = {
        "method": "local-depth-v1",
        "depth_inferred": True,
        "tie_break": "left" if tie_left else "right",
        "overlap_pixels": int(np.count_nonzero(overlap)),
        "left_hidden_pixels": int(np.count_nonzero(overlap & right_wins)),
        "right_hidden_pixels": int(np.count_nonzero(overlap & left_wins)),
        "left_details_before": len(left_details),
        "left_details_after": len(clipped_left_details),
        "right_details_before": len(right_details),
        "right_details_after": len(clipped_right_details),
    }
    return clipped_left_details, clipped_right_details, visibility, diagnostic


def _mask_region_paths(
    mask: NDArray[np.uint8],
    view_box: tuple[float, float, float, float],
    pixels_per_unit: int,
) -> tuple[Polyline, ...]:
    left, top, _, _ = view_box
    contours, _ = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    result: list[Polyline] = []
    for contour in contours:
        if abs(float(cv2.contourArea(contour))) < 1.0:
            continue
        points = tuple(
            (
                left + float(point[0][0]) / pixels_per_unit,
                top + float(point[0][1]) / pixels_per_unit,
            )
            for point in contour
        )
        if len(points) >= 3:
            result.append(points + (points[0],))
    return tuple(result)


def _polyline_length(points: Polyline) -> float:
    return sum(math.dist(start, end) for start, end in zip(points, points[1:], strict=False))


def render_line_art_svg(line_art: ProjectedLineArt, options: SvgRenderOptions) -> str:
    """Write deterministic, accessible currentColor SVG illustration paths."""

    def tag(name: str) -> str:
        return f"{{{SVG_NAMESPACE}}}{name}"

    root = ElementTree.Element(
        tag("svg"),
        {
            "viewBox": " ".join(_number(value) for value in line_art.view_box),
            "preserveAspectRatio": "xMidYMid meet",
            "role": "img",
            "aria-labelledby": "asset-title asset-desc",
        },
    )
    ElementTree.SubElement(root, tag("title"), {"id": "asset-title"}).text = options.title
    ElementTree.SubElement(root, tag("desc"), {"id": "asset-desc"}).text = options.description
    metadata = ElementTree.SubElement(root, tag("metadata"))
    metadata.text = json.dumps(
        {
            "asset_id": options.asset_id,
            "manifest": "manifest.json",
            "metadata_schema": "fingerspelling-svg-metadata/1.0",
            "style_profile": STYLE_PROFILE,
            "detail_profile": line_art.detail_profile,
            "publication_ready": False,
            "rendering_stage": "rigged-mesh-illustration",
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    if line_art.visibility_regions:
        definitions = ElementTree.SubElement(root, tag("defs"))
        for side in ("left", "right"):
            clip_path = ElementTree.SubElement(
                definitions,
                tag("clipPath"),
                {"id": f"visible-{side}", "clipPathUnits": "userSpaceOnUse"},
            )
            command = " ".join(
                _polyline_command(path) + " Z" for path in line_art.visibility_regions.get(side, ())
            )
            ElementTree.SubElement(
                clip_path,
                tag("path"),
                {"d": command, "fill-rule": "evenodd", "clip-rule": "evenodd"},
            )
    art = ElementTree.SubElement(
        root,
        tag("g"),
        {
            "id": "sign-art",
            "fill": "none",
            "stroke": "currentColor",
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
        },
    )
    sides: tuple[tuple[HandName, tuple[Polyline, ...], tuple[DetailLine, ...]], ...] = (
        ("left", line_art.left, line_art.left_details),
        ("right", line_art.right, line_art.right_details),
    )
    for side, lines, details in sides:
        if options.hand not in (side, "both"):
            continue
        group_attributes = {"id": f"hand-{side}", "class": f"hand hand-{side}"}
        if line_art.visibility_regions:
            group_attributes["clip-path"] = f"url(#visible-{side})"
        group = ElementTree.SubElement(art, tag("g"), group_attributes)
        contours = ElementTree.SubElement(
            group,
            tag("g"),
            {
                "id": f"{side}-outer-contours",
                "class": "outer-contours",
                "stroke-width": "3.5",
            },
        )
        for index, line in enumerate(lines):
            ElementTree.SubElement(
                contours,
                tag("path"),
                {
                    "id": f"{side}-outer-contour-{index + 1:03d}",
                    "class": "outer-contour",
                    "d": _polyline_command(line),
                },
            )
        detail_group = ElementTree.SubElement(
            group,
            tag("g"),
            {
                "id": f"{side}-anatomical-details",
                "class": "anatomical-details",
                "stroke-width": "1.5",
            },
        )
        for detail in details:
            ElementTree.SubElement(
                detail_group,
                tag("path"),
                {
                    "id": detail.line_id,
                    "class": detail.kind,
                    "d": _detail_command(detail.points),
                },
            )
    return ElementTree.tostring(root, encoding="unicode", short_empty_elements=True)


def _projected_union_outlines(
    vertices: NDArray[np.float64],
    faces: NDArray[np.int64],
    view_box: tuple[float, float, float, float],
    pixels_per_unit: int = _PIXELS_PER_UNIT,
    *,
    true_union: bool = False,
) -> tuple[tuple[Polyline, ...], NDArray[np.uint8]]:
    left, top, width, height = view_box
    mask = np.zeros(
        (math.ceil(height * pixels_per_unit), math.ceil(width * pixels_per_unit)),
        dtype=np.uint8,
    )
    triangles = np.rint((vertices[faces] - np.asarray([left, top])) * pixels_per_unit).astype(
        np.int32
    )
    if true_union:
        for triangle in triangles:
            cv2.fillConvexPoly(mask, triangle, (255.0,))
        # Remove raster-scale notches without changing anatomical-scale gaps.
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        softened = cv2.GaussianBlur(mask, (5, 5), sigmaX=0.9, sigmaY=0.9)
        _, mask = cv2.threshold(softened, 127, 255, cv2.THRESH_BINARY)
    else:
        # Preserve the frozen V2 renderer, including its historic parity mask.
        cv2.fillPoly(mask, list(triangles), (255.0,))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    ordered = sorted(
        contours,
        key=lambda contour: (
            -abs(float(cv2.contourArea(contour))),
            int(contour[:, 0, 0].min()),
            int(contour[:, 0, 1].min()),
        ),
    )
    result: list[Polyline] = []
    for contour in ordered:
        if abs(float(cv2.contourArea(contour))) < pixels_per_unit**2:
            continue
        simplified = cv2.approxPolyDP(contour, epsilon=0.35 * pixels_per_unit, closed=True)
        points = tuple(
            (
                left + float(point[0][0]) / pixels_per_unit,
                top + float(point[0][1]) / pixels_per_unit,
            )
            for point in simplified
        )
        if len(points) >= 3:
            result.append(points + (points[0],))
    if not result:
        raise ValueError("projected hand mesh produced no outer contour")
    return tuple(result), cast(NDArray[np.uint8], mask)


def _project_surface_detail_lines(
    side: HandName,
    landmarks: NDArray[np.float64],
    mesh: DeformedHandMesh,
    projected_mesh: NDArray[np.float64],
    camera_direction: NDArray[np.float64],
    anchor_world: NDArray[np.float64],
    right: NDArray[np.float64],
    up: NDArray[np.float64],
    scale: float,
    anchor: Point2,
    view_box: tuple[float, float, float, float],
    mask: NDArray[np.uint8],
    diagnostic: dict[str, object] | None = None,
) -> tuple[DetailLine, ...]:
    """Anchor semantic details, cull locally, and retain one useful fragment."""
    normal = palm_normal(landmarks, side)
    surface_curves = build_surface_curves(side, landmarks, mesh)
    deformed_curves = deform_surface_curves(surface_curves, mesh)
    orientation_visible = select_visible_details(
        deformed_curves,
        float(np.dot(normal, -camera_direction)),
        DEFAULT_SURFACE_DETAIL_PROFILE,
    )
    orientation_ids = {curve.curve_id for curve in orientation_visible}
    safe_mask: NDArray[np.uint8] = np.asarray(
        cv2.erode(mask, np.ones((3, 3), dtype=np.uint8), iterations=1),
        dtype=np.uint8,
    )
    depth_map = _projected_depth_map(
        projected_mesh, mesh.vertices, mesh.faces, camera_direction, view_box, _PIXELS_PER_UNIT
    )
    source_regions = mesh.source_mesh.face_regions if mesh.source_mesh is not None else ()
    details: list[DetailLine] = []
    records: list[dict[str, object]] = []
    for surface_curve, curve in zip(surface_curves, deformed_curves, strict=True):
        record: dict[str, object] = {
            "id": curve.curve_id,
            "kind": curve.kind,
            "surface": curve.surface,
            "priority": curve.priority,
            "orientation_selected": curve.curve_id in orientation_ids,
            "anchor_triangles": [anchor_point.triangle for anchor_point in surface_curve.anchors],
            "anchor_regions": sorted(
                {
                    source_regions[anchor_point.triangle]
                    for anchor_point in surface_curve.anchors
                    if source_regions
                }
            ),
        }
        if curve.curve_id not in orientation_ids:
            record["rejection"] = "global-orientation"
            records.append(record)
            continue
        triangles = mesh.vertices[
            mesh.faces[[anchor_point.triangle for anchor_point in surface_curve.anchors]]
        ]
        face_normals = np.cross(
            triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
        )
        lengths = np.linalg.norm(face_normals, axis=1)
        valid = lengths > 1e-12
        face_scores = np.full(len(face_normals), -1.0)
        face_scores[valid] = (face_normals[valid] / lengths[valid, None]) @ -camera_direction
        local_visible_fraction = float(np.mean(face_scores > -0.05))
        record["local_visible_fraction"] = round(local_visible_fraction, 4)
        if local_visible_fraction < 0.45:
            record["rejection"] = "local-orientation"
            records.append(record)
            continue
        projected_array = _project_vertices(curve.points, anchor_world, right, up, scale, anchor)
        depths = curve.points @ camera_direction
        left, top, _, _ = view_box
        visible_samples = 0
        for point, depth in zip(projected_array, depths, strict=True):
            x = round((float(point[0]) - left) * _PIXELS_PER_UNIT)
            y = round((float(point[1]) - top) * _PIXELS_PER_UNIT)
            if (
                0 <= x < depth_map.shape[1]
                and 0 <= y < depth_map.shape[0]
                and float(depth) <= float(depth_map[y, x]) + 0.004
            ):
                visible_samples += 1
        depth_visible_fraction = visible_samples / len(projected_array)
        record["self_depth_visible_fraction"] = round(depth_visible_fraction, 4)
        if depth_visible_fraction < 0.5:
            record["rejection"] = "self-occluded"
            records.append(record)
            continue
        projected: Polyline = tuple((float(point[0]), float(point[1])) for point in projected_array)
        projected = _smooth_detail_polyline(projected)
        fragments = clip_detail_paths(
            (projected,),
            safe_mask,
            view_box,
            pixels_per_unit=_PIXELS_PER_UNIT,
            minimum_fragment_length=2.25,
            samples_per_unit=4.0,
        )
        record["clipped_fragment_count"] = len(fragments)
        if not fragments:
            record["rejection"] = "mask-or-length"
            records.append(record)
            continue
        fragment = max(fragments, key=_polyline_length)
        record["retained_length"] = round(_polyline_length(fragment), 3)
        record["retained"] = True
        details.append(DetailLine(curve.curve_id, curve.kind, fragment))
        records.append(record)
    if diagnostic is not None:
        diagnostic.update(
            {
                "profile": SURFACE_DETAIL_PROFILE,
                "candidate_count": len(surface_curves),
                "orientation_selected_count": len(orientation_visible),
                "retained_count": len(details),
                "curves": records,
            }
        )
    return tuple(details)


def _smooth_detail_polyline(points: Polyline, passes: int = 2) -> Polyline:
    """Reduce triangle-to-triangle jitter while preserving curve endpoints."""
    result = points
    for _ in range(passes):
        if len(result) < 3:
            break
        smoothed: list[Point2] = [result[0]]
        for start, end in zip(result, result[1:], strict=False):
            smoothed.append(
                (
                    start[0] * 0.75 + end[0] * 0.25,
                    start[1] * 0.75 + end[1] * 0.25,
                )
            )
            smoothed.append(
                (
                    start[0] * 0.25 + end[0] * 0.75,
                    start[1] * 0.25 + end[1] * 0.75,
                )
            )
        smoothed.append(result[-1])
        result = tuple(smoothed)
    return result


def _project_detail_lines(
    side: HandName,
    landmarks: NDArray[np.float64],
    camera_direction: NDArray[np.float64],
    anchor_world: NDArray[np.float64],
    right: NDArray[np.float64],
    up: NDArray[np.float64],
    scale: float,
    anchor: Point2,
    view_box: tuple[float, float, float, float],
    mask: NDArray[np.uint8],
) -> tuple[DetailLine, ...]:
    wrist = landmarks[0]
    palm_normal = _unit(
        np.cross(landmarks[5] - wrist, landmarks[17] - wrist),
        f"{side} palm normal",
    )
    if side == "right":
        palm_normal = -palm_normal
    palm_width = _unit(landmarks[5] - landmarks[17], f"{side} palm width")
    eroded = mask
    candidates: list[tuple[str, DetailKind, NDArray[np.float64]]] = []

    fingers = (
        ("thumb", (1, 2, 3, 4)),
        ("index", (5, 6, 7, 8)),
        ("middle", (9, 10, 11, 12)),
        ("ring", (13, 14, 15, 16)),
        ("pinky", (17, 18, 19, 20)),
    )
    for finger, chain in fingers:
        joint_labels = ("mcp", "pip", "dip")
        for offset, joint_index in enumerate(chain[1:-1], start=1):
            previous = landmarks[chain[offset - 1]]
            center = landmarks[joint_index]
            following = landmarks[chain[offset + 1]]
            tangent = _unit(following - previous, f"{side} {finger} joint direction")
            across = np.cross(palm_normal, tangent)
            if float(np.linalg.norm(across)) <= 1e-9:
                across = palm_width
            else:
                across = _unit(across, f"{side} {finger} crease direction")
            segment = min(
                float(np.linalg.norm(center - previous)),
                float(np.linalg.norm(following - center)),
            )
            half_width = max(0.0018, segment * (0.24 if finger == "thumb" else 0.30))
            bend = tangent * segment * 0.035
            curve = np.asarray(
                [center - across * half_width, center - bend, center + across * half_width]
            )
            candidates.append(
                (
                    f"{side}-{finger}-{joint_labels[min(offset, 2)]}-crease",
                    "joint-crease",
                    curve,
                )
            )

    palm_toward_camera = float(np.dot(palm_normal, -camera_direction)) > 0.1
    if palm_toward_camera:
        index_mcp = landmarks[5]
        middle_mcp = landmarks[9]
        pinky_mcp = landmarks[17]
        palm_center = wrist * 0.48 + middle_mcp * 0.52
        palm_half_width = float(np.linalg.norm(index_mcp - pinky_mcp)) * 0.23
        palm_bend = _unit(middle_mcp - wrist, f"{side} palm direction")
        candidates.append(
            (
                f"{side}-central-palm-crease",
                "palm-crease",
                np.asarray(
                    [
                        palm_center + palm_width * palm_half_width,
                        palm_center - palm_bend * palm_half_width * 0.08,
                        palm_center - palm_width * palm_half_width,
                    ]
                ),
            )
        )
        thenar_start = wrist * 0.58 + landmarks[1] * 0.42
        thenar_mid = wrist * 0.40 + landmarks[2] * 0.30 + middle_mcp * 0.30
        thenar_end = wrist * 0.30 + middle_mcp * 0.70
        candidates.append(
            (
                f"{side}-thenar-crease",
                "palm-crease",
                np.asarray([thenar_start, thenar_mid, thenar_end]),
            )
        )

    details: list[DetailLine] = []
    for line_id, kind, curve in candidates:
        projected = _fit_projected_curve(
            curve,
            anchor_world,
            right,
            up,
            scale,
            anchor,
            view_box,
            eroded,
        )
        if projected is not None:
            details.append(DetailLine(line_id, kind, projected))
    return tuple(details)


def _fit_projected_curve(
    curve: NDArray[np.float64],
    anchor_world: NDArray[np.float64],
    right: NDArray[np.float64],
    up: NDArray[np.float64],
    scale: float,
    anchor: Point2,
    view_box: tuple[float, float, float, float],
    mask: NDArray[np.uint8],
) -> Polyline | None:
    projected = _project_vertices(curve, anchor_world, right, up, scale, anchor)
    center_index = len(projected) // 2
    center: Point2 = (float(projected[center_index, 0]), float(projected[center_index, 1]))
    snapped = _nearest_inside(center, mask, view_box, maximum_distance=18.0)
    if snapped is None:
        return None
    shift = np.asarray([snapped[0] - center[0], snapped[1] - center[1]])
    shifted = projected + shift
    shifted_center = shifted[center_index]
    for factor in (1.0, 0.8, 0.6, 0.4, 0.25):
        candidate = shifted_center + (shifted - shifted_center) * factor
        points: Polyline = tuple((float(point[0]), float(point[1])) for point in candidate)
        if all(_inside_mask(point, mask, view_box) for point in points):
            return points
    return None


def _nearest_inside(
    point: Point2,
    mask: NDArray[np.uint8],
    view_box: tuple[float, float, float, float],
    maximum_distance: float,
) -> Point2 | None:
    if _inside_mask(point, mask, view_box):
        return point
    left, top, _, _ = view_box
    target = np.asarray(
        [
            (point[1] - top) * _PIXELS_PER_UNIT,
            (point[0] - left) * _PIXELS_PER_UNIT,
        ]
    )
    pixels = np.argwhere(mask != 0)
    if len(pixels) == 0:
        return None
    distances = np.sum((pixels - target) ** 2, axis=1)
    nearest = pixels[int(np.argmin(distances))]
    if float(np.sqrt(np.min(distances))) > maximum_distance * _PIXELS_PER_UNIT:
        return None
    return (
        left + float(nearest[1]) / _PIXELS_PER_UNIT,
        top + float(nearest[0]) / _PIXELS_PER_UNIT,
    )


def _inside_mask(
    point: Point2,
    mask: NDArray[np.uint8],
    view_box: tuple[float, float, float, float],
) -> bool:
    left, top, _, _ = view_box
    x = int(round((point[0] - left) * _PIXELS_PER_UNIT))
    y = int(round((point[1] - top) * _PIXELS_PER_UNIT))
    return 0 <= x < mask.shape[1] and 0 <= y < mask.shape[0] and mask[y, x] != 0


def _project_vertices(
    vertices: NDArray[np.float64],
    anchor_world: NDArray[np.float64],
    right: NDArray[np.float64],
    up: NDArray[np.float64],
    scale: float,
    anchor: Point2,
) -> NDArray[np.float64]:
    relative = vertices - anchor_world
    result = np.column_stack(
        (
            anchor[0] + relative @ right * scale,
            anchor[1] - relative @ up * scale,
        )
    )
    if not np.all(np.isfinite(result)):
        raise ValueError("projected mesh coordinates must be finite")
    return result


def _polyline_command(line: Polyline) -> str:
    return " ".join(
        [
            f"M {_number(line[0][0])} {_number(line[0][1])}",
            *(f"L {_number(point[0])} {_number(point[1])}" for point in line[1:]),
        ]
    )


def _detail_command(points: Polyline) -> str:
    if len(points) == 3:
        return (
            f"M {_number(points[0][0])} {_number(points[0][1])} "
            f"Q {_number(points[1][0])} {_number(points[1][1])} "
            f"{_number(points[2][0])} {_number(points[2][1])}"
        )
    return _polyline_command(points)


def _bounds(lines: tuple[Polyline, ...]) -> tuple[float, float, float, float]:
    points = tuple(point for line in lines for point in line)
    if not points:
        raise ValueError("mesh silhouette produced no projected lines")
    return (
        min(point[0] for point in points),
        min(point[1] for point in points),
        max(point[0] for point in points),
        max(point[1] for point in points),
    )


def _outside(
    bounds: tuple[float, float, float, float],
    safe_area: tuple[float, float, float, float],
) -> bool:
    return (
        bounds[0] < safe_area[0]
        or bounds[1] < safe_area[1]
        or bounds[2] > safe_area[2]
        or bounds[3] > safe_area[3]
    )


def _unit(value: NDArray[np.float64], label: str) -> NDArray[np.float64]:
    if value.shape != (3,) or not np.all(np.isfinite(value)):
        raise ValueError(f"{label} must be a finite 3D vector")
    length = float(np.linalg.norm(value))
    if length <= 1e-12:
        raise ValueError(f"{label} must be non-zero")
    return value / length


def _number(value: float) -> str:
    rounded = round(float(value), 3)
    return "0" if rounded == 0 else f"{rounded:.3f}".rstrip("0").rstrip(".")


def render_bezier_line_art_svg(
    line_art: ProjectedLineArt,
    options: SvgRenderOptions,
    contour_profile: ContourProfile = DEFAULT_CONTOUR_PROFILE,
) -> str:
    """Write the V3 bounded-error cubic Bézier illustration variant."""

    def tag(name: str) -> str:
        return f"{{{SVG_NAMESPACE}}}{name}"

    root = ElementTree.Element(
        tag("svg"),
        {
            "viewBox": " ".join(_number(value) for value in line_art.view_box),
            "preserveAspectRatio": "xMidYMid meet",
            "role": "img",
            "aria-labelledby": "asset-title asset-desc",
        },
    )
    ElementTree.SubElement(root, tag("title"), {"id": "asset-title"}).text = options.title
    ElementTree.SubElement(root, tag("desc"), {"id": "asset-desc"}).text = options.description
    metadata = ElementTree.SubElement(root, tag("metadata"))
    metadata.text = json.dumps(
        {
            "asset_id": options.asset_id,
            "manifest": "manifest.json",
            "metadata_schema": "fingerspelling-svg-metadata/1.0",
            "style_profile": BEZIER_STYLE_PROFILE,
            "detail_profile": line_art.detail_profile,
            "contour_profile": contour_profile.profile_id,
            "contour_fit_error": contour_profile.max_fit_error,
            "publication_ready": False,
            "rendering_stage": "semantic-bezier-illustration",
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    if line_art.visibility_regions:
        definitions = ElementTree.SubElement(root, tag("defs"))
        for side in ("left", "right"):
            clip_path = ElementTree.SubElement(
                definitions,
                tag("clipPath"),
                {"id": f"visible-{side}", "clipPathUnits": "userSpaceOnUse"},
            )
            command = " ".join(
                _polyline_command(path) + " Z" for path in line_art.visibility_regions.get(side, ())
            )
            ElementTree.SubElement(
                clip_path,
                tag("path"),
                {"d": command, "fill-rule": "evenodd", "clip-rule": "evenodd"},
            )
    art = ElementTree.SubElement(
        root,
        tag("g"),
        {
            "id": "sign-art",
            "fill": "none",
            "stroke": "currentColor",
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
        },
    )
    sides: tuple[tuple[HandName, tuple[Polyline, ...], tuple[DetailLine, ...]], ...] = (
        ("left", line_art.left, line_art.left_details),
        ("right", line_art.right, line_art.right_details),
    )
    for side, lines, details in sides:
        if options.hand not in (side, "both"):
            continue
        paths = vectorize_contours(lines, side=side, profile=contour_profile)
        group_attributes = {"id": f"hand-{side}", "class": f"hand hand-{side}"}
        if line_art.visibility_regions:
            group_attributes["clip-path"] = f"url(#visible-{side})"
        group = ElementTree.SubElement(art, tag("g"), group_attributes)
        contours = ElementTree.SubElement(
            group,
            tag("g"),
            {
                "id": f"{side}-outer-contours",
                "class": "outer-contours bezier-contours",
                "stroke-width": _number(contour_profile.outer_stroke_width),
            },
        )
        for path in paths:
            ElementTree.SubElement(
                contours,
                tag("path"),
                {
                    "id": path.path_id,
                    "class": "outer-contour bezier-contour",
                    "d": _bezier_command(path),
                },
            )
        detail_group = ElementTree.SubElement(
            group,
            tag("g"),
            {
                "id": f"{side}-anatomical-details",
                "class": "anatomical-details",
                "stroke-width": _number(contour_profile.detail_stroke_width),
            },
        )
        for detail in details:
            ElementTree.SubElement(
                detail_group,
                tag("path"),
                {
                    "id": detail.line_id,
                    "class": detail.kind,
                    "d": _detail_command(detail.points),
                },
            )
    return ElementTree.tostring(root, encoding="unicode", short_empty_elements=True)


def _bezier_command(path: VectorPath) -> str:
    if not path.segments:
        raise ValueError("Bézier path must contain at least one segment")
    commands = [f"M {_number(path.segments[0].start[0])} {_number(path.segments[0].start[1])}"]
    commands.extend(
        "C "
        f"{_number(segment.control1[0])} {_number(segment.control1[1])} "
        f"{_number(segment.control2[0])} {_number(segment.control2[1])} "
        f"{_number(segment.end[0])} {_number(segment.end[1])}"
        for segment in path.segments
    )
    if path.closed:
        commands.append("Z")
    return " ".join(commands)
