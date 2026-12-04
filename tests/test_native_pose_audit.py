# ruff: noqa: E402
# Standalone audit imports its frozen experiment dependencies from source.
"""Audit regressions backed by actual native Blender evaluations."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from native_pose_audit.compare import ORIGINAL_SPEC, corrected_specs
from pose_phase1.rig import CanonicalRig
from pose_phase1.suite import verify_lock

P = ROOT / "output/native-pose-audit"


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


@pytest.mark.parametrize("side,sign", [("left", -1), ("right", 1)])
def test_native_flex_direction_is_palmar_for_negative_local_x(side, sign):
    spec = read(ROOT / "output/pose-phase0/native/extraction.json")[side]["bones"]
    idx = next(i for i, b in enumerate(spec) if b["source"] == "Bone.002")
    tail = np.r_[spec[idx]["rest_tail"], 1]

    def tip(folder):
        t = np.load(folder / (side + ".npz"))["transforms"]
        return (np.linalg.inv(t[1]) @ t[idx] @ tail)[:3]

    base = tip(P / "corrected/open")
    assert sign * (tip(P / "corrected/index-palmar-15") - base)[2] > 0.005
    assert sign * (tip(P / "sweeps/index-15") - base)[2] < -0.005


@pytest.mark.parametrize("side", ["left", "right"])
def test_sign_probe_changes_only_finger_x_bounds(side):
    rig = CanonicalRig.from_dict(read(ROOT / f"output/pose-phase1/suite/rig-{side}.json"))
    for a, b in zip(ORIGINAL_SPEC(rig), corrected_specs(rig), strict=True):
        i, bounds, prior = a
        assert i == b[0]
        np.testing.assert_array_equal(prior, b[2])
        np.testing.assert_array_equal(bounds[1:], b[1][1:])
        expected = -bounds[0, ::-1] if rig.names[i].startswith("f_") else bounds[0]
        np.testing.assert_array_equal(expected, b[1][0])
    verify_lock()


def test_saved_native_blender_actions_replay_without_21_point_compression():
    results = read(P / "corrected/blender-replay-verification.json")
    assert len(results) == 10
    assert max(v["max_mm"] for r in results.values() for v in r.values()) < 0.001
    pose = read(P / "corrected/fist-palmar-100/full-pose.json")
    for side in ("left", "right"):
        assert len(pose[side]["skinning_matrices"]) == 22
        assert "index control" in pose[side]["all_bone_basis"]
        assert "Bone.021" in pose[side]["all_evaluated_pose_matrices"]


def test_source_replay_and_native_extraction_are_equivalent():
    m = read(P / "stage-evidence.json")
    assert max(v["max"] for v in m["native_legacy_replay_mm"].values()) < 0.001
    s = read(P / "comparison-v2/summary.json")
    assert max(v["max"] for c in s.values() for v in c["native_equivalence_mm"].values()) < 0.001


def test_author_scale_not_silently_discarded():
    m = read(P / "stage-evidence.json")
    assert all(
        1.09 < value < 1.10
        for values in m["thumb_authored_local_scale"].values()
        for value in values
    )
    s = read(P / "comparison-v2/summary.json")
    assert all(
        v["status"] == "rejected-native-authored-scale"
        for c in s.values()
        for v in c["full_pose_replay"].values()
    )
    r = read(P / "rigid-comparison/summary.json")
    assert all(
        not v["observations_used"] for c in r.values() for v in c["full_pose_replay"].values()
    )


def test_old_c_failure_and_probe_open_regression_remain_visible():
    s = read(P / "rigid-comparison/summary.json")
    fist = s["fist-palmar-100"]["routes"]
    op = s["open"]["routes"]
    assert fist["C_locked"]["points_against_native_mm"]["right"]["rms"] > 20
    assert fist["C_axis_sign_probe"]["points_against_native_mm"]["right"]["rms"] < 0.2
    assert (
        op["C_axis_sign_probe"]["surface_against_native_mm"]["right"]["rms"]
        > op["B_structure"]["surface_against_native_mm"]["right"]["rms"]
    )
