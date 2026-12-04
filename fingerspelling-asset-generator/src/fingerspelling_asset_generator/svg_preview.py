"""Qt preview and metadata form for one static SVG export."""

from __future__ import annotations

from cv_experiment.schema3 import SignSkeleton
from PySide6.QtCore import QByteArray
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from .asset_manifest import AssetExportOptions
from .hand_asset import discover_rigged_hand_asset
from .line_art_renderer import project_mesh_line_art, render_line_art_svg
from .mesh_deform import linear_blend_skin
from .pose_retarget import retarget_pose
from .svg_asset import CameraSnapshot, SvgRenderOptions


class SvgExportDialog(QDialog):
    """Show the normalized result and collect auditable export fields."""

    def __init__(
        self,
        skeleton: SignSkeleton,
        camera: CameraSnapshot,
        *,
        allow_export: bool,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._skeleton = skeleton
        self._camera = camera
        asset = discover_rigged_hand_asset()
        pose = retarget_pose(asset, skeleton)
        self._projected = project_mesh_line_art(
            skeleton,
            camera,
            linear_blend_skin(asset.left_mesh, pose.bone_transforms),
            linear_blend_skin(asset.right_mesh, pose.bone_transforms),
        )
        self._options: AssetExportOptions | None = None
        self.setWindowTitle("Export SVG" if allow_export else "Preview SVG")
        self.resize(620, 720)

        layout = QVBoxLayout(self)
        self.preview = QSvgWidget()
        self.preview.setMinimumSize(420, 420)
        layout.addWidget(self.preview, 1)
        self.layout_status = QLabel()
        self.layout_status.setWordWrap(True)
        layout.addWidget(self.layout_status)

        form = QFormLayout()
        self.hand_input = QComboBox()
        hand_choices = (
            ("Both hands", "both"),
            ("Left hand", "left"),
            ("Right hand", "right"),
        )
        for label, value in hand_choices:
            self.hand_input.addItem(label, value)
        self.variant_input = QLineEdit()
        self.variant_input.setPlaceholderText("Optional lowercase slug, e.g. view-002")
        self.licence_input = QLineEdit("NOASSERTION")
        self.consultant_status_input = QComboBox()
        for value in ("pending", "approved", "rejected"):
            self.consultant_status_input.addItem(value.title(), value)
        self.consultant_id_input = QLineEdit()
        self.consultant_id_input.setPlaceholderText("Required when approved")
        self.pipeline_version_input = QLineEdit("0.1.0")
        self.pose_dataset_version_input = QLineEdit("unspecified")
        form.addRow("Hand", self.hand_input)
        form.addRow("Variant", self.variant_input)
        form.addRow("Licence / SPDX", self.licence_input)
        form.addRow("Consultant status", self.consultant_status_input)
        form.addRow("Consultant ID", self.consultant_id_input)
        form.addRow("Pipeline version", self.pipeline_version_input)
        form.addRow("Pose dataset version", self.pose_dataset_version_input)
        layout.addLayout(form)
        self.error_label = QLabel()
        self.error_label.setObjectName("errorLabel")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        if allow_export:
            buttons = QDialogButtonBox(
                QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
            )
            buttons.button(QDialogButtonBox.StandardButton.Save).setText("Export SVG")
            buttons.accepted.connect(self.accept)
            buttons.rejected.connect(self.reject)
        else:
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
            buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.hand_input.currentIndexChanged.connect(self._refresh_preview)
        self._refresh_preview()

    @property
    def export_options(self) -> AssetExportOptions | None:
        return self._options

    def _refresh_preview(self) -> None:
        hand = self.hand_input.currentData()
        svg = render_line_art_svg(
            self._projected,
            SvgRenderOptions(
                asset_id="preview",
                title=f"{self._skeleton.sign_language} letter {self._skeleton.symbol}",
                description="Normalized static hand line-art preview.",
                hand=hand,
            ),
        )
        self.preview.load(QByteArray(svg.encode("utf-8")))
        clipped = (
            self._projected.clipped["left"] or self._projected.clipped["right"]
            if hand == "both"
            else self._projected.clipped[hand]
        )
        if clipped:
            self.layout_status.setText(
                "The current two-hand view crosses the 32-unit safe area. "
                "Choose a different camera angle or export one hand only."
            )
        else:
            self.layout_status.setText(
                "512 × 512 viewBox · shoulder-width normalization · orthographic projection"
            )

    def accept(self) -> None:
        try:
            variant = self.variant_input.text().strip() or None
            consultant_id = self.consultant_id_input.text().strip() or None
            self._options = AssetExportOptions(
                hand=self.hand_input.currentData(),
                variant=variant,
                licence=self.licence_input.text().strip(),
                consultant_status=self.consultant_status_input.currentData(),
                consultant_id=consultant_id,
                pipeline_version=self.pipeline_version_input.text().strip(),
                pose_dataset_version=self.pose_dataset_version_input.text().strip(),
            )
        except ValueError as error:
            self._options = None
            self.error_label.setText(str(error))
            return
        self.error_label.clear()
        super().accept()
