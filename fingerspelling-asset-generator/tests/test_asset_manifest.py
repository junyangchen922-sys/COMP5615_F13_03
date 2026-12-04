from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from cv_experiment.pipeline import write_schema3_sample
from cv_experiment.schema3 import default_sign_skeleton, documents_from_skeleton

from fingerspelling_asset_generator import asset_manifest
from fingerspelling_asset_generator.asset_manifest import (
    AssetExportOptions,
    AssetExportRequest,
    export_svg_asset,
)
from fingerspelling_asset_generator.svg_asset import CameraSnapshot


def camera() -> CameraSnapshot:
    return CameraSnapshot(
        position=(0.0, 0.0, -3.0),
        focal_point=(0.0, 0.0, 0.0),
        view_up=(0.0, 1.0, 0.0),
        direction=(0.0, 0.0, 1.0),
    )


def reviewed_sample(root: Path, language: str = "BSL", symbol: str = "B"):
    skeleton = default_sign_skeleton(language, symbol)
    documents = documents_from_skeleton(
        skeleton,
        metadata={
            "review": {
                "status": "reviewed",
                "reviewed_at": "2026-09-06T10:00:00+10:00",
                "edit_count": 0,
            }
        },
    )
    output = root / f"{language}_{symbol}_reviewed_20260906_100000"
    write_schema3_sample(documents, output)
    return output, skeleton


def options(**changes: object) -> AssetExportOptions:
    values = {
        "hand": "both",
        "variant": None,
        "licence": "CC-BY-4.0",
        "consultant_status": "pending",
        "consultant_id": None,
        "pipeline_version": "0.1.0",
        "pose_dataset_version": "bsl-test-v1",
    }
    values.update(changes)
    return AssetExportOptions(**values)


def test_export_creates_svg_and_auditable_manifest_without_mutating_sources(tmp_path) -> None:
    source, skeleton = reviewed_sample(tmp_path)
    before = {
        name: (source / name).read_bytes()
        for name in ("body.json", "left_hand.json", "right_hand.json")
    }

    result = export_svg_asset(AssetExportRequest(source, skeleton, camera(), options()))

    assert result.svg_path == source / "assets" / "bsl-b-static-both.svg"
    assert result.manifest_path == source / "assets" / "manifest.json"
    assert result.svg_path.is_file() and result.manifest_path.is_file()
    assert "currentColor" in result.svg_path.read_text(encoding="utf-8")
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert manifest["schema"] == "fingerspelling-asset-manifest/1.0"
    record = manifest["assets"][0]
    assert record["asset_id"] == "bsl-b-static-both"
    assert record["file"] == result.svg_path.name
    assert record["source"]["body"]["sha256"]
    assert record["camera"]["direction"] == [0.0, 0.0, 1.0]
    assert record["style"]["color"] == "currentColor"
    assert record["style"]["detail_profile"] == "surface-hand-details-v2"
    assert record["style"]["profile"] == "rigged-hand-illustration-v1"
    assert record["publication_ready"] is False
    assert record["rendering_stage"] == "rigged-mesh-illustration"
    assert record["presentation"]["order"] == "local-depth-v1"
    assert record["presentation"]["depth_inferred"] is True
    assert record["presentation"]["occlusion"]["method"] == "local-depth-v1"
    assert set(record["presentation"]["fallback_used"]) == {"left", "right"}
    assert record["geometry"]["mesh_asset"] == "opengameart-fps-arms-cc0-v1"
    assert record["geometry"]["deformer"] == "lbs-v1"
    assert record["style"]["includes_motion_arrow"] is False
    assert record["style"]["includes_ghost_frames"] is False
    assert record["review"] == {
        "status": "reviewed",
        "reviewed_at": "2026-09-06T10:00:00+10:00",
    }
    assert record["consultant_sign_off"]["status"] == "pending"
    assert {name: (source / name).read_bytes() for name in before} == before


def test_export_preserves_multiple_variants_and_replaces_same_asset_id(tmp_path) -> None:
    source, skeleton = reviewed_sample(tmp_path)
    first = export_svg_asset(
        AssetExportRequest(source, skeleton, camera(), options(variant="view-001"))
    )
    second = export_svg_asset(
        AssetExportRequest(source, skeleton, camera(), options(variant="view-002"))
    )
    export_svg_asset(AssetExportRequest(source, skeleton, camera(), options(variant="view-001")))

    manifest = json.loads(second.manifest_path.read_text(encoding="utf-8"))
    assert [record["asset_id"] for record in manifest["assets"]] == [
        "bsl-b-static-both-view-001",
        "bsl-b-static-both-view-002",
    ]
    assert first.svg_path.is_file() and second.svg_path.is_file()


def test_export_rejects_unreviewed_source(tmp_path) -> None:
    skeleton = default_sign_skeleton("BSL", "B")
    source = tmp_path / "unreviewed"
    write_schema3_sample(documents_from_skeleton(skeleton), source)

    with pytest.raises(ValueError, match="reviewed"):
        export_svg_asset(AssetExportRequest(source, skeleton, camera(), options()))


def test_manifest_commit_failure_removes_new_svg_and_temporary_files(tmp_path, monkeypatch) -> None:
    source, skeleton = reviewed_sample(tmp_path)
    real_replace = asset_manifest.os.replace

    def fail_manifest_replace(source_path, destination_path):
        if Path(destination_path).name == "manifest.json":
            raise OSError("manifest locked")
        return real_replace(source_path, destination_path)

    monkeypatch.setattr(asset_manifest.os, "replace", fail_manifest_replace)

    with pytest.raises(OSError, match="manifest locked"):
        export_svg_asset(AssetExportRequest(source, skeleton, camera(), options()))

    assets = source / "assets"
    assert not (assets / "bsl-b-static-both.svg").exists()
    assert not (assets / "manifest.json").exists()
    assert not list(assets.glob(".*.tmp"))


def test_export_rejects_clipped_projection_without_partial_files(tmp_path) -> None:
    source, skeleton = reviewed_sample(tmp_path)
    body = replace(
        skeleton.body,
        left_wrist=replace(
            skeleton.body.left_wrist,
            x=skeleton.body.left_wrist.x + 1.0,
        ),
    )
    shifted = tuple(
        type(point)(point.x + 1.0, point.y, point.z) for point in skeleton.left_hand.landmarks
    )
    skeleton = type(skeleton)(
        skeleton.schema_version,
        skeleton.sign_language,
        skeleton.symbol,
        skeleton.coordinate_system,
        body,
        type(skeleton.left_hand)(
            skeleton.left_hand.handedness, skeleton.left_hand.data_status, shifted
        ),
        skeleton.right_hand,
    )
    write_schema3_sample(
        documents_from_skeleton(
            skeleton,
            metadata={"review": {"status": "reviewed", "edit_count": 1}},
        ),
        source,
    )

    with pytest.raises(ValueError, match="safe area"):
        export_svg_asset(AssetExportRequest(source, skeleton, camera(), options()))

    assert not (source / "assets").exists()


@pytest.mark.parametrize("variant", ["../escape", "space here", "中文", "A/B"])
def test_export_rejects_unsafe_variant(tmp_path, variant) -> None:
    source, skeleton = reviewed_sample(tmp_path)

    with pytest.raises(ValueError, match="variant"):
        export_svg_asset(AssetExportRequest(source, skeleton, camera(), options(variant=variant)))
