from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from schema3_viewer.app import ViewerApp
from schema3_viewer.ui import ViewerUI

from cv_experiment.schema3 import (
    Schema3Error,
    Schema3ErrorCode,
    Schema3Phase,
    SignSkeleton,
    default_sign_skeleton,
)


class FakeRenderer:
    def __init__(self) -> None:
        self.events: list[str] = []

    def clear(self) -> None:
        self.events.append("clear")

    def render(self, skeleton: SignSkeleton) -> None:
        self.events.append(f"render:{skeleton.symbol}")

    def fit(self, skeleton: SignSkeleton) -> None:
        self.events.append(f"fit:{skeleton.symbol}")


class FakeBackend:
    def __init__(self) -> None:
        self.buttons: dict[str, Callable[[], None]] = {}
        self.status_text = ""
        self.error_text = ""
        self.show_count = 0

    def add_button(self, label: str, callback: Callable[[], None]) -> None:
        self.buttons[label] = callback

    def set_status(self, text: str) -> None:
        self.status_text = text

    def set_error(self, text: str) -> None:
        self.error_text = text

    def show(self) -> None:
        self.show_count += 1


def test_ui_registers_only_the_two_specified_controls_without_opening_a_window() -> None:
    backend = FakeBackend()
    app = ViewerApp(FakeRenderer(), loader=lambda _path: default_sign_skeleton("ASL", "A"))

    ViewerUI(app, backend=backend, chooser=lambda: None)

    assert set(backend.buttons) == {"OPEN SAMPLE", "RESET CAMERA"}
    assert backend.show_count == 0


def test_open_sample_callback_loads_domain_model_and_displays_all_status_facts() -> None:
    backend = FakeBackend()
    renderer = FakeRenderer()
    requested: list[Path] = []

    def loader(path: Path) -> SignSkeleton:
        requested.append(path)
        return default_sign_skeleton("ASL", "A")

    ui = ViewerUI(
        ViewerApp(renderer, loader=loader),
        backend=backend,
        chooser=lambda: Path("sample/body.json"),
    )

    backend.buttons["OPEN SAMPLE"]()

    assert requested == [Path("sample/body.json")]
    assert "Language: ASL" in backend.status_text
    assert "Symbol: A" in backend.status_text
    assert "Schema: 3.0" in backend.status_text
    assert "Landmarks: 50 (Body 8, Left Hand 21, Right Hand 21)" in backend.status_text
    assert "Body: default" in backend.status_text
    assert "Left Hand: default" in backend.status_text
    assert "Right Hand: default" in backend.status_text
    assert backend.error_text == ""
    assert ui.app.skeleton is not None


def test_open_sample_callback_displays_structured_error_fields() -> None:
    backend = FakeBackend()

    def loader(path: Path) -> SignSkeleton:
        raise Schema3Error(
            phase=Schema3Phase.VALIDATE,
            code=Schema3ErrorCode.INVALID_COORDINATE,
            message="coordinate is invalid",
            file=str(path),
            field_path="body.landmarks[0].x",
            expected="finite number",
            actual="NaN",
        )

    ViewerUI(
        ViewerApp(FakeRenderer(), loader=loader),
        backend=backend,
        chooser=lambda: Path("broken/body.json"),
    )

    backend.buttons["OPEN SAMPLE"]()

    assert backend.status_text == ""
    assert "Code: INVALID_COORDINATE" in backend.error_text
    assert "Reason: coordinate is invalid" in backend.error_text
    assert f"File: {Path('broken') / 'body.json'}" in backend.error_text
    assert "Field: body.landmarks[0].x" in backend.error_text
    assert "Expected: finite number" in backend.error_text
    assert "Actual: NaN" in backend.error_text


def test_cancelled_chooser_does_not_change_the_scene() -> None:
    backend = FakeBackend()
    renderer = FakeRenderer()
    ViewerUI(
        ViewerApp(renderer, loader=lambda _path: default_sign_skeleton("ASL", "A")),
        backend=backend,
        chooser=lambda: None,
    )

    backend.buttons["OPEN SAMPLE"]()

    assert renderer.events == []
    assert backend.status_text == ""
    assert backend.error_text == ""


def test_reset_camera_callback_uses_the_current_complete_skeleton() -> None:
    backend = FakeBackend()
    renderer = FakeRenderer()
    app = ViewerApp(renderer, loader=lambda _path: default_sign_skeleton("ASL", "A"))
    ViewerUI(app, backend=backend, chooser=lambda: Path("ASL_A"))
    backend.buttons["OPEN SAMPLE"]()
    renderer.events.clear()

    backend.buttons["RESET CAMERA"]()

    assert renderer.events == ["fit:A"]


def test_run_delegates_to_backend_show() -> None:
    backend = FakeBackend()
    ui = ViewerUI(
        ViewerApp(FakeRenderer(), loader=lambda _path: default_sign_skeleton("ASL", "A")),
        backend=backend,
        chooser=lambda: None,
    )

    ui.run()

    assert backend.show_count == 1


@pytest.mark.parametrize(
    "failure",
    [
        Schema3Error(
            phase=Schema3Phase.RENDER,
            code=Schema3ErrorCode.RENDERING_ERROR,
            message="camera failed",
        ),
        ValueError("camera exploded"),
    ],
)
def test_reset_camera_displays_structured_error_and_successful_retry(
    failure: Exception,
) -> None:
    class RetryFitRenderer(FakeRenderer):
        def __init__(self) -> None:
            super().__init__()
            self.fit_failure: Exception | None = None

        def fit(self, skeleton: SignSkeleton) -> None:
            if self.fit_failure is not None:
                raise self.fit_failure
            super().fit(skeleton)

    backend = FakeBackend()
    renderer = RetryFitRenderer()
    app = ViewerApp(renderer, loader=lambda _path: default_sign_skeleton("ASL", "A"))
    ViewerUI(app, backend=backend, chooser=lambda: Path("ASL_A"))
    backend.buttons["OPEN SAMPLE"]()
    renderer.fit_failure = failure

    backend.buttons["RESET CAMERA"]()

    assert app.skeleton is not None
    assert app.status is None
    assert app.error is not None
    assert app.error.phase is Schema3Phase.RENDER
    assert app.error.code is Schema3ErrorCode.RENDERING_ERROR
    assert backend.status_text == ""
    assert "Code: RENDERING_ERROR" in backend.error_text

    renderer.fit_failure = None
    backend.buttons["RESET CAMERA"]()

    assert app.status is not None
    assert app.error is None
    assert "Language: ASL" in backend.status_text
    assert backend.error_text == ""
