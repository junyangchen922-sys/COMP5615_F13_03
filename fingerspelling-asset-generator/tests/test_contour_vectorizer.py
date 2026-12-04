from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from cv_experiment.schema3 import load_sign_skeleton

from fingerspelling_asset_generator.contour_vectorizer import (
    DEFAULT_CONTOUR_PROFILE,
    ContourVectorizationError,
    clean_mask_contours,
    count_path_self_intersections,
    flatten_vector_path,
    split_at_semantic_features,
    validate_vector_path,
    vectorize_contours,
)
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.line_art_renderer import project_mesh_line_art
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.pose_constraints import (
    contact_constraints_from_image_observations,
)
from fingerspelling_asset_generator.pose_retarget import retarget_pose_constrained
from fingerspelling_asset_generator.svg_asset import CameraSnapshot

REPOSITORY = Path(__file__).resolve().parents[2]
ASSET = REPOSITORY / "hand-assets" / "opengameart-fps-arms-cc0-v2"
GOLDEN = Path(__file__).parent / "fixtures" / "illustration_golden" / "v2"


def _circle(count: int = 64):
    points = tuple(
        (
            40.0 + 20.0 * float(np.cos(2.0 * np.pi * index / count)),
            40.0 + 14.0 * float(np.sin(2.0 * np.pi * index / count)),
        )
        for index in range(count)
    )
    return points + (points[0],)


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _golden_line_art(case_name: str):
    case = GOLDEN / case_name
    expected = _read(case / "expected.json")
    body = _read(case / "source" / "body.json")
    camera = CameraSnapshot(**_read(case / "camera.json"))
    skeleton = load_sign_skeleton(case / "source")
    pairs = tuple(
        (item["left_landmark"], item["right_landmark"]) for item in expected["contact_candidates"]
    )
    contacts = contact_constraints_from_image_observations(
        skeleton,
        pairs,
        body["metadata"]["image_observations"],
    )
    asset = load_rigged_hand_asset(ASSET)
    pose = retarget_pose_constrained(asset, skeleton, contacts)
    assert pose.render_skeleton is not None
    return project_mesh_line_art(
        pose.render_skeleton,
        camera,
        linear_blend_skin(asset.left_mesh, pose.bone_transforms),
        linear_blend_skin(asset.right_mesh, pose.bone_transforms),
    )


def test_cleanup_has_stable_seam_and_clockwise_screen_winding() -> None:
    square = (
        (10.0, 10.0),
        (20.0, 10.0),
        (20.0, 20.0),
        (10.0, 20.0),
        (10.0, 10.0),
    )

    forward = clean_mask_contours((square,))
    reverse = clean_mask_contours((tuple(reversed(square)),))

    assert forward == reverse
    assert forward[0][0] == (10.0, 10.0)
    assert forward[0][-1] == forward[0][0]


def test_semantic_sections_protect_extrema_and_cover_closed_contour() -> None:
    sections = split_at_semantic_features(_circle())

    assert len(sections) >= 4
    assert sections[0].start_index == 0
    assert all(len(section.points) >= 2 for section in sections)
    assert all(
        first.points[-1] == second.points[0]
        for first, second in zip(sections, sections[1:] + sections[:1], strict=True)
    )


def test_circle_fits_to_closed_bounded_error_cubics_deterministically() -> None:
    contour = _circle()

    first = vectorize_contours((contour,), side="left")
    second = vectorize_contours((contour,), side="left")
    validation = validate_vector_path(first[0], contour)
    flattened = flatten_vector_path(first[0])

    assert first == second
    assert validation.valid
    assert validation.maximum_source_error <= DEFAULT_CONTOUR_PROFILE.max_fit_error
    assert count_path_self_intersections(flattened) == 0
    assert len(first[0].segments) < len(contour) - 1
    assert first[0].winding == "clockwise-screen"


def test_self_intersecting_source_is_rejected_instead_of_smoothed_over() -> None:
    bow = (
        (0.0, 0.0),
        (10.0, 10.0),
        (0.0, 10.0),
        (10.0, 0.0),
        (0.0, 0.0),
    )

    with pytest.raises(ContourVectorizationError, match="failed vector validation"):
        vectorize_contours((bow,), side="right")


@pytest.mark.parametrize("case_name", ["B_05", "E_05", "F_05", "M_05"])
def test_golden_contours_meet_phase3_error_and_intersection_gates(
    case_name: str,
) -> None:
    line_art = _golden_line_art(case_name)

    for side, contours in (("left", line_art.left), ("right", line_art.right)):
        paths = vectorize_contours(contours, side=side)
        assert len(paths) == len(contours)
        for path, contour in zip(paths, contours, strict=True):
            validation = validate_vector_path(path, contour)
            assert validation.valid
            assert validation.maximum_source_error <= 0.75
            assert validation.self_intersection_count == 0
            assert flatten_vector_path(path)[0] == flatten_vector_path(path)[-1]
