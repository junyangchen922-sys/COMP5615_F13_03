from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from schema3_viewer.app import ViewerApp
from schema3_viewer.cli import PHASE_EXIT, parse_args, run
from schema3_viewer.ui import ViewerUI

from cv_experiment.schema3 import (
    Schema3Error,
    Schema3ErrorCode,
    Schema3Phase,
    SignSkeleton,
    default_sign_skeleton,
)

FIXTURE = Path("schemas/schema3.0/fixtures/valid/ASL_A/body.json")


@pytest.mark.parametrize(
    "argv",
    [
        ["--no-gui"],
        ["--no-gui", "--input", "ASL_A"],
        ["--no-gui", "--output", "x.png"],
        ["--no-gui", "--input", "ASL_A", "--output", "x.jpg"],
        ["--output", "x.png"],
        ["--input", "ASL_A", "--output", "x.png"],
        ["--unknown"],
    ],
)
def test_invalid_argument_combinations_exit_two_before_loading(argv: list[str]) -> None:
    loaded: list[Path] = []

    def loader(path: Path) -> SignSkeleton:
        loaded.append(path)
        return default_sign_skeleton("ASL", "A")

    assert run(argv, loader=loader) == 2
    assert loaded == []


def test_parse_args_accepts_only_the_documented_gui_shapes() -> None:
    no_input = parse_args([])
    with_input = parse_args(["--input", "ASL_A/body.json"])

    assert no_input.input is None
    assert no_input.output is None
    assert no_input.no_gui is False
    assert with_input.input == Path("ASL_A/body.json")
    assert with_input.output is None
    assert with_input.no_gui is False


def test_missing_input_maps_to_load_exit_three(tmp_path: Path) -> None:
    output = tmp_path / "preview.png"

    assert run(["--no-gui", "--input", "missing", "--output", str(output)]) == 3
    assert not output.exists()


@pytest.mark.parametrize(
    ("phase", "code", "exit_code"),
    [
        (Schema3Phase.VALIDATE, Schema3ErrorCode.INVALID_HAND_SCHEMA, 4),
        (Schema3Phase.ASSEMBLE, Schema3ErrorCode.ASSEMBLY_ERROR, 5),
    ],
)
def test_loader_phase_errors_have_stable_exit_codes(
    phase: Schema3Phase,
    code: Schema3ErrorCode,
    exit_code: int,
    tmp_path: Path,
) -> None:
    error = Schema3Error(phase=phase, code=code, message="pipeline failed")

    def loader(_path: Path) -> SignSkeleton:
        raise error

    assert (
        run(
            ["--no-gui", "--input", "sample", "--output", str(tmp_path / "x.png")],
            loader=loader,
        )
        == exit_code
    )


class FakePlotter:
    def __init__(self) -> None:
        self.close_count = 0

    def close(self) -> None:
        self.close_count += 1


class FailingRenderRenderer:
    def __init__(self, _plotter: object) -> None:
        self.clear_count = 0

    def clear(self) -> None:
        self.clear_count += 1

    def render(self, skeleton: SignSkeleton) -> None:
        del skeleton
        raise Schema3Error(
            phase=Schema3Phase.RENDER,
            code=Schema3ErrorCode.RENDERING_ERROR,
            message="render failed",
        )

    def fit(self, skeleton: SignSkeleton) -> None:
        del skeleton
        raise AssertionError("fit must not follow a render failure")

    def save_png(self, _path: Path) -> None:
        raise AssertionError("save must not follow a render failure")


def test_render_error_maps_to_exit_six_and_closes_plotter(tmp_path: Path) -> None:
    plotter = FakePlotter()

    assert (
        run(
            ["--no-gui", "--input", "sample", "--output", str(tmp_path / "x.png")],
            loader=lambda _path: default_sign_skeleton("ASL", "A"),
            plotter_factory=lambda **_kwargs: plotter,
            renderer_factory=FailingRenderRenderer,
        )
        == 6
    )
    assert plotter.close_count == 1


def test_structured_error_is_written_to_stderr(capsys: pytest.CaptureFixture[str]) -> None:
    def loader(path: Path) -> SignSkeleton:
        raise Schema3Error(
            phase=Schema3Phase.VALIDATE,
            code=Schema3ErrorCode.INVALID_COORDINATE,
            message="bad coordinate",
            file=str(path / "body.json"),
            field_path="body.landmarks[0].x",
            expected="finite number",
            actual="NaN",
        )

    exit_code = run(["--no-gui", "--input", "sample", "--output", "x.png"], loader=loader)

    error_output = capsys.readouterr().err
    assert exit_code == 4
    assert "INVALID_COORDINATE" in error_output
    assert str(Path("sample") / "body.json") in error_output
    assert "body.landmarks[0].x" in error_output


def test_phase_mapping_is_complete_and_exact() -> None:
    assert PHASE_EXIT == {
        Schema3Phase.LOAD: 3,
        Schema3Phase.VALIDATE: 4,
        Schema3Phase.ASSEMBLE: 5,
        Schema3Phase.RENDER: 6,
    }


