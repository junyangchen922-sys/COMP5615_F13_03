from __future__ import annotations

import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from cv_experiment.schema3 import default_sign_skeleton, load_sign_skeleton

from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.illustration_quality import (
    QUALITY_SCHEMA,
    analyze_projected_line_art,
    count_polyline_self_intersections,
    encode_png,
    minimum_polyline_distance,
    rasterize_projected_line_art,
)
from fingerspelling_asset_generator.line_art_renderer import (
    DETAIL_PROFILE,
    STYLE_PROFILE,
    project_mesh_line_art,
    render_line_art_svg,
)
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.pose_retarget import retarget_pose
from fingerspelling_asset_generator.svg_asset import CameraSnapshot, SvgRenderOptions

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
ASSET_ROOT = REPOSITORY_ROOT / "hand-assets" / "opengameart-fps-arms-cc0-v1"
FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "illustration_golden" / "v2"
CASES = ("B_05", "E_05", "F_05", "M_05")


def _camera(data: dict[str, object] | None = None) -> CameraSnapshot:
    if data is None:
        return CameraSnapshot(
            position=(0.0, 0.0, -3.0),
            focal_point=(0.0, 0.0, 0.0),
            view_up=(0.0, 1.0, 0.0),
            direction=(0.0, 0.0, 1.0),
        )
    return CameraSnapshot(
        position=tuple(data["position"]),
        focal_point=tuple(data["focal_point"]),
        view_up=tuple(data["view_up"]),
        direction=tuple(data["direction"]),
        projection=data["projection"],
    )


def _projected(skeleton, camera: CameraSnapshot | None = None):
    asset = load_rigged_hand_asset(ASSET_ROOT)
    pose = retarget_pose(asset, skeleton)
    return project_mesh_line_art(
        skeleton,
        camera or _camera(),
        linear_blend_skin(asset.left_mesh, pose.bone_transforms),
        linear_blend_skin(asset.right_mesh, pose.bone_transforms),
        detail_profile=DETAIL_PROFILE,
    )


def _read_json(path: Path) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def test_quality_report_is_stable_and_measures_both_hands() -> None:
    report = analyze_projected_line_art(_projected(default_sign_skeleton("BSL", "B")))

    assert report.schema == QUALITY_SCHEMA
    assert report.to_json() == report.to_json()
    assert report.left.contour_count > 0 and report.right.contour_count > 0
    assert report.left.closed_contour_count == report.left.contour_count
    assert report.right.closed_contour_count == report.right.contour_count
    assert report.total_self_intersections == 0
    assert report.total_detail_outside_mask_samples == 0
    assert report.minimum_contour_distance >= 0.0
    assert not report.clipped
    assert json.loads(report.to_json()) == report.to_dict()


def test_headless_preview_is_read_only_rgb_and_png_encodable() -> None:
    image = rasterize_projected_line_art(
        _projected(default_sign_skeleton("BSL", "B")), output_size=256
    )
    encoded = encode_png(image)

    assert image.shape == (256, 256, 3)
    assert image.dtype == np.uint8
    assert not image.flags.writeable
    assert encoded.startswith(b"\x89PNG\r\n\x1a\n")
    assert np.any(image != 255)


@pytest.mark.parametrize(
    ("polyline", "expected"),
    [
        (((0.0, 0.0), (2.0, 2.0), (0.0, 2.0), (2.0, 0.0)), 1),
        (((0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 0.0)), 0),
    ],
)
def test_self_intersection_count_ignores_adjacent_segments(polyline, expected) -> None:
    assert count_polyline_self_intersections(polyline) == expected


def test_minimum_distance_detects_crossing_and_separation() -> None:
    crossing = minimum_polyline_distance(
        (((0.0, 0.0), (2.0, 2.0)),),
        (((0.0, 2.0), (2.0, 0.0)),),
    )
    separated = minimum_polyline_distance(
        (((0.0, 0.0), (1.0, 0.0)),),
        (((0.0, 2.0), (1.0, 2.0)),),
    )

    assert crossing == 0.0
    assert separated == pytest.approx(2.0)


@pytest.mark.parametrize("case_name", CASES)
def test_v2_golden_fixture_reproduces_svg_and_quality(case_name: str) -> None:
    case = FIXTURE_ROOT / case_name
    expected = _read_json(case / "expected.json")
    camera_data = _read_json(case / "camera.json")
    baseline = _read_json(case / "baseline-quality.json")
    skeleton = load_sign_skeleton(case / "source")
    projected = _projected(skeleton, _camera(camera_data))
    svg = render_line_art_svg(
        projected,
        SvgRenderOptions(
            asset_id=f"golden-{case_name.lower().replace('_', '-')}",
            title=f"Golden baseline {case_name}",
            description="Deterministic V2 rigged-hand illustration baseline.",
            hand="both",
            style_profile=STYLE_PROFILE,
        ),
    )

    assert expected["sample_id"] == case_name
    assert expected["language"] == skeleton.sign_language
    assert expected["symbol"] == skeleton.symbol
    assert expected["publication_ready"] is False
    assert svg == (case / "baseline.svg").read_text(encoding="utf-8")
    assert baseline["quality"] == analyze_projected_line_art(projected).to_dict()
    assert baseline["svg_sha256"] == hashlib.sha256(svg.encode()).hexdigest()
    for name in ("body.json", "left_hand.json", "right_hand.json"):
        data = (case / "source" / name).read_bytes()
        assert baseline["source_sha256"][name] == hashlib.sha256(data).hexdigest()

    preview = (case / "baseline-preview.png").read_bytes()
    assert baseline["preview_sha256"] == hashlib.sha256(preview).hexdigest()
    decoded = cv2.imdecode(np.frombuffer(preview, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert decoded.shape == (512, 512, 3)


def test_quality_rejects_invalid_raster_configuration() -> None:
    projected = _projected(default_sign_skeleton("BSL", "B"))

    with pytest.raises(ValueError, match="pixels_per_unit"):
        analyze_projected_line_art(projected, pixels_per_unit=0)
    with pytest.raises(ValueError, match="output_size"):
        rasterize_projected_line_art(projected, output_size=0)
