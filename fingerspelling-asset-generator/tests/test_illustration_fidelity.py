from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
import pytest
from cv_experiment.pipeline import write_schema3_sample
from cv_experiment.schema3 import documents_from_skeleton, load_sign_skeleton
from PySide6.QtCore import QByteArray
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

from fingerspelling_asset_generator.asset_manifest import (
    AssetExportOptions,
    AssetExportRequest,
    export_svg_asset,
)
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.illustration_fidelity import (
    prepare_fidelity_illustration,
    render_fidelity_svg,
)
from fingerspelling_asset_generator.pose_retarget import _apply
from fingerspelling_asset_generator.surface_structure import depth_buffer
from fingerspelling_asset_generator.svg_asset import (
    CameraSnapshot,
    SvgRenderOptions,
    validate_svg_text,
)

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def e_sample():
    case = ROOT / "fingerspelling-asset-generator/tests/fixtures/illustration_golden/v2/E_05"
    skeleton = load_sign_skeleton(case / "source")
    camera = CameraSnapshot(**json.loads((case / "camera.json").read_text()))
    asset = load_rigged_hand_asset(ROOT / "hand-assets/opengameart-fps-arms-cc0-v2")
    return asset, skeleton, camera, prepare_fidelity_illustration(asset, skeleton, camera)


def test_fidelity_preserves_pose_and_authored_palm_roots(e_sample):
    asset, sk, _, sample = e_sample
    assert sample.pose.render_skeleton is sk
    assert max(sample.pose.max_endpoint_error_m.values()) < 1e-10
    bones = {b.name: (i, b) for i, b in enumerate(asset.rig.bones)}
    for suffix in ("L", "R"):
        h, _ = bones["hand." + suffix]
        f, _ = bones["forearm." + suffix]
        assert np.allclose(sample.pose.bone_transforms[f], sample.pose.bone_transforms[h])
        p, b = bones["palm_index." + suffix]
        actual = _apply(sample.pose.bone_transforms[p], np.asarray(b.rest_head))
        expected = _apply(sample.pose.bone_transforms[h], np.asarray(b.rest_head))
        assert np.allclose(actual, expected, atol=1e-10)
        assert np.linalg.norm(actual - sample.pose.bone_transforms[h, :3, 3]) > 0.01


def test_per_triangle_depth_interpolates_crossing_surfaces():
    xy = np.array([[0.0, 0.0], [10.0, 0.0], [0.0, 10.0]] * 2)
    vertices = np.column_stack([xy, np.array([0.0, 1.0, 0.0, 0.45, 0.45, 0.45])])
    faces = np.array([[0, 1, 2], [3, 4, 5]])
    depth = depth_buffer(
        xy, vertices, faces, np.array([0.0, 0.0, 1.0]), (0, 0, 12, 12), resolution=1
    )
    assert depth[1, 1] == pytest.approx(0.1)
    assert depth[1, 8] == pytest.approx(0.45)
    reversed_depth = depth_buffer(
        xy, vertices, faces[::-1], np.array([0.0, 0.0, 1.0]), (0, 0, 12, 12), resolution=1
    )
    np.testing.assert_array_equal(depth, reversed_depth)


def test_baked_visibility_is_executed_by_qt_not_only_svg_metadata(e_sample):
    _, _, _, sample = e_sample
    box = (((20.0, 20.0), (120.0, 20.0), (120.0, 120.0), (20.0, 120.0), (20.0, 20.0)),)
    art = replace(sample.art, left=box, left_details=())
    mask = np.zeros((1536, 1536), np.uint8)
    mask[:, :210] = 255
    trial = replace(
        sample,
        art=art,
        structures={"left": (), "right": ()},
        cuff_points={"left": np.empty((0, 2)), "right": np.empty((0, 2))},
        visibility_masks={"left": mask, "right": mask},
    )
    svg = render_fidelity_svg(
        trial,
        SvgRenderOptions("visibility", "Visibility", "Visibility regression", "left"),
        textures=False,
    )
    assert "clipPath" not in svg and "clip-path" not in svg
    image = QImage(512, 512, QImage.Format.Format_ARGB32)
    image.fill(0xFFFFFFFF)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    assert image.pixelColor(40, 20).red() < 30
    assert image.pixelColor(100, 20).red() > 240


def test_structure_and_texture_are_separate_svg_layers(e_sample):
    _, _, _, sample = e_sample
    options = SvgRenderOptions("e-sample", "BSL E", "Sample", "both")
    structure = render_fidelity_svg(sample, options, textures=False)
    final = render_fidelity_svg(sample, options)
    validate_svg_text(final)
    assert "currentColor" in final
    assert "occlusion-boundary" in structure
    root = ET.fromstring(structure)
    for group in root.iter():
        if group.get("class") == "anatomical-details":
            assert len(group) == 0
    metadata = next(e for e in ET.fromstring(final) if e.tag.endswith("metadata"))
    assert json.loads(metadata.text)["publication_ready"] is False
    assert json.loads(metadata.text)["illustration"]["hand_landmarks_changed"] is False


def test_transactional_export_records_sample_profile_without_mutating_source(e_sample, tmp_path):
    _, sk, cam, _ = e_sample
    source = tmp_path / "fixture"
    docs = documents_from_skeleton(
        sk, metadata={"review": {"status": "reviewed", "scope": "automated-test-fixture"}}
    )
    write_schema3_sample(docs, source)
    before = {p.name: p.read_bytes() for p in source.glob("*.json")}
    opts = AssetExportOptions(
        "both",
        "sample",
        "NOASSERTION",
        "pending",
        None,
        "sample-v1",
        "golden-v2",
        illustration_profile="structure-first-v1",
        mesh_asset_version="opengameart-fps-arms-cc0-v2",
    )
    result = export_svg_asset(AssetExportRequest(source, sk, cam, opts))
    record = json.loads(result.manifest_path.read_text())["assets"][0]
    assert record["style"]["profile"] == "structure-first-v1"
    assert (
        record["presentation"]["fidelity"]["visibility_serialization"]
        == "baked-vector-fragments-qt-compatible"
    )
    assert record["geometry"]["retargeter"] == "palm-root-axial-retarget-v1"
    assert record["consultant_sign_off"]["status"] == "pending"
    assert record["review"]["scope"] == "automated-test-fixture"
    assert record["publication_ready"] is False
    assert before == {p.name: p.read_bytes() for p in source.glob("*.json")}