def test_headless_fixture_writes_a_nonempty_png_and_exits_zero(tmp_path: Path) -> None:
    output = tmp_path / "preview.png"

    exit_code = run(["--no-gui", "--input", str(FIXTURE), "--output", str(output)])

    assert exit_code == 0
    assert output.stat().st_size > 0
    assert output.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_gui_mode_runs_in_an_interactive_plotter_and_closes_it() -> None:
    plotter = FakePlotter()
    events: list[str] = []

    class GuiRenderer:
        def __init__(self, _plotter: object) -> None:
            pass

        def clear(self) -> None:
            events.append("clear")

        def render(self, skeleton: SignSkeleton) -> None:
            events.append(f"render:{skeleton.symbol}")

        def fit(self, skeleton: SignSkeleton) -> None:
            events.append(f"fit:{skeleton.symbol}")

    class FakeUI:
        def run(self) -> None:
            events.append("show")

    def ui_factory(_app: object) -> FakeUI:
        return FakeUI()

    def plotter_factory(**kwargs: Any) -> FakePlotter:
        assert kwargs == {"off_screen": False}
        return plotter

    exit_code = run(
        ["--input", "sample"],
        loader=lambda _path: default_sign_skeleton("ASL", "A"),
        plotter_factory=plotter_factory,
        renderer_factory=GuiRenderer,
        ui_factory=ui_factory,
    )

    assert exit_code == 0
    assert events == ["clear", "render:A", "fit:A", "show"]
    assert plotter.close_count == 1


def test_gui_mode_shows_an_initial_load_error_then_returns_its_phase() -> None:
    plotter = FakePlotter()
    visible_errors: list[Schema3ErrorCode | None] = []

    class GuiRenderer:
        def __init__(self, _plotter: object) -> None:
            pass

        def clear(self) -> None:
            pass

        def render(self, skeleton: SignSkeleton) -> None:
            del skeleton

        def fit(self, skeleton: SignSkeleton) -> None:
            del skeleton

    class FakeUI:
        def __init__(self, app: object) -> None:
            self._app = app

        def run(self) -> None:
            app = self._app
            assert isinstance(app, ViewerApp)
            visible_errors.append(app.error.code if app.error is not None else None)

    def loader(path: Path) -> SignSkeleton:
        raise Schema3Error(
            phase=Schema3Phase.VALIDATE,
            code=Schema3ErrorCode.INVALID_HAND_SCHEMA,
            message="invalid hand",
            file=str(path),
        )

    exit_code = run(
        ["--input", "bad"],
        loader=loader,
        plotter_factory=lambda **_kwargs: plotter,
        renderer_factory=GuiRenderer,
        ui_factory=FakeUI,
    )

    assert exit_code == 4
    assert visible_errors == [Schema3ErrorCode.INVALID_HAND_SCHEMA]
    assert plotter.close_count == 1


def test_cleanup_failure_does_not_change_the_original_validation_exit(
    tmp_path: Path,
) -> None:
    class RaisingCleanupRenderer:
        cleanup_incomplete = True

        def __init__(self, _plotter: object) -> None:
            pass

        def clear(self) -> None:
            raise OSError("cleanup failed")

        def render(self, skeleton: SignSkeleton) -> None:
            del skeleton

        def fit(self, skeleton: SignSkeleton) -> None:
            del skeleton

        def save_png(self, path: Path) -> None:
            del path

    def loader(path: Path) -> SignSkeleton:
        raise Schema3Error(
            phase=Schema3Phase.VALIDATE,
            code=Schema3ErrorCode.INVALID_HAND_SCHEMA,
            message="invalid hand",
            file=str(path),
        )

    exit_code = run(
        ["--no-gui", "--input", "bad", "--output", str(tmp_path / "x.png")],
        loader=loader,
        plotter_factory=lambda **_kwargs: FakePlotter(),
        renderer_factory=RaisingCleanupRenderer,
    )

    assert exit_code == 4


def test_gui_reset_camera_failure_remains_a_render_exit() -> None:
    plotter = FakePlotter()
    observed_state: list[tuple[Schema3Phase | None, bool]] = []

    class FailingResetRenderer:
        def __init__(self, _plotter: object) -> None:
            self.fit_count = 0

        def clear(self) -> bool:
            return True

        def render(self, skeleton: SignSkeleton) -> None:
            del skeleton

        def fit(self, skeleton: SignSkeleton) -> None:
            del skeleton
            self.fit_count += 1
            if self.fit_count > 1:
                raise ValueError("camera reset failed")

    class ResettingUI:
        def __init__(self, app: ViewerApp) -> None:
            self._app = app

        def run(self) -> None:
            class ResetBackend:
                def __init__(self) -> None:
                    self.buttons: dict[str, Any] = {}

                def add_button(self, label: str, callback: Any) -> None:
                    self.buttons[label] = callback

                def set_status(self, text: str) -> None:
                    del text

                def set_error(self, text: str) -> None:
                    del text

                def show(self) -> None:
                    pass

            backend = ResetBackend()
            ViewerUI(self._app, backend=backend, chooser=lambda: None)
            backend.buttons["RESET CAMERA"]()
            observed_state.append(
                (
                    self._app.error.phase if self._app.error is not None else None,
                    self._app.status is None,
                )
            )

    exit_code = run(
        ["--input", "sample"],
        loader=lambda _path: default_sign_skeleton("ASL", "A"),
        plotter_factory=lambda **_kwargs: plotter,
        renderer_factory=FailingResetRenderer,
        ui_factory=ResettingUI,
    )

    assert exit_code == 6
    assert observed_state == [(Schema3Phase.RENDER, True)]
    assert plotter.close_count == 1
