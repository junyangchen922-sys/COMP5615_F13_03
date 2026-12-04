# ruff: noqa: E402
# Local source paths must be installed before importing the uninstalled experiment package.
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from pose_phase0.metrics import intersections, pose_metrics, rotation_diagnostics, surface_metrics


def transform(rotation=None, scale=None, offset=None):
    t = np.eye(4)
    if rotation is not None:
        t[:3, :3] = rotation
    if scale is not None:
        t[:3, :3] = t[:3, :3] @ np.diag(scale)
    if offset is not None:
        t[:3, 3] = offset
    return t


def test_axial_rotation_is_visible_even_when_bone_endpoints_do_not_move():
    a = transform()
    b = transform(Rotation.from_euler("y", 30, degrees=True).as_matrix())
    np.testing.assert_allclose(
        a @ np.array([0.0, 1.0, 0.0, 1.0]), b @ np.array([0.0, 1.0, 0.0, 1.0])
    )
    row = rotation_diagnostics(a, b, np.eye(3))
    assert row["global_rotation_deg"] == pytest.approx(30)
    assert abs(row["axial_twist_signed_deg"]) == pytest.approx(30)


def test_rotation_error_does_not_mistake_anisotropic_scale_for_twist():
    b = transform(scale=[2.0, 3.0, 4.0])
    row = rotation_diagnostics(np.eye(4), b, np.eye(3))
    assert row["global_rotation_deg"] == pytest.approx(0)
    assert row["axial_twist_signed_deg"] == pytest.approx(0)
    assert sorted(row["B_principal_scales"]) == [2.0, 3.0, 4.0]


def test_length_and_parent_attachment_errors_are_separate_from_rotation():
    bones = [
        SimpleNamespace(name="root", parent=None, rest_head=[0, 0, 0], rest_tail=[0, 1, 0]),
        SimpleNamespace(name="child", parent="root", rest_head=[0, 1, 0], rest_tail=[0, 2, 0]),
    ]
    asset = SimpleNamespace(rig=SimpleNamespace(bones=bones))
    a = np.array([np.eye(4), np.eye(4)])
    b = a.copy()
    b[1, 0, 3] = 0.01
    rows = pose_metrics(asset, a, b, {})["bones"]
    assert rows[1]["length_change_percent"] == pytest.approx(0)
    assert rows[1]["B_parent_attachment_gap_mm"] == pytest.approx(10)
    assert rows[1]["global_rotation_deg"] == pytest.approx(0)


def test_surface_translation_reports_metric_units_and_max_location():
    v = np.array([[0.0, 0.0, 0.0], [0.01, 0.0, 0.0], [0.0, 0.01, 0.0]])
    report = surface_metrics(v, v + [0, 0, 0.01], np.array([[0, 1, 2]]))
    assert report["corresponding_vertices_mm"]["rms"] == pytest.approx(10)
    assert report["area_weighted_face_centroid_rms_mm"] == pytest.approx(10)
    assert report["sampled_symmetric_nearest_surface_mm"]["max"] == pytest.approx(10)
    assert report["worst_A_world_m"] == v[report["worst_vertex"]].tolist()


def test_triangle_contact_detects_crossing_but_not_separation():
    a = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    b = np.array([[0.2, 0.2, -1], [0.2, 0.2, 1], [0.5, 0.5, 0]])
    f = np.array([[0, 1, 2]])
    assert intersections(a, f, b, f)["triangle_pairs"] > 0
    assert intersections(a, f, b + [3, 0, 0], f)["triangle_pairs"] == 0


def test_direct_pose_projection_does_not_call_either_retargeter(monkeypatch):
    from fingerspelling_asset_generator import illustration_fidelity as fi
    from fingerspelling_asset_generator import pose_retarget as pr
    from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
    from pose_phase0.projection import project_complete_pose
    from pose_phase0.run import complete_pose, native_case

    # This test uses the explicit local Phase 0 native fixture; no Blender during pytest.
    base = ROOT / "output/pose-phase0"
    if not (base / "native/extraction.json").is_file():
        pytest.skip("Run native Phase 0 extraction first")
    asset = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
    sk, t, _, native, cam, _ = native_case(base, asset, "open")

    def fail(*a, **k):
        raise AssertionError("A must not reconstruct from points")

    monkeypatch.setattr(pr, "_retarget_pose", fail)
    monkeypatch.setattr(fi, "retarget_fidelity", fail)
    illustration = project_complete_pose(asset, sk, cam, complete_pose(t, sk))
    for side, m in zip(("left", "right"), illustration.meshes, strict=True):
        np.testing.assert_allclose(m.vertices, native[side], atol=2e-6, rtol=0)
