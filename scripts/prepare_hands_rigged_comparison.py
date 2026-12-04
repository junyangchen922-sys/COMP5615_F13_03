"""Freeze the repaired FPS baseline and export explicit candidate versions fairly.

This does not convert unknown rigs, change the active asset, or solve contacts again.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "output/hands-rigged-comparison"
SNAPSHOT = EXPERIMENT / "frozen-baseline"
BASELINE = ROOT / "output/e05-visual-sample"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze():
    if SNAPSHOT.exists():
        return verify()
    SNAPSHOT.mkdir(parents=True)
    sources = [
        BASELINE,
        ROOT / "docs/demo/E05_STRUCTURE_FIRST_VISUAL_SAMPLE_2026-09-08.md",
        ROOT / "fingerspelling-asset-generator/src/fingerspelling_asset_generator",
        ROOT / "src/cv_experiment",
        ROOT / "hand-assets/opengameart-fps-arms-cc0-v2",
        ROOT / "hand-assets/active_asset.json",
        ROOT / "scripts/diagnose_e05_visual_sample.py",
        ROOT / "scripts/build_e05_visual_sample.py",
    ]
    hashes = {}
    for source in sources:
        paths = sorted(source.rglob("*")) if source.is_dir() else [source]
        for path in paths:
            if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            relative = path.relative_to(ROOT)
            target = SNAPSHOT / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            hashes[relative.as_posix()] = sha(path)
    protected = {}
    golden = ROOT / "fingerspelling-asset-generator/tests/fixtures/illustration_golden/v2"
    for path in sorted(golden.rglob("*")):
        if path.is_file():
            protected[path.relative_to(ROOT).as_posix()] = sha(path)
    manifest = {
        "schema": "hand-model-comparison-freeze/1.0",
        "baseline": "latest E_05 structure-first-v1, NOT Phase 4.5 old geometry",
        "files": hashes,
        "protected_golden_files": protected,
        "pose_policy": "read already constrained source JSON; never re-solve per asset",
        "publication_ready": False,
        "candidate_status": "awaiting-source-file",
        "active_asset_unchanged": True,
    }
    (SNAPSHOT / "snapshot.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    return verify()


def verify():
    manifest = json.loads((SNAPSHOT / "snapshot.json").read_text(encoding="utf8"))
    for relative, expected in manifest["files"].items():
        if sha(SNAPSHOT / relative) != expected:
            raise RuntimeError("Frozen baseline changed: " + relative)
        if sha(ROOT / relative) != expected:
            raise RuntimeError(
                "Shared pipeline/baseline changed; re-baseline explicitly: " + relative
            )
    for relative, expected in manifest["protected_golden_files"].items():
        if sha(ROOT / relative) != expected:
            raise RuntimeError("Protected V2 golden changed: " + relative)
    print(
        "Verified",
        len(manifest["files"]),
        "snapshot files and",
        len(manifest["protected_golden_files"]),
        "protected golden files",
        flush=True,
    )


def export(version, output):
    # Imports are deferred so freezing does not load a model or write diagnostic outputs.
    import diagnose_e05_visual_sample as diag
    from fingerspelling_asset_generator.asset_manifest import (
        AssetExportOptions,
        AssetExportRequest,
        export_svg_asset,
    )
    from fingerspelling_asset_generator.hand_asset import discover_rigged_hand_asset
    from fingerspelling_asset_generator.illustration_fidelity import prepare_fidelity_illustration
    from fingerspelling_asset_generator.svg_asset import CameraSnapshot

    from cv_experiment.schema3 import load_sign_skeleton

    verify()
    output = output.resolve()
    if output.exists():
        raise RuntimeError("Refusing to overwrite an existing run: " + str(output))
    asset = discover_rigged_hand_asset(version)
    output.mkdir(parents=True)
    diag.OUT = output
    baseline = SNAPSHOT / BASELINE.relative_to(ROOT)
    records = json.loads((baseline / "sample-report.json").read_text(encoding="utf8"))["cases"]
    results = []
    for record in records:
        key = record["sample"] + "-" + record["view"]
        source = output / key / "source"
        source.mkdir(parents=True)
        for filename in ("body.json", "left_hand.json", "right_hand.json"):
            shutil.copy2(baseline / key / "source" / filename, source / filename)
        skeleton = load_sign_skeleton(source)
        camera = CameraSnapshot(**record["camera"])
        options = AssetExportOptions(
            hand="both",
            variant=record["view"],
            licence="NOASSERTION",
            consultant_status="pending",
            consultant_id=None,
            pipeline_version="structure-first-v1",
            pose_dataset_version="illustration-golden-v2",
            illustration_profile="structure-first-v1",
            mesh_asset_version=version,
        )
        start = time.perf_counter()
        result = export_svg_asset(AssetExportRequest(source, skeleton, camera, options))
        export_ms = (time.perf_counter() - start) * 1000
        start = time.perf_counter()
        illustration = prepare_fidelity_illustration(asset, skeleton, camera)
        prepare_ms = (time.perf_counter() - start) * 1000
        if illustration.pose.render_skeleton != skeleton:
            raise RuntimeError("Candidate changed the frozen input pose")
        if abs(illustration.art.scale - record["scale_after"]) > 1e-9:
            raise RuntimeError("Candidate changed projection scale")
        diag.diagnostics(skeleton, illustration.meshes, camera, key, illustration)
        svg = result.svg_path.read_text(encoding="utf8")
        if "clipPath" in svg or "currentColor" not in svg:
            raise RuntimeError("Unexpected preview clipping or fixed color")
        diag.raster(svg, output / (key + "-actual-qt.png"))
        results.append(
            {
                "sample": key,
                "camera": record["camera"],
                "scale": illustration.art.scale,
                "asset_version": version,
                "source_sha256": {p.name: sha(p) for p in source.glob("*.json")},
                "svg": str(result.svg_path.relative_to(output)),
                "svg_sha256": result.svg_sha256,
                "manifest": str(result.manifest_path.relative_to(output)),
                "single_run_export_ms": round(export_ms, 2),
                "single_run_prepare_ms": round(prepare_ms, 2),
                "same_baseline_svg_bytes": sha(
                    baseline / key / "source/assets" / result.svg_path.name
                )
                == result.svg_sha256,
                "details": illustration.art.diagnostics,
            }
        )
        print(key, "exported", round(export_ms), "ms", flush=True)
    (output / "run.json").write_text(
        json.dumps(
            {
                "asset": version,
                "profile": "structure-first-v1",
                "publication_ready": False,
                "human_visual_acceptance": "pending",
                "cases": results,
                "native_model_inspection": "not covered by this runtime export",
                "note": "Model SVGs may differ; source hashes, camera and scale must agree.",
            },
            indent=2,
        ),
        encoding="utf8",
    )
    verify()


def main():
    global SNAPSHOT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--asset-version", help="Explicit installed candidate version; never default"
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--snapshot-name", default="frozen-baseline")
    args = parser.parse_args()
    if Path(args.snapshot_name).name != args.snapshot_name:
        parser.error("snapshot-name must be a directory name")
    SNAPSHOT = EXPERIMENT / args.snapshot_name
    freeze()
    if args.asset_version:
        if args.output is None:
            parser.error("--asset-version requires a new --output directory")
        export(args.asset_version, args.output)


if __name__ == "__main__":
    main()
