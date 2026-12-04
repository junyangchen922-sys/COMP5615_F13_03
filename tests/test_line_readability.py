"""Focused geometric regressions; no test asserts visual acceptance."""

import json
import sys
from pathlib import Path
from xml.etree import ElementTree as ET
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts/line_readability"), str(ROOT / "scripts")]
from ownership import trace, base_svg
from line_readability.render import topology_graph, nearby_surface, structure_lines
from freeze import sha, load_rigged_hand_asset, linear_blend_skin, SIDES

P = ROOT / "output/line-readability"


def edge(a, b):
    return {"a": a, "b": b}


def test_chain_starts_at_true_endpoint_even_if_first_edge_is_internal():
    chains = trace([edge([1, 0], [2, 0]), edge([0, 0], [1, 0]), edge([2, 0], [3, 0])])
    assert len(chains) == 1
    assert set(map(tuple, chains[0])) == {(0, 0), (1, 0), (2, 0), (3, 0)}
    assert set(map(tuple, chains[0][[0, -1]])) == {(0, 0), (3, 0)}


def test_no_bridge_over_occlusion_gap_or_across_junction():
    chains = trace(
        [edge([0, 0], [1, 0]), edge([2, 0], [3, 0]), edge([1, 0], [1, 1]), edge([1, 0], [1, -1])]
    )
    assert len(chains) == 4
    assert sum(len(p) - 1 for p in chains) == 4


def test_closed_chain_and_open_chain_preserve_each_edge_once():
    edges = [edge([0, 0], [1, 0]), edge([1, 0], [1, 1]), edge([1, 1], [0, 0]), edge([5, 5], [5, 6])]
    paths = trace(edges)
    assert len(paths) == 2 and sum(len(p) - 1 for p in paths) == 4
    assert any(np.array_equal(p[0], p[-1]) for p in paths)


def test_nearby_disconnected_sheets_are_not_a_continuous_skin_region():
    v = np.array(
        [
            [0, 0, 0],
            [0.001, 0, 0],
            [0, 0.001, 0],
            [0.001, 0.001, 0],
            [0, 0, 0.0001],
            [0.001, 0, 0.0001],
            [0, 0.001, 0.0001],
        ]
    )
    f = np.array([[0, 1, 2], [1, 3, 2], [4, 5, 6]])
    graph, c = topology_graph({"faces": f, "rest": v})
    assert nearby_surface(0, 1, graph, c)
    assert not nearby_surface(0, 2, graph, c)


def test_known_intersection_does_not_become_correct_contact_line():
    edges = [dict(edge([0, 0], [8, 0]), pair=["a", "b"], kind="known-intersection-no-contact-line")]
    assert structure_lines(edges)[0] == []


@pytest.fixture(scope="module")
def asset():
    return load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")


@pytest.mark.parametrize("side", SIDES)
def test_resource_anchors_stay_on_their_own_anatomical_surface(asset, side):
    mesh = getattr(asset, side + "_mesh")
    resource = json.loads((P / "standard-curves-v2.json").read_text())
    for curve in resource["hands"][side]:
        for pt in curve["anchors"]:
            assert mesh.face_regions[pt["triangle"]] == curve["region"]
            b = np.array(pt["barycentric"])
            assert min(b) >= -1e-10 and abs(b.sum() - 1) < 1e-10
        assert curve["max_bind_step_m"] <= 0.009


@pytest.mark.parametrize("side", SIDES)
def test_frozen_e_mesh_is_exact_existing_pose_skinning(asset, side):
    d = np.load(P / "input.npz")
    old = np.load(ROOT / "output/pose-depth-illustration/real/E_05/render-only/pose.npz")
    assert np.array_equal(d["matrices"], old["matrices"])
    mesh = linear_blend_skin(getattr(asset, side + "_mesh"), d["matrices"])
    assert np.array_equal(mesh.vertices, d[side + "_vertices"])
    assert np.array_equal(mesh.faces, d[side + "_faces"])


def test_original_outer_path_commands_are_unchanged_and_no_clip_path():
    old = base_svg(ROOT / "output/pose-depth-illustration/real/E_05/render-only/structure.svg")
    new = ET.parse(P / "outline.svg").getroot()
    paths = lambda r: [e.attrib for e in r.iter() if e.tag.endswith("path")]
    assert paths(old) == paths(new)
    for name in ["outline", "structure", "final"]:
        svg = (P / (name + ".svg")).read_text()
        assert "currentColor" in svg and "clipPath" not in svg
        root = ET.fromstring(svg)
        meta = json.loads(next(e for e in root.iter() if e.tag.endswith("metadata")).text)
        assert meta["publication_ready"] is False and meta["default_changed"] is False
        assert meta["input_sha256"] == sha(P / "input.npz")


def test_frozen_history_hashes_are_unchanged():
    lock = json.loads((P / "input-lock.json").read_text())
    for name, expected in lock["sha256"].items():
        assert sha(ROOT / name) == expected, name
    assert sha(P / "input.npz") == lock["arrays_sha256"]


def test_visible_sharp_defect_is_flagged_and_not_called_validated_contact():
    e = dict(
        edge([0, 0], [8, 0]),
        pair=["a", "b"],
        kind="known-intersection-no-contact-line",
        normal_discontinuity_deg=80,
    )
    lines, _ = structure_lines([e], include_defect_junctions=True)
    assert len(lines) == 1 and lines[0]["contains_known_3d_intersection"]
    assert lines[0]["is_validated_contact"] is False
    e["normal_discontinuity_deg"] = 5
    assert structure_lines([e], include_defect_junctions=True)[0] == []


def test_cross_view_does_not_reintroduce_artificial_forearm_cut_lines():
    for view in ["palm", "back", "oblique"]:
        lines = json.loads((P / "checks" / view / "structure-lines.json").read_text())
        assert not any(region.endswith(":wrist") for line in lines for region in line["pair"])
