from __future__ import annotations

from cv_experiment.schema3 import default_sign_skeleton
from PySide6.QtWidgets import QDialog

from fingerspelling_asset_generator.svg_asset import CameraSnapshot
from fingerspelling_asset_generator.svg_preview import SvgExportDialog


def camera() -> CameraSnapshot:
    return CameraSnapshot(
        position=(0.0, 0.0, -3.0),
        focal_point=(0.0, 0.0, 0.0),
        view_up=(0.0, 1.0, 0.0),
        direction=(0.0, 0.0, 1.0),
    )


def test_export_dialog_collects_auditable_defaults(qtbot) -> None:
    dialog = SvgExportDialog(
        default_sign_skeleton("BSL", "B"), camera(), allow_export=True
    )
    qtbot.addWidget(dialog)

    dialog.accept()

    assert dialog.result() == QDialog.DialogCode.Accepted
    assert dialog.export_options is not None
    assert dialog.export_options.hand == "both"
    assert dialog.export_options.licence == "NOASSERTION"
    assert dialog.export_options.consultant_status == "pending"


def test_approved_signoff_requires_consultant_id(qtbot) -> None:
    dialog = SvgExportDialog(
        default_sign_skeleton("BSL", "B"), camera(), allow_export=True
    )
    qtbot.addWidget(dialog)
    dialog.consultant_status_input.setCurrentIndex(1)

    dialog.accept()

    assert dialog.result() != QDialog.DialogCode.Accepted
    assert dialog.export_options is None
    assert "consultant ID" in dialog.error_label.text()
