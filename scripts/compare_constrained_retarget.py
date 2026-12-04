"""Compare unconstrained and Phase 2 constrained retargeting on golden poses."""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.illustration_quality import (
    analyze_projected_line_art,
    encode_png,
    rasterize_projected_line_art,
)
from fingerspelling_asset_generator.line_art_renderer import (
    STYLE_PROFILE,
    project_mesh_line_art,
    render_line_art_svg,
)
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.pose_constraints import (
    contact_constraints_from_image_observations,
)
from fingerspelling_asset_generator.pose_retarget import (
    retarget_pose,
    retarget_pose_constrained,
)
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
DEFAULT_OUTPUT = REPOSITORY / "output" / "phase2-constrained-retarget"


def compare(
    golden_root: Path = DEFAULT_GOLDEN,
    asset_root: Path = DEFAULT_ASSET,
    output: Path = DEFAULT_OUTPUT,
    *,
    repeats: int = 5,
) -> dict[str, Any]:
    """Generate deterministic comparison artifacts and a machine-readable report."""
    if repeats <= 0:
        raise ValueError("repeats must be positive")
    output.mkdir(parents=True, exist_ok=True)
    asset = load_rigged_hand_asset(asset_root)
    cases: list[dict[str, Any]] = []
    montage_rows: list[np.ndarray] = []

    for case in sorted(path for path in golden_root.iterdir() if path.is_dir()):
        expected = _read(case / "expected.json")
        body = _read(case / "source" / "body.json")
        camera = CameraSnapshot(**_read(case / "camera.json"))
        skeleton = load_sign_skeleton(case / "source")
        pairs = tuple(
            (int(item["left_landmark"]), int(item["right_landmark"]))
            for item in expected["contact_candidates"]
        )
        observations = body["metadata"]["image_observations"]
        contacts = contact_constraints_from_image_observations(
            skeleton,
            pairs,
            observations,
        )

        unconstrained_times: list[float] = []
        constrained_times: list[float] = []
        for _ in range(repeats):
            started = time.perf_counter()
            unconstrained_pose = retarget_pose(asset, skeleton)
            unconstrained_times.append((time.perf_counter() - started) * 1000.0)
            started = time.perf_counter()
            constrained_pose = retarget_pose_constrained(asset, skeleton, contacts)
            constrained_times.append((time.perf_counter() - started) * 1000.0)

        assert constrained_pose.render_skeleton is not None
        assert constrained_pose.quality_report is not None
        unconstrained_art = _project(
            skeleton,
            camera,
            asset,
            unconstrained_pose.bone_transforms,
        )
        constrained_art = _project(
            constrained_pose.render_skeleton,
            camera,
            asset,
            constrained_pose.bone_transforms,
        )
        unconstrained_png = rasterize_projected_line_art(unconstrained_art)
        constrained_png = rasterize_projected_line_art(constrained_art)
        _write_artifact(
            output,
            case.name,
            "unconstrained",
            unconstrained_art,
            unconstrained_png,
        )
        _write_artifact(
            output,
            case.name,
            "constrained",
            constrained_art,
            constrained_png,
        )
        montage_rows.append(
            np.hstack(
                (
                    _label(unconstrained_png, f"{case.name} unconstrained"),
                    _label(constrained_png, f"{case.name} constrained"),
                )
            )
        )
        cases.append(
            {
                "sample_id": case.name,
                "contact_pairs": [
                    {
                        "left_landmark": item.left_landmark,
                        "right_landmark": item.right_landmark,
                        "source": item.source,
                    }
                    for item in contacts
                ],
                "unconstrained_ms_median": round(statistics.median(unconstrained_times), 6),
                "constrained_ms_median": round(statistics.median(constrained_times), 6),
                "pose_quality": constrained_pose.quality_report.to_dict(),
                "unconstrained_illustration": analyze_projected_line_art(
                    unconstrained_art
                ).to_dict(),
                "constrained_illustration": analyze_projected_line_art(constrained_art).to_dict(),
            }
        )

    montage = np.vstack(montage_rows)
    (output / "unconstrained-vs-constrained.png").write_bytes(encode_png(montage))
    report = {
        "schema": "fingerspelling-constrained-retarget-comparison/1.0",
        "asset_version": asset.asset_version,
        "retargeter": "constrained-retarget-v1",
        "joint_limit_profile": "human-hand-limits-v1",
        "depth_inferred": False,
        "repeats": repeats,
        "cases": cases,
    }
    (output / "phase2-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return report


def _project(skeleton, camera, asset, transforms):
    return project_mesh_line_art(
        skeleton,
        camera,
        linear_blend_skin(asset.left_mesh, transforms),
        linear_blend_skin(asset.right_mesh, transforms),
    )


def _write_artifact(output, sample_id, variant, art, image) -> None:
    stem = f"{sample_id}-{variant}"
    svg = render_line_art_svg(
        art,
        SvgRenderOptions(
            asset_id=stem.lower().replace("_", "-"),
            title=f"{sample_id} {variant}",
            description="Phase 2 constrained-retarget comparison.",
            hand="both",
            style_profile=STYLE_PROFILE,
        ),
    )
    (output / f"{stem}.svg").write_text(svg, encoding="utf-8")
    (output / f"{stem}.png").write_bytes(encode_png(image))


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
        quality = case["pose_quality"]
        print(
            f"{case['sample_id']}: "
            f"tip={quality['max_rig_fingertip_error_ratio']:.6f} "
            f"contact={quality['max_contact_error_ratio']:.6f} "
            f"corrections={len(quality['corrections'])} "
            f"collisions={len(quality['collisions_after'])}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
