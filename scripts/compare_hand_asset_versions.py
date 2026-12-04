"""Compare V1 and V2 hand assets on tracked illustration golden cases."""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path
from typing import Any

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
from fingerspelling_asset_generator.pose_retarget import retarget_pose
from fingerspelling_asset_generator.svg_asset import CameraSnapshot, SvgRenderOptions

from cv_experiment.schema3 import load_sign_skeleton

VERSIONS = (
    "opengameart-fps-arms-cc0-v1",
    "opengameart-fps-arms-cc0-v2",
)


def _read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def _camera(path: Path) -> CameraSnapshot:
    value = _read(path)
    return CameraSnapshot(
        position=tuple(value["position"]),
        focal_point=tuple(value["focal_point"]),
        view_up=tuple(value["view_up"]),
        direction=tuple(value["direction"]),
        projection=value["projection"],
    )


def _project(asset, skeleton, camera):
    pose = retarget_pose(asset, skeleton)
    return project_mesh_line_art(
        skeleton,
        camera,
        linear_blend_skin(asset.left_mesh, pose.bone_transforms),
        linear_blend_skin(asset.right_mesh, pose.bone_transforms),
    )


def compare(repository: Path, output: Path, repeats: int) -> dict[str, Any]:
    fixture_root = (
        repository
        / "fingerspelling-asset-generator"
        / "tests"
        / "fixtures"
        / "illustration_golden"
        / "v2"
    )
    assets = {
        version: load_rigged_hand_asset(repository / "hand-assets" / version)
        for version in VERSIONS
    }
    output.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {
        "schema": "fingerspelling-hand-asset-comparison/1.0",
        "repeats": repeats,
        "versions": {},
    }
    for version, asset in assets.items():
        version_output = output / version
        version_output.mkdir(exist_ok=True)
        cases: dict[str, Any] = {}
        for case in sorted(path for path in fixture_root.iterdir() if path.is_dir()):
            skeleton = load_sign_skeleton(case / "source")
            camera = _camera(case / "camera.json")
            timings = []
            projected = None
            for _ in range(repeats):
                started = time.perf_counter()
                projected = _project(asset, skeleton, camera)
                timings.append((time.perf_counter() - started) * 1000.0)
            assert projected is not None
            quality = analyze_projected_line_art(projected)
            svg = render_line_art_svg(
                projected,
                SvgRenderOptions(
                    asset_id=f"comparison-{version}-{case.name.lower()}",
                    title=f"{version} {case.name}",
                    description="Hand asset geometry comparison output.",
                    hand="both",
                    style_profile=STYLE_PROFILE,
                ),
            )
            (version_output / f"{case.name}.svg").write_text(svg, encoding="utf-8")
            (version_output / f"{case.name}.png").write_bytes(
                encode_png(rasterize_projected_line_art(projected))
            )
            cases[case.name] = {
                "median_projection_ms": round(statistics.median(timings), 3),
                "quality": quality.to_dict(),
            }
        result["versions"][version] = {
            "vertices_per_hand": len(asset.left_mesh.vertices),
            "triangles_per_hand": len(asset.left_mesh.faces),
            "cases": cases,
        }
    report_path = output / "comparison.json"
    report_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    repository = Path(__file__).resolve().parents[1]
    parser.add_argument("--output", type=Path, default=repository / "output" / "hand-asset-v2")
    parser.add_argument("--repeats", type=int, default=3)
    arguments = parser.parse_args()
    if arguments.repeats < 1:
        parser.error("--repeats must be positive")
    result = compare(repository, arguments.output, arguments.repeats)
    for version in VERSIONS:
        values = result["versions"][version]
        timings = [
            case["median_projection_ms"] for case in values["cases"].values()
        ]
        print(
            f"{version}: vertices={values['vertices_per_hand']} "
            f"triangles={values['triangles_per_hand']} "
            f"median_case_ms={statistics.median(timings):.3f}"
        )
    print(f"REPORT={arguments.output / 'comparison.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
