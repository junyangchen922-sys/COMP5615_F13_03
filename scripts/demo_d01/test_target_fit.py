"""Metric palm calibration and stale-preview migration regressions."""

from copy import deepcopy
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.demo_d01.common import read, sha, write
from scripts.demo_d01.target_fit import FIT_CONTRACT, palm_scale_ratio


def test_palm_scale_is_invariant_to_rotation_translation_and_wrist_spacing():
    rng = np.random.default_rng(52)
    source = rng.normal(size=(21, 3)) * 0.03
    rotation, _ = np.linalg.qr(rng.normal(size=(3, 3)))
    for offset in ([0, 0, 0], [0.3, -0.5, 0.2]):
        target = source @ rotation * 1.35 + offset
        assert palm_scale_ratio(source, target) == pytest.approx(1.35)


@pytest.mark.parametrize("kind", ["zero", "nan", "huge", "shape"])
def test_invalid_palm_calibration_is_rejected(kind):
    source = np.arange(63).reshape(21, 3) * 0.001
    target = source.copy()
    if kind == "zero":
        target[:] = 0
    if kind == "nan":
        target[5, 0] = np.nan
    if kind == "huge":
        target *= 10
    if kind == "shape":
        target = target[:20]
    with pytest.raises(ValueError):
        palm_scale_ratio(source, target)


@pytest.mark.parametrize("modern", [False, True])
def test_legacy_preview_rebuilds_from_source_but_current_preview_replays(
    tmp_path, monkeypatch, modern
):
    from scripts.demo_d01 import mano_bridge

    monkeypatch.setattr(mano_bridge, "resources", lambda: {"native_python": "unused"})
    targets = {s: np.full((21, 3), 0.02).tolist() for s in ("left", "right")}
    state = {
        "editor_targets": deepcopy(targets),
        "hands": [{"side": s, "scene_points": np.full((21, 3), 0.03).tolist()} for s in targets],
    }
    if modern:
        state["fit_contract"] = FIT_CONTRACT
    prior = tmp_path / "prior"
    prior.mkdir()
    write(prior / "native-state.json", state)
    dest = tmp_path / "next"
    dest.mkdir()
    skeleton = SimpleNamespace(
        **{
            s + "_hand": SimpleNamespace(
                landmarks=[SimpleNamespace(x=p[0], y=p[1], z=p[2]) for p in points]
            )
            for s, points in targets.items()
        }
    )
    before = repr(skeleton)

    class StopBeforeNative(Exception):
        pass

    def stop(*args, **kwargs):
        raise StopBeforeNative

    monkeypatch.setattr(mano_bridge.subprocess, "run", stop)
    with pytest.raises(StopBeforeNative):
        mano_bridge.preview(
            dest,
            {"mano_previous": str(prior), "mano_previous_sha256": sha(prior / "native-state.json")},
            skeleton,
        )
    request = read(dest / "native-request.json")
    assert request["editor_targets"] == targets
    assert repr(skeleton) == before
    if modern:
        assert request["prior"] == str(prior)
        assert request["targets"]["left"] == state["hands"][0]["scene_points"]
    else:
        assert request["prior"] is None
        assert request["targets"] == targets
        assert read(dest / "fit-migration.json")["to"] == FIT_CONTRACT
