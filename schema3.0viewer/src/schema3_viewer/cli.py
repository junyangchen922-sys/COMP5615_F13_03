"""Command-line entry point for interactive and headless Schema 3.0 viewing."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NoReturn, Protocol, cast

import pyvista as pv

from cv_experiment.schema3 import (
    Schema3Error,
    Schema3ErrorCode,
    Schema3Phase,
    SignSkeleton,
    load_sign_skeleton,
)

from .app import ViewerApp, ViewerRenderer, ViewerUIRunner
from .renderer import SkeletonRenderer

PHASE_EXIT = {
    Schema3Phase.LOAD: 3,
    Schema3Phase.VALIDATE: 4,
    Schema3Phase.ASSEMBLE: 5,
    Schema3Phase.RENDER: 6,
}


class CloseablePlotter(Protocol):
    def close(self) -> None: ...


class HeadlessRenderer(ViewerRenderer, Protocol):
    def save_png(self, path: Path) -> None: ...


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse and validate the Viewer CLI's exact supported combinations."""
    parser = argparse.ArgumentParser(prog="schema3-viewer")
    parser.add_argument("--input", type=Path, help="sample directory or body.json")
    parser.add_argument("--output", type=Path, help="headless .png output path")
    parser.add_argument("--no-gui", action="store_true", help="render off-screen")
    args = parser.parse_args(argv)

    if args.no_gui:
        if args.input is None or args.output is None:
            parser.error("--no-gui requires both --input and --output")
        if args.output.suffix.lower() != ".png":
            parser.error("--output must use the .png extension")
    elif args.output is not None:
        parser.error("--output is only valid with --no-gui")
    return args


def run(
    argv: Sequence[str] | None = None,
    *,
    loader: Callable[[Path], SignSkeleton] = load_sign_skeleton,
    plotter_factory: Callable[..., CloseablePlotter] | None = None,
    renderer_factory: Callable[[object], ViewerRenderer] | None = None,
    ui_factory: Callable[[ViewerApp], ViewerUIRunner] | None = None,
) -> int:
    """Run once and return the stable CLI exit code for the observed phase."""
    try:
        args = parse_args(argv)
    except SystemExit as error:
        return _argument_exit_code(error.code)

    make_plotter = plotter_factory or _create_plotter
    make_renderer = renderer_factory or _create_renderer
    plotter: CloseablePlotter | None = None
    try:
        plotter = make_plotter(off_screen=bool(args.no_gui))
        renderer = make_renderer(plotter)
        app = ViewerApp(renderer, loader=loader, ui_factory=ui_factory)

        load_succeeded = args.input is None or app.load(args.input)

        if args.no_gui:
            if not load_succeeded:
                return _report_app_error(app)
            cast(HeadlessRenderer, renderer).save_png(cast(Path, args.output))
        else:
            app.run()
            if app.error is not None:
                return _report_app_error(app)
        return 0
    except Schema3Error as error:
        return _report_error(error)
    except Exception as error:
        return _report_error(
            Schema3Error(
                phase=Schema3Phase.RENDER,
                code=Schema3ErrorCode.RENDERING_ERROR,
                message="viewer could not complete rendering",
                actual=str(error),
            )
        )
    finally:
        if plotter is not None:
            try:
                plotter.close()
            except Exception:
                pass


def main() -> NoReturn:
    """Console-script adapter."""
    raise SystemExit(run(sys.argv[1:]))


def _create_plotter(*, off_screen: bool) -> CloseablePlotter:
    return pv.Plotter(off_screen=off_screen)


def _create_renderer(plotter: object) -> ViewerRenderer:
    return SkeletonRenderer(cast(pv.Plotter, plotter))


def _argument_exit_code(code: object) -> int:
    return code if isinstance(code, int) else 2


def _report_app_error(app: ViewerApp) -> int:
    if app.error is None:
        return 6
    if app.cleanup_error is not None and app.cleanup_error is not app.error:
        print(f"cleanup diagnostic: {app.cleanup_error}", file=sys.stderr)
    return _report_error(app.error)


def _report_error(error: Schema3Error) -> int:
    print(error, file=sys.stderr)
    return PHASE_EXIT[error.phase]
