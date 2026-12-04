"""Run with the native HaMeR Python; no model files or network required."""

from copy import deepcopy

import numpy as np
import pytest

pytest.importorskip("smplx")
from scripts.demo_d01 import mano_native as native


@pytest.mark.parametrize("side", ["left", "right"])
def test_initial_fit_uses_all_xy_targets_and_native_depth(tmp_path, monkeypatch, side):
    points = np.c_[np.linspace(0, .1, 21), np.full(21, .4), np.full(21, .02)]
    target = points + [.002, -.001, .3]
    result = {"pixel_scale": 1000., "scene_origin_xy_m": [0., .4], "hands": [{
        "side": side, "scene_points": points.tolist(), "layout_z": 0., "x": [0.] * 51,
        "observation": {"width": 640, "height": 480, "side": side},
        "common": {"scale_pixels_per_native": 1000.},
    }]}

    class FakeSolver:
        j0 = np.zeros((1, 3))

        def configure_edit(self, x, z, factor, changed):
            np.testing.assert_allclose(z, points[:, 2])
            assert changed.all() and len(changed) == 21

        def edit(self, x, obs, common):
            expected = np.c_[320 - target[:, 0] * 1000, 240 - (target[:, 1] - .4) * 1000]
            if side == "left":
                expected[:, 0] = 639 - expected[:, 0]
            np.testing.assert_allclose(obs["xy_canonical_pixels"], expected)
            assert obs["manual_weights"] == [1.] * 21
            return np.array(x), {"numerical_converged": True}

    fitted = np.c_[target[:, :2], points[:, 2]]
    arrays = {"raw_vertices": points, "global_orient": np.eye(3), "hand_pose": np.eye(3)}
    monkeypatch.setattr(native, "scene", lambda *a: (
        arrays, {"bone_length_max_change_native": 0.}, fitted, fitted
    ))
    meshes = {}
    native.fit_initial_targets(FakeSolver(), result, meshes, {side: target}, tmp_path)
    np.testing.assert_allclose(meshes["points_0"], fitted)
    assert result["hands"][0]["metrics"]["initial_xy_rms_after_m"] == 0.

    before = deepcopy(result)
    monkeypatch.setattr(native, "scene", lambda *a: (
        arrays, {"bone_length_max_change_native": 0.}, fitted + 1, fitted + 1
    ))
    with pytest.raises(ValueError, match="previous skeleton retained"):
        native.fit_initial_targets(FakeSolver(), result, meshes, {side: target}, tmp_path)
    assert result == before
