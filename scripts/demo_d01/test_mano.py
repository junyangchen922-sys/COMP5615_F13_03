# ruff: noqa: E402
"""Risk tests for MANO integration. No native weights or cloud access required."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from scripts.demo_d01.common import setup_imports, write

setup_imports()
from cv_experiment.schema3 import default_sign_skeleton
from scripts.demo_d01.generation import request_config
from scripts.demo_d01.mano_bridge import resources, synchronized_skeleton
from scripts.demo_d01.studio import Studio
from scripts.demo_d01.test_state import fake_studio


def test_generation_default_is_native_2048():
    assert request_config()["parameters"]["size"] == "2048*2048"
    with pytest.raises(ValueError):
        request_config("4096*4096")


def test_missing_model_configuration_fails_without_legacy_substitution(monkeypatch):
    monkeypatch.setattr("scripts.demo_d01.mano_bridge.config", lambda: {})
    with pytest.raises(ValueError, match="native_python"):
        resources()


def test_synchronize_preserves_body_and_absent_hand():
    sk = default_sign_skeleton("BSL", "test")
    points = [[p.x + 0.001, p.y + 0.002, p.z] for p in sk.left_hand.landmarks]
    result = synchronized_skeleton(sk, {"hands": [{"side": "left", "scene_points": points}]})
    assert result.right_hand == sk.right_hand
    assert result.body.left_wrist == result.left_hand.landmarks[0]
    assert replace(result.body, left_wrist=sk.body.left_wrist) == sk.body


def test_rejected_mano_candidate_never_becomes_current_preview(tmp_path):
    s = fake_studio()
    write(
        tmp_path / "job.json",
        {"kind": "preview", "backend": "hamer_mano", "input_id": "new-target"},
    )
    Studio.finished(s, tmp_path, {"status": "adjustment_rejected", "message": "New intersections"})
    assert s.preview_directory == "valid-preview"
    assert "New intersections" in s.task_note.text


def test_late_mano_prediction_does_not_mutate_editor(tmp_path):
    s = fake_studio()
    s.editor = SimpleNamespace()
    write(
        tmp_path / "job.json",
        {"kind": "preview", "backend": "hamer_mano", "input_id": "old-target"},
    )
    Studio.finished(s, tmp_path, {"status": "complete", "backend": "hamer_mano"})
    assert s.preview_directory == "valid-preview"
    assert "earlier settings" in s.task_note.text


def test_unsolved_targets_cannot_be_saved_as_current_full_pose(tmp_path, monkeypatch):
    s = fake_studio()
    s.jobs = SimpleNamespace(busy=False)
    s.preview_directory = tmp_path
    s.preview_target = "previous-target"
    write(tmp_path / "native-state.json", {})

    def unexpected_dialog(*args, **kwargs):
        pytest.fail("Stale pose must be rejected before choosing a save directory")

    monkeypatch.setattr(
        "scripts.demo_d01.studio.QFileDialog.getExistingDirectory", unexpected_dialog
    )
    Studio.save_mano(s)
    assert "Update the hand pose" in s.task_note.text
