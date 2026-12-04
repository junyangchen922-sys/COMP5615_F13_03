"""Small PyVista UI for opening and inspecting one Schema 3.0 sample."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Protocol

import pyvista as pv

from cv_experiment.schema3 import Schema3Error

from .app import ViewerApp, ViewerStatus
from .renderer import SkeletonRenderer


class ViewerUIBackend(Protocol):
    """Test seam for the interactive window and its two controls."""

    def add_button(self, label: str, callback: Callable[[], None]) -> None: ...

    def set_status(self, text: str) -> None: ...

    def set_error(self, text: str) -> None: ...

    def show(self) -> None: ...


class PyVistaUIBackend:
    """Native VTK overlay controls on the render window."""

    _BUTTON_POSITIONS = {
        "OPEN SAMPLE": (10.0, 10.0),
        "RESET CAMERA": (210.0, 10.0),
    }
    _LABEL_POSITIONS = {
        "OPEN SAMPLE": (62.0, 23.0),
        "RESET CAMERA": (262.0, 23.0),
    }

    def __init__(self, plotter: pv.Plotter) -> None:
        self._plotter = plotter

    def add_button(self, label: str, callback: Callable[[], None]) -> None:
        position = self._BUTTON_POSITIONS[label]
        self._plotter.add_checkbox_button_widget(
            lambda _value: callback(),
            position=position,
            size=34,
            color_on="#3A86FF",
            color_off="#4D5966",
            background_color="#F5F7FA",
        )
        self._plotter.add_text(
            label,
            position=self._LABEL_POSITIONS[label],
            font_size=10,
            color="#F5F7FA",
            name=f"schema3-control-{label.lower().replace(' ', '-')}",
            render=False,
        )

    def set_status(self, text: str) -> None:
        self._plotter.add_text(
            text,
            position="upper_left",
            font_size=11,
            color="#F5F7FA",
            shadow=True,
            name="schema3-status",
            render=True,
        )

    def set_error(self, text: str) -> None:
        self._plotter.add_text(
            text,
            position=(10.0, 78.0),
            font_size=10,
            color="#FFB4AB",
            shadow=True,
            name="schema3-error",
            render=True,
        )

    def show(self) -> None:
        self._plotter.show(title="Schema 3.0 Viewer")


class ViewerUI:
    """Bind the two GUI callbacks to the transactional application controller."""

    def __init__(
        self,
        app: ViewerApp,
        *,
        backend: ViewerUIBackend | None = None,
        chooser: Callable[[], Path | None] | None = None,
    ) -> None:
        self.app = app
        self._chooser = chooser or choose_sample
        self._backend = backend or PyVistaUIBackend(_plotter_for(app))
        self._backend.add_button("OPEN SAMPLE", self.open_sample)
        self._backend.add_button("RESET CAMERA", self.reset_camera)
        self.refresh()

    def open_sample(self) -> None:
        """Choose and transactionally load a sample directory or body.json."""
        entry = self._chooser()
        if entry is None:
            return
        self.app.load(entry)
        self.refresh()

    def reset_camera(self) -> None:
        """Restore the camera only when a complete skeleton is current."""
        self.app.reset_camera()
        self.refresh()

    def refresh(self) -> None:
        """Copy controller state into the two readable text overlays."""
        self._backend.set_status(_format_status(self.app.status))
        self._backend.set_error(_format_error(self.app.error, self.app.cleanup_error))

    def run(self) -> None:
        self._backend.show()


def choose_sample() -> Path | None:
    """Use a hidden Tk root to choose a directory or its body.json."""
    import tkinter as tk
    from tkinter import filedialog, messagebox

    root = tk.Tk()
    root.withdraw()
    try:
        choose_directory = messagebox.askyesnocancel(
            "Open Schema 3.0 sample",
            "Choose Yes for a sample directory or No for body.json.",
            parent=root,
        )
        if choose_directory is None:
            return None
        selected = (
            filedialog.askdirectory(parent=root, title="Open sample directory")
            if choose_directory
            else filedialog.askopenfilename(
                parent=root,
                title="Open body.json",
                filetypes=(("Schema 3 body", "body.json"), ("JSON files", "*.json")),
            )
        )
        return Path(selected) if selected else None
    finally:
        root.destroy()


def _plotter_for(app: ViewerApp) -> pv.Plotter:
    renderer = app.renderer
    if not isinstance(renderer, SkeletonRenderer):
        raise TypeError("default ViewerUI backend requires a SkeletonRenderer")
    return renderer.plotter


def _format_status(status: ViewerStatus | None) -> str:
    if status is None:
        return ""
    return "\n".join(
        (
            f"Language: {status.sign_language}",
            f"Symbol: {status.symbol}",
            f"Schema: {status.schema_version}",
            (
                f"Landmarks: {status.total_count} "
                f"(Body {status.body_count}, Left Hand {status.left_hand_count}, "
                f"Right Hand {status.right_hand_count})"
            ),
            f"Body: {status.body_status}",
            f"Left Hand: {status.left_hand_status}",
            f"Right Hand: {status.right_hand_status}",
        )
    )


def _format_error(error: Schema3Error | None, cleanup_error: Schema3Error | None = None) -> str:
    if error is None:
        return ""
    lines = [
        "SCHEMA 3.0 ERROR",
        f"Code: {error.code}",
        f"Reason: {error.message}",
        f"File: {_display(error.file)}",
        f"Field: {_display(error.field_path)}",
        f"Expected: {_display(error.expected)}",
        f"Actual: {_display(error.actual)}",
    ]
    if cleanup_error is not None and cleanup_error is not error:
        lines.extend(
            (
                "",
                "CLEANUP INCOMPLETE",
                f"Reason: {cleanup_error.message}",
                f"Actual: {_display(cleanup_error.actual)}",
            )
        )
    return "\n".join(lines)


def _display(value: object | None) -> str:
    return "—" if value is None else str(value)
