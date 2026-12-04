"""Explicit first-import edits are retained without inventing pose changes."""

from copy import deepcopy

import numpy as np
import pytest

from scripts.demo_d01.initial_edits import edited_import_targets


def data():
    original = {s: np.zeros((21, 3)).tolist() for s in ("left", "right")}
    seed = np.arange(63).reshape(21, 3) * 0.001
    state = {"hands": [{"side": s, "scene_points": seed.tolist()} for s in original]}
    return original, state, seed


def test_first_import_finger_edit_is_not_ignored():
    original, state, seed = data()
    current = deepcopy(original)
    current["left"][8] = [0.1, 0.2, 0.3]
    targets, record = edited_import_targets(original, current, state)
    np.testing.assert_allclose(targets["left"][8], current["left"][8])
    np.testing.assert_allclose(np.delete(targets["left"], 8, axis=0), np.delete(seed, 8, axis=0))
    np.testing.assert_allclose(targets["right"], seed)
    assert record["hands"]["left"]["changed_point_ids"] == [8]


def test_preconfirmation_layout_edit_preserves_local_pose():
    original, state, seed = data()
    current = deepcopy(original)
    current["left"] = (np.array(current["left"]) + [0.01, 0.02, 0]).tolist()
    targets, _ = edited_import_targets(original, current, state)
    np.testing.assert_allclose(targets["left"], seed + [0.01, 0.02, 0])
    np.testing.assert_allclose(targets["right"], seed)


def test_missing_edited_hand_is_reported_not_silently_ignored():
    original, state, _ = data()
    current = deepcopy(original)
    current["right"][8] = [0.1, 0, 0]
    state["hands"] = state["hands"][:1]
    with pytest.raises(ValueError, match="missing"):
        edited_import_targets(original, current, state)
