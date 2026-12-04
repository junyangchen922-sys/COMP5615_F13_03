"""Actual Qt/QProcess video intake; no pose inference or cloud request is made."""

from pathlib import Path

import pytest

from tests.test_video_assets import source_video as source_video


@pytest.mark.parametrize("mode", ["static", "dynamic"])
def test_video_dialog_imports_and_loads_a_frame_without_fake_inference(
    qtbot, tmp_path, monkeypatch, source_video, mode
):
    from fingerspelling_asset_generator.resources import ApplicationResources

    from scripts.demo_d01.app import DemoWindow
    from scripts.demo_d01.common import ROOT

    # Construction only: inference must not read these unused resource paths.
    resources = ApplicationResources(
        ROOT,
        tmp_path / "unused-hand.task",
        tmp_path / "unused-pose.task",
        ROOT / "schemas/schema3.0",
    )
    monkeypatch.setattr(
        "scripts.demo_d01.video_pipeline.dialog.config",
        lambda: {
            "output_root": str(tmp_path / "output"),
        },
    )
    window = DemoWindow(resources=resources, output_root=tmp_path / "observations")
    qtbot.addWidget(window)
    window.show()
    window.open_video()
    dialog = window.video_dialog
    assert dialog.target_keys.currentData() == 5
    presets = [dialog.target_keys.itemData(i) for i in range(dialog.target_keys.count())]
    assert presets == [5, 10, 15]
    dialog.mode.setCurrentIndex(dialog.mode.findData(mode))
    dialog.start("import", video=str(source_video), mode=mode)
    qtbot.waitUntil(lambda: not dialog.jobs.busy and dialog.session is not None, timeout=30000)
    assert not dialog.mode.isEnabled()
    assert dialog.suggest.isEnabled() is (mode == "dynamic")
    assert not dialog.fps.isEnabled()
    if mode == "dynamic":
        dialog.target_keys.setCurrentIndex(dialog.target_keys.findData(15))
        dialog.prepare_current()
        assert "at least 4 MANO keys" in dialog.note.text()
        dialog.job_finished(tmp_path, {
            "status": "complete", "suggestions": [{"source_frame": 2, "time_s": 0.5}],
        })
        assert dialog.time.value() == 0.5
        assert dialog.frame is None and not dialog.jobs.busy
    dialog.time.setValue(0.5)
    dialog.extract.click()
    qtbot.waitUntil(lambda: not dialog.jobs.busy and dialog.frame is not None, timeout=30000)
    assert window.controller.state.image_path == Path(dialog.frame["path"])
    assert dialog.frame["time_s"] == 0.5
    assert window.editor_session is None  # Video intake never invents a skeleton.
    assert not dialog.render.isEnabled()
    dialog.save_current()
    assert "MANO preview first" in dialog.note.text()
    if mode == "dynamic":
        from types import SimpleNamespace

        prior = tmp_path / "prior-prepared-package"
        dialog.package = prior
        window.studio = SimpleNamespace(
            jobs=SimpleNamespace(busy=False), preview_directory=tmp_path / "preview",
            preview_target="same-frame", target=lambda: "same-frame",
        )
        monkeypatch.setattr(
            "scripts.demo_d01.video_pipeline.dialog.save_key",
            lambda *_: {"keys": [{"time_s": 0}, {"time_s": 0.5}]},
        )
        dialog.save_current()
        assert dialog.package is None and dialog.reuse_package == prior
        window.studio = None
        # A higher preset must not export an old five-key package as if it had ten keys.
        saved = [{"frame": i, "ai": f"unchanged-{i}.png"} for i in range(5)]
        monkeypatch.setattr(
            "scripts.demo_d01.video_pipeline.dialog.load_package",
            lambda _: {"settings": {"mode": "dynamic"}, "keys": saved},
        )
        dialog.package = prior
        dialog.package_frames = 33
        dialog.target_keys.setCurrentIndex(dialog.target_keys.findData(5))
        assert dialog.render.isEnabled()
        dialog.target_keys.setCurrentIndex(dialog.target_keys.findData(10))
        assert not dialog.render.isEnabled()
        calls = []
        monkeypatch.setattr(dialog, "start", lambda action, **args: calls.append((action, args)))
        dialog.suggest.click()
        assert calls == [("suggest", {"session": str(dialog.session), "key_count": 10})]
        dialog.target_keys.setCurrentIndex(dialog.target_keys.findData(5))
        assert dialog.render.isEnabled() and len(saved) == 5
    dialog.close()
    window.close()
