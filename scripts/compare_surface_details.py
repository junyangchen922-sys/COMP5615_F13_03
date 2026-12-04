"""Compare procedural details with semantic surface-anchored hand details."""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import replace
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
    DETAIL_PROFILE,
    project_mesh_line_art,
)
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.pose_constraints import (
    contact_constraints_from_image_observations,
)
from fingerspelling_asset_generator.pose_retarget import retarget_pose_constrained
from fingerspelling_asset_generator.surface_details import SURFACE_DETAIL_PROFILE
from fingerspelling_asset_generator.svg_asset import CameraSnapshot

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
DEFAULT_OUTPUT = REPOSITORY / "output" / "phase4-surface-details"


def compare(
    golden_root: Path = DEFAULT_GOLDEN,
    asset_root: Path = DEFAULT_ASSET,
    output: Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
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
        contacts = contact_constraints_from_image_observations(
            skeleton, pairs, body["metadata"]["image_observations"]
        )
        pose = retarget_pose_constrained(asset, skeleton, contacts)
        assert pose.render_skeleton is not None
        left_mesh = linear_blend_skin(asset.left_mesh, pose.bone_transforms)
        right_mesh = linear_blend_skin(asset.right_mesh, pose.bone_transforms)

        direction = np.asarray(camera.direction, dtype=np.float64)
        direction /= np.linalg.norm(direction)
        oblique_direction = direction + np.asarray([0.5, 0.15, 0.0])
        oblique_direction /= np.linalg.norm(oblique_direction)
        dorsal_direction = -direction
        variants = (
            ("procedural-front", camera, DETAIL_PROFILE),
            ("surface-front", camera, SURFACE_DETAIL_PROFILE),
            (
                "surface-oblique",
                replace(camera, direction=tuple(float(x) for x in oblique_direction)),
                SURFACE_DETAIL_PROFILE,
            ),
            (
                "surface-dorsal",
                replace(camera, direction=tuple(float(x) for x in dorsal_direction)),
                SURFACE_DETAIL_PROFILE,
            ),
        )

        images: list[np.ndarray] = []
        variant_reports: list[dict[str, Any]] = []
        for variant, variant_camera, detail_profile in variants:
            started = time.perf_counter()
            line_art = project_mesh_line_art(
                pose.render_skeleton,
                variant_camera,
                left_mesh,
                right_mesh,
                detail_profile=detail_profile,
            )
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            quality = analyze_projected_line_art(line_art).to_dict()
            kinds: dict[str, int] = {}
            for detail in line_art.left_details + line_art.right_details:
                kinds[detail.kind] = kinds.get(detail.kind, 0) + 1
            image = rasterize_projected_line_art(line_art)
            (output / f"{case.name}-{variant}.png").write_bytes(encode_png(image))
            images.append(_label(image, f"{case.name} {variant}"))
            variant_reports.append(
                {
                    "variant": variant,
                    "detail_profile": detail_profile,
                    "detail_count": len(line_art.left_details) + len(line_art.right_details),
                    "detail_kinds": kinds,
                    "detail_outside_mask_samples": quality["total_detail_outside_mask_samples"],
                    "render_ms": round(elapsed_ms, 3),
                }
            )
        montage_rows.append(np.hstack(images))
        cases.append({"sample_id": case.name, "variants": variant_reports})

    montage = np.vstack(montage_rows)
    (output / "procedural-vs-surface-free-camera.png").write_bytes(encode_png(montage))
    report = {
        "schema": "fingerspelling-surface-details-comparison/1.0",
        "asset_version": asset.asset_version,
        "surface_detail_profile": SURFACE_DETAIL_PROFILE,
        "cases": cases,
    }
    (output / "phase4-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return report


def _label(image: np.ndarray, label: str) -> np.ndarray:
    result = np.asarray(image).copy()
    cv2.rectangle(result, (0, 0), (result.shape[1], 34), (255, 255, 255), -1)
    cv2.putText(
        result,
        label,
        (8, 23),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.48,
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
    arguments = parser.parse_args()
    report = compare(arguments.golden_root, arguments.asset_root, arguments.output)
    for case in report["cases"]:
        summary = ", ".join(
            f"{item['variant']}={item['detail_count']} details/"
            f"{item['detail_outside_mask_samples']} outside/"
            f"{item['render_ms']:.1f} ms"
            for item in case["variants"]
        )
        print(f"{case['sample_id']}: {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
