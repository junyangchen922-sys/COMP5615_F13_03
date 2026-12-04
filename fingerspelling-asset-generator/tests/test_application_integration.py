from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QMainWindow

from fingerspelling_asset_generator import application
from fingerspelling_asset_generator.resources import ApplicationResources, ResourceError


def test_application_reuses_qapplication_resolves_resources_and_shows_window(qapp, tmp_path):
    resources = ApplicationResources(tmp_path, tmp_path / "hand", tmp_path / "pose", tmp_path)
    resource_calls = []
    received = {}

    def resource_factory():
        resource_calls.append(True)
        return resources

    def window_factory(**kwargs):
        received.update(kwargs)
        return QMainWindow()

    app, window = application.create_application(
        ["demo"], resource_factory=resource_factory, window_factory=window_factory
    )
    try:
        assert app is qapp
        assert resource_calls == [True]
        assert received["resources"] is resources
        assert received["output_root"] == Path(QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation
        )) / "FingerspellingAssetGenerator" / "outputs"
        assert window.isVisible()
    finally:
        window.close()


def test_main_returns_event_loop_exit_code(monkeypatch):
    class FakeApplication:
        def exec(self):
            return 7

    monkeypatch.setattr(
        application, "create_application", lambda argv: (FakeApplication(), object())
    )
    assert application.main(["demo"]) == 7


def test_startup_resource_failure_is_visible_logged_and_returns_nonzero(
    qapp, tmp_path, monkeypatch
):
    messages = []

    def fail(argv):
        raise ResourceError("Hand model", tmp_path / "missing.task")

    monkeypatch.setattr(application, "create_application", fail)
    monkeypatch.setattr(application.QMessageBox, "critical", lambda *args: messages.append(args))
    probe_log = tmp_path / "startup error.log"
    monkeypatch.setenv("FAG_STARTUP_PROBE_LOG", str(probe_log))
    assert application.main(["demo"]) == 1
    assert "Hand model" in messages[0][2]
    assert "ResourceError" in probe_log.read_text(encoding="utf-8")


def test_probe_startup_failure_logs_without_opening_modal(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(
        application,
        "create_application",
        lambda argv: (_ for _ in ()).throw(RuntimeError("probe failure")),
    )
    messages = []
    monkeypatch.setattr(application.QMessageBox, "critical", lambda *args: messages.append(args))
    probe_log = tmp_path / "probe-startup.log"
    monkeypatch.setenv("FAG_STARTUP_PROBE", "1")
    monkeypatch.setenv("FAG_STARTUP_PROBE_LOG", str(probe_log))

    assert application.main(["demo"]) == 1
    assert messages == []
    assert "probe failure" in probe_log.read_text(encoding="utf-8")
