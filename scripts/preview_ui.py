"""Render reproducible desktop UI previews using a labelled template skeleton.

Run from the repository root: .venv/Scripts/python.exe scripts/preview_ui.py
No inference, model downloads, or reviewed-output writes are performed.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Run against this checkout, even when the virtualenv contains installed release packages.
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / folder / "src") for folder in (
    ".", "fingerspelling-asset-generator", "schema3.0viewer",
)]
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if sys.platform == "win32" else "offscreen")

from fingerspelling_asset_generator.joint_editor import (  # noqa: E402
    ALL_JOINTS,
    JointEditSession,
)
from fingerspelling_asset_generator.main_window import MainWindow  # noqa: E402
from fingerspelling_asset_generator.resources import ApplicationResources  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from cv_experiment.schema3 import default_sign_skeleton  # noqa: E402


def main() -> None:
    output = Path("output/ui-preview")
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    resources = ApplicationResources(Path.cwd(), Path("hand"), Path("pose"), Path("schemas"))
    window = MainWindow(resources=resources, output_root=output)
    window.resize(1440, 900)
    window.show()

    def capture(name: str) -> None:
        app.processEvents()
        QTest.qWait(200)
        window.view.save_png(output / f"{name}-scene.png")
        window.screen().grabWindow(window.winId()).save(str(output / f"{name}.png"))

    capture("empty")
    skeleton = default_sign_skeleton("BSL", "B")
    window.view.show_skeleton(skeleton)
    window.editor_session = JointEditSession(skeleton)
    window.editor_session.select(ALL_JOINTS[4])
    window.view.select_joint(window.editor_session.selected)
    window._sync_editor()
    window.scene_label.setText("BSL · B  |  Template skeleton · UI preview")
    window.provenance_label.setText("Body: template    Left Hand: template    Right Hand: template")
    capture("browse")
    window.editor_panel.edit_toggle.click()
    capture("edit")
    window.resize(1220, 820)
    capture("default-size")
    window.resize(880, 640)
    capture("compact")
    window.close()
    print(f"Saved UI previews to {output.resolve()}")


if __name__ == "__main__":
    main()
