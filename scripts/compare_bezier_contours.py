"""Compare Phase 2 polyline contours with Phase 3 cubic Bézier output."""

from __future__ import annotations

import argparse
import json
import statistics
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from fingerspelling_asset_generator.contour_vectorizer import (
    DEFAULT_CONTOUR_PROFILE,
    flatten_vector_path,
    validate_vector_path,
    vectorize_contours,
)
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.illustration_quality import (
    analyze_projected_line_art,
    encode_png,
    rasterize_projected_line_art,
)
from fingerspelling_asset_generator.line_art_renderer import (
    BEZIER_STYLE_PROFILE,
    STYLE_PROFILE,
    project_mesh_line_art,
    render_bezier_line_art_svg,
    render_line_art_svg,
)
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.pose_constraints import (
    contact_constraints_from_image_observations,
)
from fingerspelling_asset_generator.pose_retarget import retarget_pose_constrained
from fingerspelling_asset_generator.svg_asset import CameraSnapshot, SvgRenderOptions

from cv_experiment.schema3 import load_sign_skeleton

REPOSITORY = Path(__file__).resolve().parents[1]
DEFAULT_GOLDEN = (
    REPOSITORY
    / "fingerspelling-asset-generator"
    / "tests"
    / "fixtures"
    / "illustration_golden"
    / "v2"
)
DEFAULT_ASSET = REPOSITORY / "hand-assets" / "opengameart-fps-arms-cc0-v2"
DEFAULT_OUTPUT = REPOSITORY / "output" / "phase3-bezier-contours"


