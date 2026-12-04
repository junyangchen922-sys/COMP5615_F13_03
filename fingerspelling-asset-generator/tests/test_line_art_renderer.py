from __future__ import annotations

import json
from pathlib import Path
from xml.etree import ElementTree

from cv_experiment.schema3 import default_sign_skeleton

from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.illustration_quality import analyze_projected_line_art
from fingerspelling_asset_generator.line_art_renderer import (
    BEZIER_STYLE_PROFILE,
    DETAIL_PROFILE,
    STYLE_PROFILE,
    project_mesh_line_art,
    render_bezier_line_art_svg,
    render_line_art_svg,
)
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.pose_retarget import retarget_pose
from fingerspelling_asset_generator.surface_details import SURFACE_DETAIL_PROFILE
from fingerspelling_asset_generator.svg_asset import (
    CameraSnapshot,
    SvgRenderOptions,
    validate_svg_text,
)

ASSET_ROOT = Path(__file__).resolve().parents[2] / "hand-assets" / "opengameart-fps-arms-cc0-v1"


def _camera(direction=(0.0, 0.0, 1.0)) -> CameraSnapshot:
    return CameraSnapshot(
        position=(0.0, 0.0, -3.0),
        focal_point=(0.0, 0.0, 0.0),
        view_up=(0.0, 1.0, 0.0),
        direction=direction,
    )


def _line_art(
    direction=(0.0, 0.0, 1.0),
    detail_profile: str = SURFACE_DETAIL_PROFILE,
):
    asset = load_rigged_hand_asset(ASSET_ROOT)
    skeleton = default_sign_skeleton("BSL", "B")
    pose = retarget_pose(asset, skeleton)
    left = linear_blend_skin(asset.left_mesh, pose.bone_transforms)
    right = linear_blend_skin(asset.right_mesh, pose.bone_transforms)
    return project_mesh_line_art(
        skeleton,
        _camera(direction),
        left,
        right,
        detail_profile=detail_profile,
    )


def test_real_rigged_mesh_produces_both_hand_contours() -> None:
    line_art = _line_art()

    assert line_art.left
    assert line_art.right
    assert line_art.left_details
    assert line_art.right_details
    assert any(detail.kind == "joint-crease" for detail in line_art.left_details)
    assert any(detail.kind == "palm-crease" for detail in line_art.left_details)
    assert all(len(line) >= 2 for line in line_art.left + line_art.right)
    assert line_art.bounds["left"][0] < line_art.bounds["left"][2]
    assert line_art.bounds["right"][1] < line_art.bounds["right"][3]


def test_free_camera_direction_changes_mesh_contours() -> None:
    front = _line_art()
    oblique = _line_art((2**-0.5, 0.0, 2**-0.5))

    assert oblique.left != front.left
    assert oblique.right != front.right
    assert oblique.scale == front.scale


def test_mesh_svg_is_deterministic_accessible_and_inherits_color() -> None:
    line_art = _line_art()
    options = SvgRenderOptions(
        "bsl-b-static-both",
        "BSL letter B",
        "Rigged mesh silhouette preview.",
        "both",
        STYLE_PROFILE,
    )

    text = render_line_art_svg(line_art, options)
    validate_svg_text(text)
    assert text == render_line_art_svg(line_art, options)
    assert 'id="hand-left"' in text and 'id="hand-right"' in text
    assert 'stroke="currentColor"' in text
    root = ElementTree.fromstring(text)
    metadata = root.find("{http://www.w3.org/2000/svg}metadata")
    value = json.loads(metadata.text or "")
    assert value["rendering_stage"] == "rigged-mesh-illustration"
    assert value["publication_ready"] is False
    assert value["detail_profile"] == SURFACE_DETAIL_PROFILE
    assert 'class="joint-crease"' in text
    assert 'class="palm-crease"' in text


def test_bezier_svg_is_deterministic_bounded_and_keeps_v2_fallback() -> None:
    line_art = _line_art()
    options = SvgRenderOptions(
        "bsl-b-static-both-v3",
        "BSL letter B",
        "Bounded-error cubic Bézier silhouette.",
        "both",
        BEZIER_STYLE_PROFILE,
    )

    text = render_bezier_line_art_svg(line_art, options)
    fallback = render_line_art_svg(line_art, options)

    validate_svg_text(text)
    assert text == render_bezier_line_art_svg(line_art, options)
    assert text != fallback
    assert 'class="outer-contour bezier-contour"' in text
    assert " C " in text and " Z" in text
    assert 'stroke-width="2.8"' in text
    assert 'stroke-width="1.35"' in text
    root = ElementTree.fromstring(text)
    metadata = root.find("{http://www.w3.org/2000/svg}metadata")
    value = json.loads(metadata.text or "")
    assert value["rendering_stage"] == "semantic-bezier-illustration"
    assert value["style_profile"] == BEZIER_STYLE_PROFILE
    assert value["contour_profile"] == "semantic-bezier-contour-v1"
    assert value["contour_fit_error"] == 0.75


def test_surface_details_follow_camera_side_and_keep_procedural_fallback() -> None:
    palm = _line_art()
    dorsal = _line_art((0.0, 0.0, -1.0))
    fallback = _line_art(detail_profile=DETAIL_PROFILE)

    palm_kinds = {detail.kind for detail in palm.left_details + palm.right_details}
    dorsal_kinds = {detail.kind for detail in dorsal.left_details + dorsal.right_details}
    fallback_kinds = {detail.kind for detail in fallback.left_details + fallback.right_details}

    assert "palm-crease" in palm_kinds
    assert "nail" not in palm_kinds
    assert "palm-crease" not in dorsal_kinds
    assert analyze_projected_line_art(palm).total_detail_outside_mask_samples == 0
    assert analyze_projected_line_art(dorsal).total_detail_outside_mask_samples == 0
    assert fallback.detail_profile == DETAIL_PROFILE
    assert fallback_kinds <= {"joint-crease", "palm-crease"}
