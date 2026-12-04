from __future__ import annotations

import numpy as np

from fingerspelling_asset_generator.surface_details import (
    DeformedSurfaceCurve,
    SurfaceDetailProfile,
    clip_detail_paths,
    select_visible_details,
)


def _curve(visibility: str, curve_id: str) -> DeformedSurfaceCurve:
    points = np.asarray([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]])
    points.setflags(write=False)
    return DeformedSurfaceCurve(
        curve_id=curve_id,
        side="left",
        surface="palm" if visibility == "palm-facing" else "dorsal",
        kind="palm-crease" if visibility == "palm-facing" else "nail",
        points=points,
        visibility=visibility,  # type: ignore[arg-type]
        priority=50,
    )


def test_visibility_selects_only_the_camera_facing_surface() -> None:
    curves = (_curve("palm-facing", "palm"), _curve("dorsal-facing", "dorsal"))

    assert [curve.curve_id for curve in select_visible_details(curves, 0.5)] == ["palm"]
    assert [curve.curve_id for curve in select_visible_details(curves, -0.5)] == ["dorsal"]
    assert select_visible_details(curves, 0.0) == ()


def test_visibility_threshold_is_versioned_in_profile() -> None:
    curves = (_curve("palm-facing", "palm"),)
    profile = SurfaceDetailProfile(facing_threshold=0.4)

    assert select_visible_details(curves, 0.3, profile) == ()
    assert select_visible_details(curves, 0.5, profile) == curves


def test_mask_clipping_splits_paths_and_removes_short_fragments() -> None:
    mask = np.zeros((20, 20), dtype=np.uint8)
    mask[4:16, 4:16] = 255
    path = ((-1.0, 2.0), (2.0, 2.0), (6.0, 2.0))
    fragments = clip_detail_paths(
        (path,),
        mask,
        (0.0, 0.0, 5.0, 5.0),
        pixels_per_unit=4,
        minimum_fragment_length=1.0,
        samples_per_unit=8.0,
    )

    assert len(fragments) == 1
    assert all(mask[int(round(y * 4)), int(round(x * 4))] != 0 for x, y in fragments[0])
    assert (
        sum(
            np.hypot(b[0] - a[0], b[1] - a[1])
            for a, b in zip(fragments[0], fragments[0][1:], strict=False)
        )
        >= 1.0
    )


def test_mask_clipping_rejects_subthreshold_remnant() -> None:
    mask = np.full((8, 8), 255, dtype=np.uint8)

    assert (
        clip_detail_paths(
            (((0.0, 0.0), (0.2, 0.0)),),
            mask,
            (0.0, 0.0, 2.0, 2.0),
            pixels_per_unit=4,
            minimum_fragment_length=1.5,
        )
        == ()
    )
