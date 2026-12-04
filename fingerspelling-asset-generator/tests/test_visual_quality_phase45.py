from __future__ import annotations

import json
from pathlib import Path

from cv_experiment.schema3 import load_sign_skeleton

from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.line_art_renderer import (
    project_mesh_line_art,
    render_line_art_svg,
)
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.pose_constraints import (
    contact_constraints_from_image_observations,
)
from fingerspelling_asset_generator.pose_retarget import retarget_pose_constrained
from fingerspelling_asset_generator.svg_asset import CameraSnapshot, SvgRenderOptions

REPOSITORY = Path(__file__).resolve().parents[2]
CASE = Path(__file__).parent / "fixtures" / "illustration_golden" / "v2" / "E_05"
ASSET = REPOSITORY / "hand-assets" / "opengameart-fps-arms-cc0-v2"


def _read(path: Path) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def test_e_contact_pose_records_anatomical_anchors_and_local_occlusion() -> None:
    asset = load_rigged_hand_asset(ASSET)
    skeleton = load_sign_skeleton(CASE / "source")
    expected = _read(CASE / "expected.json")
    body = _read(CASE / "source" / "body.json")
    contacts = contact_constraints_from_image_observations(
        skeleton,
        tuple(
            (int(item["left_landmark"]), int(item["right_landmark"]))
            for item in expected["contact_candidates"]
        ),
        body["metadata"]["image_observations"],
    )
    pose = retarget_pose_constrained(asset, skeleton, contacts)
    assert pose.render_skeleton is not None
    projected = project_mesh_line_art(
        pose.render_skeleton,
        CameraSnapshot(**_read(CASE / "camera.json")),
        linear_blend_skin(asset.left_mesh, pose.bone_transforms),
        linear_blend_skin(asset.right_mesh, pose.bone_transforms),
    )

    assert projected.presentation_order == "local-depth-v1"
    assert projected.depth_inferred is True
    assert projected.visibility_regions["left"]
    assert projected.visibility_regions["right"]
    occlusion = projected.diagnostics["occlusion"]
    assert occlusion["method"] == "local-depth-v1"
    assert occlusion["overlap_pixels"] > 0
    assert occlusion["left_hidden_pixels"] + occlusion["right_hidden_pixels"] > 0

    for side in ("left", "right"):
        diagnostic = projected.diagnostics[side]
        assert diagnostic["candidate_count"] == 22
        assert diagnostic["fallback_used"] is False
        assert diagnostic["retained_count"] >= 8
        for curve in diagnostic["curves"]:
            for finger in ("thumb", "index", "middle", "ring", "pinky"):
                if f"-{finger}-" in curve["id"]:
                    assert curve["anchor_regions"] == [finger]

    svg = render_line_art_svg(
        projected,
        SvgRenderOptions("e-contact", "E contact", "Phase 4.5 occlusion", "both"),
    )
    assert 'clipPath id="visible-left"' in svg
    assert 'clipPath id="visible-right"' in svg
    assert 'clip-path="url(#visible-left)"' in svg
    assert 'fill-rule="evenodd"' in svg