def compare(
    golden_root: Path = DEFAULT_GOLDEN,
    asset_root: Path = DEFAULT_ASSET,
    output: Path = DEFAULT_OUTPUT,
    *,
    repeats: int = 5,
) -> dict[str, Any]:
    if repeats <= 0:
        raise ValueError("repeats must be positive")
    output.mkdir(parents=True, exist_ok=True)
    asset = load_rigged_hand_asset(asset_root)
    cases: list[dict[str, Any]] = []
    montage_rows: list[np.ndarray] = []
    small_rows: list[np.ndarray] = []

    for case in sorted(path for path in golden_root.iterdir() if path.is_dir()):
        expected = _read(case / "expected.json")
        body = _read(case / "source" / "body.json")
        camera = CameraSnapshot(**_read(case / "camera.json"))
        skeleton = load_sign_skeleton(case / "source")
        pairs = tuple(
            (int(item["left_landmark"]), int(item["right_landmark"]))
            for item in expected["contact_candidates"]
        )
        contacts = contact_constraints_from_image_observations(
            skeleton,
            pairs,
            body["metadata"]["image_observations"],
        )
        pose = retarget_pose_constrained(asset, skeleton, contacts)
        assert pose.render_skeleton is not None
        line_art = project_mesh_line_art(
            pose.render_skeleton,
            camera,
            linear_blend_skin(asset.left_mesh, pose.bone_transforms),
            linear_blend_skin(asset.right_mesh, pose.bone_transforms),
        )

        timings: list[float] = []
        for _ in range(repeats):
            started = time.perf_counter()
            left_paths = vectorize_contours(line_art.left, side="left")
            right_paths = vectorize_contours(line_art.right, side="right")
            timings.append((time.perf_counter() - started) * 1000.0)

        flattened = replace(
            line_art,
            left=tuple(flatten_vector_path(path) for path in left_paths),
            right=tuple(flatten_vector_path(path) for path in right_paths),
        )
        v2_svg = render_line_art_svg(
            line_art,
            _options(case.name, STYLE_PROFILE, "polyline"),
        )
        v3_svg = render_bezier_line_art_svg(
            line_art,
            _options(case.name, BEZIER_STYLE_PROFILE, "bezier"),
        )
        (output / f"{case.name}-polyline.svg").write_text(v2_svg, encoding="utf-8")
        (output / f"{case.name}-bezier.svg").write_text(v3_svg, encoding="utf-8")
        polyline_png = rasterize_projected_line_art(line_art)
        bezier_png = rasterize_projected_line_art(flattened)
        (output / f"{case.name}-polyline.png").write_bytes(encode_png(polyline_png))
        (output / f"{case.name}-bezier.png").write_bytes(encode_png(bezier_png))
        small_rows.append(
            np.hstack(
                (
                    cv2.resize(polyline_png, (128, 128), interpolation=cv2.INTER_AREA),
                    cv2.resize(bezier_png, (128, 128), interpolation=cv2.INTER_AREA),
                )
            )
        )
        montage_rows.append(
            np.hstack(
                (
                    _label(polyline_png, f"{case.name} polyline"),
                    _label(bezier_png, f"{case.name} cubic Bezier"),
                )
            )
        )

        paths = left_paths + right_paths
        sources = line_art.left + line_art.right
        validations = tuple(
            validate_vector_path(path, source) for path, source in zip(paths, sources, strict=True)
        )
        source_points = sum(path.source_point_count for path in paths)
        segment_count = sum(len(path.segments) for path in paths)
        cases.append(
            {
                "sample_id": case.name,
                "vectorize_ms_median": round(statistics.median(timings), 6),
                "source_point_count": source_points,
                "cubic_segment_count": segment_count,
                "segment_to_point_ratio": round(segment_count / source_points, 6),
                "maximum_fit_error": round(
                    max(item.maximum_source_error for item in validations),
                    6,
                ),
                "self_intersections": sum(item.self_intersection_count for item in validations),
                "fallback_path_count": sum(path.fallback_used for path in paths),
                "polyline_quality": analyze_projected_line_art(line_art).to_dict(),
                "bezier_quality": analyze_projected_line_art(flattened).to_dict(),
            }
        )

    montage = np.vstack(montage_rows)
    (output / "polyline-vs-bezier.png").write_bytes(encode_png(montage))
    small_montage = np.vstack(small_rows)
    (output / "polyline-vs-bezier-128.png").write_bytes(encode_png(small_montage))
    report = {
        "schema": "fingerspelling-bezier-contour-comparison/1.0",
        "asset_version": asset.asset_version,
        "pose_pipeline": "constrained-retarget-v1",
        "contour_profile": DEFAULT_CONTOUR_PROFILE.profile_id,
        "max_fit_error": DEFAULT_CONTOUR_PROFILE.max_fit_error,
        "repeats": repeats,
        "cases": cases,
    }
    (output / "phase3-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return report


def _options(
    sample_id: str,
    style_profile: str,
    variant: str,
) -> SvgRenderOptions:
    return SvgRenderOptions(
        asset_id=f"{sample_id.lower().replace('_', '-')}-{variant}",
        title=f"{sample_id} {variant}",
        description="Phase 3 polyline and cubic Bézier comparison.",
        hand="both",
        style_profile=style_profile,
    )


def _label(image: np.ndarray, label: str) -> np.ndarray:
    result = np.asarray(image).copy()
    cv2.rectangle(result, (0, 0), (result.shape[1], 34), (255, 255, 255), -1)
    cv2.putText(
        result,
        label,
        (10, 23),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (0, 0, 0),
        1,
        cv2.LINE_AA,
    )
    return result


def _read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--golden-root", type=Path, default=DEFAULT_GOLDEN)
    parser.add_argument("--asset-root", type=Path, default=DEFAULT_ASSET)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--repeats", type=int, default=5)
    arguments = parser.parse_args()
    report = compare(
        arguments.golden_root,
        arguments.asset_root,
        arguments.output,
        repeats=arguments.repeats,
    )
    for case in report["cases"]:
        print(
            f"{case['sample_id']}: "
            f"segments={case['cubic_segment_count']}/"
            f"{case['source_point_count']} "
            f"error={case['maximum_fit_error']:.6f} "
            f"intersections={case['self_intersections']} "
            f"fallbacks={case['fallback_path_count']} "
            f"time={case['vectorize_ms_median']:.3f} ms"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
