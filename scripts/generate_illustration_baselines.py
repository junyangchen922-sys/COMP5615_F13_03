"""Regenerate deterministic V2 SVG quality baselines from tracked fixtures."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fingerspelling_asset_generator.hand_asset import discover_rigged_hand_asset
from fingerspelling_asset_generator.illustration_quality import (
    analyze_projected_line_art,
    encode_png,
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

from cv_experiment.schema3 import load_sign_skeleton

BASELINE_SCHEMA = "fingerspelling-illustration-baseline/1.0"
DEFAULT_FIXTURE_ROOT = (
    Path(__file__).resolve().parents[1]
    / "fingerspelling-asset-generator"
    / "tests"
    / "fixtures"
    / "illustration_golden"
    / "v2"
)


def generate_baseline(case_directory: Path) -> dict[str, Any]:
    """Generate one SVG, headless preview and quality record in a fixture case."""
    case = Path(case_directory)
    source = case / "source"
    expected_path = case / "expected.json"
    camera_path = case / "camera.json"
    if not source.is_dir() or not expected_path.is_file() or not camera_path.is_file():
        raise ValueError(f"incomplete golden fixture: {case}")
    expected = _read_object(expected_path)
    camera_data = _read_object(camera_path)
    camera = CameraSnapshot(**camera_data)
    skeleton = load_sign_skeleton(source)
    if expected.get("language") != skeleton.sign_language:
        raise ValueError(f"golden language does not match source: {case.name}")
    if expected.get("symbol") != skeleton.symbol:
        raise ValueError(f"golden symbol does not match source: {case.name}")

    hand_asset = discover_rigged_hand_asset()
    pose = retarget_pose(hand_asset, skeleton)
    projected = project_mesh_line_art(
        skeleton,
        camera,
        linear_blend_skin(hand_asset.left_mesh, pose.bone_transforms),
        linear_blend_skin(hand_asset.right_mesh, pose.bone_transforms),
        detail_profile=DETAIL_PROFILE,
    )
    sample_id = str(expected["sample_id"])
    svg_text = render_line_art_svg(
        projected,
        SvgRenderOptions(
            asset_id=f"golden-{sample_id.lower().replace('_', '-')}",
            title=f"Golden baseline {sample_id}",
            description="Deterministic V2 rigged-hand illustration baseline.",
            hand="both",
            style_profile=STYLE_PROFILE,
        ),
    )
    svg_bytes = svg_text.encode("utf-8")
    preview_bytes = encode_png(rasterize_projected_line_art(projected))
    source_hashes = {
        name: _sha256(source / name) for name in ("body.json", "left_hand.json", "right_hand.json")
    }
    baseline = {
        "schema": BASELINE_SCHEMA,
        "sample_id": sample_id,
        "source_sha256": source_hashes,
        "camera": asdict(camera),
        "renderer": {
            "style_profile": STYLE_PROFILE,
            "detail_profile": DETAIL_PROFILE,
            "mesh_asset": hand_asset.asset_version,
            "deformer": "lbs-v1",
        },
        "svg_sha256": hashlib.sha256(svg_bytes).hexdigest(),
        "preview_sha256": hashlib.sha256(preview_bytes).hexdigest(),
        "quality": analyze_projected_line_art(projected).to_dict(),
    }
    (case / "baseline.svg").write_bytes(svg_bytes)
    (case / "baseline-preview.png").write_bytes(preview_bytes)
    (case / "baseline-quality.json").write_text(
        json.dumps(baseline, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return baseline


def generate_all(root: Path = DEFAULT_FIXTURE_ROOT) -> list[dict[str, Any]]:
    """Generate every immediate golden case in stable name order."""
    fixture_root = Path(root)
    cases = sorted(path for path in fixture_root.iterdir() if path.is_dir())
    if not cases:
        raise ValueError(f"no golden fixtures found under {fixture_root}")
    return [generate_baseline(case) for case in cases]


def _read_object(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fixture-root",
        type=Path,
        default=DEFAULT_FIXTURE_ROOT,
        help="Directory containing golden case folders",
    )
    arguments = parser.parse_args()
    baselines = generate_all(arguments.fixture_root)
    for baseline in baselines:
        quality = baseline["quality"]
        print(
            f"{baseline['sample_id']}: "
            f"svg={baseline['svg_sha256'][:12]} "
            f"intersections={quality['total_self_intersections']} "
            f"detail_outside={quality['total_detail_outside_mask_samples']} "
            f"clipped={quality['clipped']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
