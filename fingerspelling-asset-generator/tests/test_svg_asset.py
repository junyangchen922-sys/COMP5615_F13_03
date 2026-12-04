from __future__ import annotations

import json
import re
from dataclasses import replace
from xml.etree import ElementTree

import pytest
from cv_experiment.schema3 import default_sign_skeleton

from fingerspelling_asset_generator.svg_asset import (
    DEFAULT_LAYOUT_PROFILE,
    CameraSnapshot,
    SvgRenderOptions,
    project_skeleton,
    render_svg,
    validate_svg_text,
)


def front_camera(
    *,
    position: tuple[float, float, float] = (0.0, 0.0, -3.0),
    focal_point: tuple[float, float, float] = (0.0, 0.0, 0.0),
    view_up: tuple[float, float, float] = (0.0, 1.0, 0.0),
    direction: tuple[float, float, float] = (0.0, 0.0, 1.0),
    parallel_scale: float | None = None,
) -> CameraSnapshot:
    return CameraSnapshot(
        position=position,
        focal_point=focal_point,
        view_up=view_up,
        direction=direction,
        parallel_scale=parallel_scale,
    )


def test_projection_uses_fixed_viewbox_and_shoulder_scale() -> None:
    skeleton = default_sign_skeleton("BSL", "B")

    projected = project_skeleton(skeleton, front_camera())

    assert projected.view_box == (0.0, 0.0, 512.0, 512.0)
    assert projected.anchor == pytest.approx(DEFAULT_LAYOUT_PROFILE.anchor_position)
    shoulder_width = abs(
        skeleton.body.right_shoulder.x - skeleton.body.left_shoulder.x
    )
    assert projected.scale == pytest.approx(180.0 / shoulder_width)
    assert len(projected.left_hand) == len(projected.right_hand) == 21


def test_zoom_and_pan_do_not_change_standardized_projection() -> None:
    skeleton = default_sign_skeleton("BSL", "B")
    baseline = project_skeleton(skeleton, front_camera())
    moved = project_skeleton(
        skeleton,
        front_camera(
            position=(20.0, -5.0, -60.0),
            focal_point=(20.0, -5.0, -57.0),
            parallel_scale=99.0,
        ),
    )

    assert moved.left_hand == baseline.left_hand
    assert moved.right_hand == baseline.right_hand
    assert moved.scale == baseline.scale


def test_camera_rotation_changes_projection_without_splitting_hand_transform() -> None:
    skeleton = default_sign_skeleton("BSL", "B")
    front = project_skeleton(skeleton, front_camera())
    oblique = project_skeleton(
        skeleton,
        front_camera(direction=(2**-0.5, 0.0, 2**-0.5)),
    )

    assert oblique.left_hand != front.left_hand
    assert oblique.right_hand != front.right_hand
    assert oblique.scale == front.scale


@pytest.mark.parametrize(
    ("direction", "view_up"),
    [
        ((0.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
        ((0.0, 0.0, 1.0), (0.0, 0.0, 2.0)),
        ((float("nan"), 0.0, 1.0), (0.0, 1.0, 0.0)),
    ],
)
def test_projection_rejects_degenerate_camera(direction, view_up) -> None:
    with pytest.raises(ValueError, match="camera"):
        project_skeleton(
            default_sign_skeleton("BSL", "B"),
            front_camera(direction=direction, view_up=view_up),
        )


def test_projection_rejects_degenerate_shoulder_reference() -> None:
    skeleton = default_sign_skeleton("BSL", "B")
    body = replace(skeleton.body, right_shoulder=skeleton.body.left_shoulder)

    with pytest.raises(ValueError, match="shoulder"):
        project_skeleton(replace(skeleton, body=body), front_camera())


def test_svg_is_static_accessible_current_color_hand_art() -> None:
    skeleton = default_sign_skeleton("BSL", "B")
    projected = project_skeleton(skeleton, front_camera())

    text = render_svg(
        projected,
        SvgRenderOptions(
            asset_id="bsl-b-static-both",
            title="BSL letter B",
            description="Static line-art representation using both hands.",
            hand="both",
        ),
    )
    validate_svg_text(text)
    root = ElementTree.fromstring(text)

    assert root.attrib["viewBox"] == "0 0 512 512"
    assert "width" not in root.attrib and "height" not in root.attrib
    assert root.attrib["role"] == "img"
    assert "currentColor" in text
    assert 'id="hand-left"' in text and 'id="hand-right"' in text
    metadata = root.find("{http://www.w3.org/2000/svg}metadata")
    assert metadata is not None
    metadata_value = json.loads(metadata.text or "")
    assert metadata_value["publication_ready"] is False
    assert metadata_value["rendering_stage"] == "skeleton-debug"
    assert not re.search(r"#[0-9a-fA-F]{3,8}|rgb\(|\bblack\b", text)
    assert all(word not in text.lower() for word in ("arrow", "ghost", "caption"))


def test_svg_hand_option_controls_emitted_groups() -> None:
    projected = project_skeleton(default_sign_skeleton("ASL", "A"), front_camera())

    left = render_svg(
        projected,
        SvgRenderOptions("asl-a-static-left", "ASL letter A", "Left hand.", "left"),
    )

    assert 'id="hand-left"' in left
    assert 'id="hand-right"' not in left


def test_svg_is_deterministic() -> None:
    projected = project_skeleton(default_sign_skeleton("BSL", "B"), front_camera())
    options = SvgRenderOptions(
        "bsl-b-static-both", "BSL letter B", "Both hands.", "both"
    )

    assert render_svg(projected, options) == render_svg(projected, options)


@pytest.mark.parametrize(
    "malicious",
    [
        '<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>',
        '<svg xmlns="http://www.w3.org/2000/svg"><foreignObject/></svg>',
        '<svg xmlns="http://www.w3.org/2000/svg"><path stroke="#000"/></svg>',
    ],
)
def test_svg_validator_rejects_active_content_and_fixed_color(malicious: str) -> None:
    with pytest.raises(ValueError):
        validate_svg_text(malicious)
