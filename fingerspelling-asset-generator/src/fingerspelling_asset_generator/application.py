"""Desktop entrypoint and application-level resource wiring."""

from __future__ import annotations

import os
import sys
import traceback
from collections.abc import Callable, Sequence
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QTimer
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox

from .main_window import MainWindow
from .resources import ApplicationResources, locate_resources


def create_application(
    argv: Sequence[str],
    *,
    resource_factory: Callable[[], ApplicationResources] = locate_resources,
    window_factory: Callable[..., QMainWindow] = MainWindow,
) -> tuple[QApplication, QMainWindow]:
    app = _application(argv)
    app.setApplicationName("Fingerspelling Asset Generator")
    app.setOrganizationName("COMP5615")
    resources = resource_factory()
    documents = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    if not documents:
        raise RuntimeError("Windows did not provide a Documents directory for output.")
    output_root = Path(documents) / "FingerspellingAssetGenerator" / "outputs"
    probe_enabled = os.environ.get("FAG_STARTUP_PROBE") == "1"
    probe_image = os.environ.get("FAG_STARTUP_PROBE_IMAGE") if probe_enabled else None
    probe_output = os.environ.get("FAG_STARTUP_PROBE_OUTPUT") if probe_image else None
    if probe_image:
        if not probe_output:
            raise RuntimeError("A processing probe requires FAG_STARTUP_PROBE_OUTPUT.")
        output_root = Path(probe_output) / "samples"
    window = window_factory(resources=resources, output_root=output_root)
    window.show()
    if probe_image and probe_output:
        from .smoke_probe import start_processing_probe

        if not isinstance(window, MainWindow):
            raise TypeError("The processing probe requires the real MainWindow.")
        start_processing_probe(window, Path(probe_image), Path(probe_output), "BSL", "B")
    elif probe_enabled:
        QTimer.singleShot(1_500, app.quit)
    return app, window


def _application(argv: Sequence[str]) -> QApplication:
    app = QApplication.instance()
    if app is None:
        return QApplication(list(argv))
    if not isinstance(app, QApplication):
        raise RuntimeError("A non-GUI Qt application is already running.")
    return app


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv if argv is None else argv)
    try:
        app, window = create_application(arguments)
    except Exception as error:
        probe_log = os.environ.get("FAG_STARTUP_PROBE_LOG")
        if probe_log:
            Path(probe_log).write_text(traceback.format_exc(), encoding="utf-8")
        if os.environ.get("FAG_STARTUP_PROBE") == "1":
            return 1
        _application(arguments)
        QMessageBox.critical(
            None, "Fingerspelling Asset Generator — Startup Error",
            f"The application could not start.\n\n{error}",
        )
        return 1
    # Keep the main window alive for the complete Qt event loop.
    _ = window
    return app.exec()
