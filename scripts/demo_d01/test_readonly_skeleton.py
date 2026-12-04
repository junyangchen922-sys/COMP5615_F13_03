"""Downstream results must not write into the authoritative editor session."""

import ast
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.demo_d01.common import setup_imports, sha, write

setup_imports()
from scripts.demo_d01.initial_edits import edited_import_targets
from scripts.demo_d01.studio import Studio
from scripts.demo_d01.test_state import fake_studio


class ForbiddenEditor:
    def __getattr__(self, name):
        raise AssertionError("Completion must not access editor: " + name)


@pytest.mark.parametrize("kind", ["preview", "references", "generate", "trace", "recover"])
@pytest.mark.parametrize("status", ["complete", "failed"])
def test_completion_never_touches_editor(tmp_path, kind, status):
    s = fake_studio()
    s.editor = ForbiddenEditor()
    s.output_camera = {}
    s.show_mesh = lambda *_: None
    write(tmp_path / "job.json", {"kind": kind, "input_id": "new-target" if kind == "preview" else "new-settings"})
    Studio.finished(s, tmp_path, {
        "status": status, "backend": "hamer_mano", "scales": None,
        "diagnostics": {"left": {"max_target_error_m": .02}},
    })
    if kind == "preview" and status == "complete":
        assert s.preview_directory == tmp_path  # Not swallowed by an exception handler.
        assert s.preview_target == "new-target"


def test_studio_has_no_editor_mutation_calls():
    tree = ast.parse(Path(__file__).with_name("studio.py").read_text(encoding="utf8"))
    forbidden = {"_apply_edit", "synchronized_skeleton", "refresh_skeleton", "show_skeleton"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            assert getattr(node.func, "attr", getattr(node.func, "id", "")) not in forbidden
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            assert all("self.editor." not in ast.unparse(t) for t in targets)


def test_preview_residual_is_not_misinterpreted_as_user_edit():
    original = {s: np.zeros((21, 3)).tolist() for s in ("left", "right")}
    state = {"hands": [{"side": s, "scene_points": (np.ones((21, 3)) * .01).tolist()}
                       for s in original]}
    frozen = deepcopy(original)
    targets, _ = edited_import_targets(original, original, state)
    for h in state["hands"]:
        np.testing.assert_array_equal(targets[h["side"]], h["scene_points"])
    current = deepcopy(original)
    current["left"] = (np.asarray(current["left"]) + [.005, 0, 0]).tolist()
    targets, _ = edited_import_targets(original, current, state)
    np.testing.assert_allclose(targets["left"], np.asarray(state["hands"][0]["scene_points"]) + [.005, 0, 0])
    assert original == frozen


def test_resume_does_not_modify_editor(tmp_path, monkeypatch):
    from PIL import Image

    Image.new("RGB", (2, 2)).save(tmp_path / "photo.png")
    write(tmp_path / "native-state.json", {"rejection_reasons": []})
    (tmp_path / "meshes.npz").write_bytes(b"hash checked before next preview")
    record = {key: sha(tmp_path / name) for name, key in (
        ("photo.png", "photo_sha256"), ("native-state.json", "state_sha256"),
        ("meshes.npz", "mesh_sha256"),
    )}
    write(tmp_path / "session.json", record)
    monkeypatch.setattr("scripts.demo_d01.studio.QFileDialog.getOpenFileName", lambda *a: (str(tmp_path / "session.json"), ""))
    editor = SimpleNamespace(controller=SimpleNamespace(state=SimpleNamespace(image_path=tmp_path / "photo.png")))
    s = fake_studio()
    s.editor, s.jobs = editor, SimpleNamespace(busy=False)
    s.size = SimpleNamespace(setCurrentIndex=lambda x: None, findData=lambda x: 0)
    called = []
    s.update_preview = lambda: called.append(True)
    before = deepcopy(editor)
    Studio.resume_mano(s)
    assert editor == before
    assert called == [True]
