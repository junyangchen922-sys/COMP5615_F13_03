"""Single-window image input, background inference, and skeleton inspection."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from enum import Enum
from pathlib import Path
from typing import Protocol, cast

from cv_experiment.pipeline import IMAGE_EXTENSIONS
from cv_experiment.processing import (
    ProcessImageRequest,
    ProcessImageResult,
    ProcessingError,
    ProcessingErrorCode,
    ProcessingPhase,
    ProgressEvent,
    process_one_image,
)
from cv_experiment.schema3 import SignSkeleton, Vec3
from PySide6.QtCore import QSignalBlocker, Qt, QThread, QUrl, SignalInstance, Slot
from PySide6.QtGui import QCloseEvent, QDesktopServices, QImageReader, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .asset_manifest import (
    AssetExportRequest,
    AssetExportResult,
    export_svg_asset,
)
from .controller import AppState, DemoController
from .editor_panel import JointEditorPanel
from .joint_editor import ALL_JOINTS, JointEditSession, JointRef
from .resources import ApplicationResources
from .reviewed_output import (
    ReviewedSaveRequest,
    ReviewedSaveResult,
    save_reviewed_version,
    validate_reviewed_skeleton,
)
from .svg_asset import CameraSnapshot
from .svg_preview import SvgExportDialog
from .theme import STYLE
from .widgets import ImagePreview, SkeletonView
from .worker import ImageProcessor, ProcessingWorker

IMAGE_FILTER = "Static images (*.jpg *.jpeg *.png *.bmp *.webp)"


class UnsavedChoice(str, Enum):
    SAVE = "save"
    DISCARD = "discard"
    CANCEL = "cancel"


class SkeletonViewProtocol(Protocol):
    skeleton: SignSkeleton | None

    @property
    def joint_selected(self) -> SignalInstance: ...

    @property
    def gesture_started(self) -> SignalInstance: ...

    @property
    def gesture_previewed(self) -> SignalInstance: ...

    @property
    def gesture_finished(self) -> SignalInstance: ...

    @property
    def gesture_cancelled(self) -> SignalInstance: ...

    def show_skeleton(self, skeleton: SignSkeleton) -> None: ...

    def refresh_skeleton(self, skeleton: SignSkeleton) -> None: ...

    def set_edit_mode(self, enabled: bool) -> None: ...

    def select_joint(self, ref: JointRef | None) -> None: ...

    def camera_direction(self) -> Vec3: ...

    def camera_snapshot(self) -> CameraSnapshot: ...

    def reset_camera(self) -> None: ...

    def save_png(self, path: Path) -> None: ...

    def close(self) -> bool: ...


class MainWindow(QMainWindow):
    def __init__(
        self,
        *,
        resources: ApplicationResources,
        output_root: Path,
        processor: ImageProcessor = process_one_image,
        view: SkeletonViewProtocol | None = None,
        file_chooser: Callable[[], Path | None] | None = None,
        folder_opener: Callable[[Path], object] | None = None,
        reviewed_saver: Callable[[ReviewedSaveRequest], ReviewedSaveResult] = save_reviewed_version,
        asset_exporter: Callable[[AssetExportRequest], AssetExportResult] = export_svg_asset,
        svg_dialog_factory: Callable[..., SvgExportDialog] = SvgExportDialog,
        unsaved_prompt: Callable[[], UnsavedChoice] | None = None,
    ) -> None:
        super().__init__()
        self.controller = DemoController()
        self._resources = resources
        self._output_root = Path(output_root)
        self._processor = processor
        self._file_chooser = file_chooser or self._choose_file
        self._folder_opener = folder_opener or self._open_folder
        self._reviewed_saver = reviewed_saver
        self._asset_exporter = asset_exporter
        self._svg_dialog_factory = svg_dialog_factory
        self._unsaved_prompt = unsaved_prompt or self._prompt_unsaved
        self._unsaved_dialog: QMessageBox | None = None
        self._thread: QThread | None = None
        self._worker: ProcessingWorker | None = None
        self._closing = False
        self.editor_session: JointEditSession | None = None
        self._editor_source_dir: Path | None = None
        self._asset_source_dir: Path | None = None
        self._gesture_start: JointEditSession | None = None
        self._validation_error: str | None = None
        self._edit_error = ""
        # PySide's stubs expose class-level Signal descriptors when checking
        # protocols, although QWidget instances expose bound SignalInstances.
        self.view = view if view is not None else cast(SkeletonViewProtocol, SkeletonView())
        self.setWindowTitle("Fingerspelling Asset Generator")
        self.resize(1220, 820)
        self.setMinimumSize(1040, 740)
        self._build_ui()
        self._sync()

    @property
    def is_processing(self) -> bool:
        return self._thread is not None

    def _build_workflow(self) -> QFrame:
        workflow = QFrame()
        workflow.setObjectName("workflowBar")
        layout = QHBoxLayout(workflow)
        layout.setContentsMargins(18, 10, 18, 10)
        layout.setSpacing(10)
        self.workflow_steps: list[tuple[QLabel, QLabel]] = []
        self.workflow_connectors: list[QFrame] = []
        for index, title in enumerate(("Import & label", "Detect & edit", "Preview & export")):
            step = QHBoxLayout()
            step.setSpacing(8)
            number = QLabel(str(index + 1))
            number.setObjectName("workflowNumber")
            number.setFixedSize(28, 28)
            number.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label = QLabel(title)
            label.setObjectName("workflowTitle")
            step.addWidget(number)
            step.addWidget(label)
            layout.addLayout(step)
            self.workflow_steps.append((number, label))
            if index < 2:
                connector = QFrame()
                connector.setObjectName("workflowConnector")
                connector.setFixedHeight(2)
                layout.addWidget(connector, 1)
                self.workflow_connectors.append(connector)
        return workflow

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("appCanvas")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(24, 18, 24, 18)
        outer.setSpacing(12)
        eyebrow = QLabel("SCHEMA 3.0 · ASSET WORKSPACE")
        eyebrow.setObjectName("eyebrow")
        outer.addWidget(eyebrow)
        title = QLabel("Fingerspelling Asset Generator")
        title.setObjectName("heading")
        outer.addWidget(title)
        subtitle = QLabel("Turn a labelled photo into a Schema 3.0 skeleton")
        subtitle.setObjectName("subtitle")
        outer.addWidget(subtitle)
        outer.addWidget(self._build_workflow())

        splitter = QSplitter()
        splitter.setHandleWidth(14)
        inputs = QFrame()
        inputs.setObjectName("inputPanel")
        left = QVBoxLayout(inputs)
        left.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        left.setContentsMargins(18, 18, 18, 18)
        left.setSpacing(12)
        left.addLayout(_section_heading(
            "01", "Import & label", "Choose one photo and describe its sign."
        ))
        self.choose_button = QPushButton("Choose image")
        left.addWidget(self.choose_button)
        self.image_path_label = QLabel("No image selected")
        self.image_path_label.setWordWrap(True)
        self.image_path_label.setObjectName("sectionDescription")
        left.addWidget(self.image_path_label)
        self.preview = ImagePreview()
        left.addWidget(self.preview, 1)
        form = QFormLayout()
        self.language_input = QLineEdit()
        self.language_input.setPlaceholderText("Enter sign language, e.g. BSL")
        self.symbol_input = QLineEdit()
        self.symbol_input.setPlaceholderText("Enter symbol, e.g. B")
        label_field_width = max(
            field.fontMetrics().horizontalAdvance(field.placeholderText())
            for field in (self.language_input, self.symbol_input)
        ) + 40
        for field in (self.language_input, self.symbol_input):
            field.setMinimumWidth(label_field_width)
        form.addRow("Sign Language", self.language_input)
        form.addRow("Symbol", self.symbol_input)
        left.addLayout(form)
        hint = QLabel("Enter the label for this photo. The app does not classify the letter.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        left.addWidget(hint)
        self.generate_button = QPushButton("Generate 3D Skeleton")
        self.generate_button.setObjectName("primaryButton")
        self.output_button = QPushButton("Open Output Folder")
        left.addWidget(self.generate_button)
        left.addWidget(self.output_button)
        input_scroll = QScrollArea()
        input_scroll.setObjectName("inputScroll")
        input_scroll.setWidgetResizable(True)
        input_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        input_scroll.setMinimumWidth(max(400, inputs.minimumSizeHint().width() + 24))
        input_scroll.setWidget(inputs)
        splitter.addWidget(input_scroll)

        display = QFrame()
        display.setObjectName("displayPanel")
        right = QVBoxLayout(display)
        right.setContentsMargins(18, 18, 18, 18)
        right.setSpacing(10)
        toolbar = _section_heading(
            "02", "Detect & edit", "Inspect the result, then refine joints if needed."
        )
        self.reset_button = QPushButton("Reset view")
        self.reset_button.setObjectName("quietButton")
        toolbar.addWidget(self.reset_button)
        right.addLayout(toolbar)
        scene = QHBoxLayout()
        scene.setSpacing(12)
        scene.addWidget(cast(QWidget, self.view), 1)
        self.editor_panel = JointEditorPanel()
        editor_scroll = QScrollArea()
        editor_scroll.setObjectName("editorScroll")
        editor_scroll.setWidgetResizable(True)
        editor_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        editor_scroll.setFixedWidth(320)
        editor_scroll.setWidget(self.editor_panel)
        scene.addWidget(editor_scroll)
        right.addLayout(scene, 1)
        self.scene_label = QLabel("No skeleton generated yet")
        right.addWidget(self.scene_label)
        self.result_summary = QFrame()
        self.result_summary.setObjectName("resultSummary")
        summary_layout = QVBoxLayout(self.result_summary)
        summary_layout.setContentsMargins(10, 9, 10, 9)
        summary_layout.setSpacing(7)
        summary_heading = QLabel("Detection status")
        summary_heading.setObjectName("sectionDescription")
        summary_layout.addWidget(summary_heading)
        component_row = QHBoxLayout()
        component_row.setSpacing(7)
        self.component_status_labels: dict[str, QLabel] = {}
        for key, label in (
            ("body", "Body —"),
            ("left_hand", "Left hand —"),
            ("right_hand", "Right hand —"),
        ):
            chip = QLabel(label)
            chip.setObjectName("componentChip")
            chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
            component_row.addWidget(chip, 1)
            self.component_status_labels[key] = chip
        summary_layout.addLayout(component_row)
        self.provenance_label = QLabel("Body: —    Left Hand: —    Right Hand: —")
        self.provenance_label.setWordWrap(True)
        self.provenance_label.hide()
        summary_layout.addWidget(self.provenance_label)
        right.addWidget(self.result_summary)
        self.help_label = help_label = QLabel()
        help_label.setWordWrap(True)
        help_label.setObjectName("muted")
        right.addWidget(help_label)

        self.final_action_panel = QFrame()
        self.final_action_panel.setObjectName("finalActionPanel")
        final_layout = QHBoxLayout(self.final_action_panel)
        final_layout.setContentsMargins(12, 10, 12, 10)
        final_layout.setSpacing(10)
        final_layout.addWidget(_section_badge("03"))
        final_copy = QVBoxLayout()
        final_copy.setSpacing(2)
        final_title = QLabel("Preview & export")
        final_title.setObjectName("sectionTitle")
        self.final_action_description = QLabel(
            "Confirm the reviewed skeleton before creating the final preview."
        )
        self.final_action_description.setObjectName("sectionDescription")
        self.final_action_description.setWordWrap(True)
        final_copy.addWidget(final_title)
        final_copy.addWidget(self.final_action_description)
        final_layout.addLayout(final_copy, 1)
        self.final_actions_layout = QHBoxLayout()
        self.final_actions_layout.setSpacing(8)
        self.preview_svg_button = QPushButton("Preview SVG")
        self.export_svg_button = QPushButton("Export SVG")
        self.final_actions_layout.addWidget(self.preview_svg_button)
        self.final_actions_layout.addWidget(self.export_svg_button)
        final_layout.addLayout(self.final_actions_layout)
        right.addWidget(self.final_action_panel)
        splitter.addWidget(display)
        splitter.setChildrenCollapsible(False)
        splitter.setSizes([input_scroll.minimumWidth(), 850])
        splitter.setStretchFactor(1, 1)
        outer.addWidget(splitter, 1)
        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumHeight(5)
        self.progress_bar.setTextVisible(False)
        outer.addWidget(self.progress_bar)
        self.status_panel = QFrame()
        self.status_panel.setObjectName("statusPanel")
        status_row = QHBoxLayout(self.status_panel)
        status_row.setContentsMargins(12, 9, 12, 9)
        status_row.setSpacing(8)
        self.status_icon = QLabel("i")
        self.status_icon.setObjectName("statusIcon")
        self.status_icon.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        status_row.addWidget(self.status_icon)
        status_copy = QVBoxLayout()
        status_copy.setSpacing(3)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.error_label = QLabel()
        self.error_label.setObjectName("errorLabel")
        self.error_label.setWordWrap(True)
        self.output_label = QLabel()
        self.output_label.setObjectName("outputPath")
        self.output_label.setWordWrap(True)
        status_copy.addWidget(self.status_label)
        status_copy.addWidget(self.error_label)
        status_copy.addWidget(self.output_label)
        status_row.addLayout(status_copy, 1)
        outer.addWidget(self.status_panel)
        self.setCentralWidget(root)
        self.setStyleSheet(STYLE)
        self.choose_button.clicked.connect(self._choose_clicked)
        self.generate_button.clicked.connect(self.generate)
        self.output_button.clicked.connect(self.open_output)
        self.reset_button.clicked.connect(self.reset_camera)
        self.preview_svg_button.clicked.connect(self.preview_svg)
        self.export_svg_button.clicked.connect(self.export_svg)
        self.language_input.textChanged.connect(self._language_changed)
        self.symbol_input.textChanged.connect(self._symbol_changed)
        panel = self.editor_panel
        panel.edit_mode_changed.connect(self._edit_mode_changed)
        panel.joint_selected.connect(self._select_joint)
        panel.target_changed.connect(self._target_changed)
        panel.depth_changed.connect(self._depth_changed)
        panel.undo_requested.connect(lambda: self._apply_edit(lambda session: session.undo()))
        panel.reset_requested.connect(lambda: self._apply_edit(lambda session: session.reset()))
        panel.swap_requested.connect(lambda: self._apply_edit(lambda session: session.swap_hands()))
        panel.save_requested.connect(self.save_reviewed)
        self.view.joint_selected.connect(self._select_joint)
        self.view.gesture_started.connect(self._gesture_started)
        self.view.gesture_previewed.connect(self._gesture_previewed)
        self.view.gesture_finished.connect(self._gesture_finished)
        self.view.gesture_cancelled.connect(self._gesture_cancelled)

    @Slot()
    def _choose_clicked(self) -> None:
        self.select_image(self._file_chooser())

    def _choose_file(self) -> Path | None:
        selected, _filter = QFileDialog.getOpenFileName(self, "Choose a photo", "", IMAGE_FILTER)
        return Path(selected) if selected else None

    def select_image(self, path: Path | None) -> None:
        if path is None or self.is_processing:
            return
        path = Path(path)
        if not path.is_file() or path.suffix.lower() not in IMAGE_EXTENSIONS:
            self.error_label.setText("Choose a supported image file (JPG, PNG, BMP or WebP).")
            self.error_label.show()
            return
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            self.error_label.setText(
                f"The image could not be opened: {path}\n{reader.errorString()}"
            )
            self.error_label.show()
            return
        if not self._resolve_unsaved_changes():
            return
        self._clear_editor()
        self.controller.select_image(path)
        self.preview.show_image(QPixmap.fromImage(image))
        self.image_path_label.setText(path.name)
        self.image_path_label.setToolTip(str(path))
        self._sync()

    @Slot(str)
    def _language_changed(self, value: str) -> None:
        self.controller.set_sign_language(value)
        self._sync()

    @Slot(str)
    def _symbol_changed(self, value: str) -> None:
        self.controller.set_symbol(value)
        self._sync()

    @Slot()
    def generate(self) -> None:
        if self.is_processing or self._closing or not self.controller.state.can_generate:
            return
        if not self._resolve_unsaved_changes():
            return
        self._clear_editor()
        state = self.controller.state
        assert state.image_path is not None
        request = ProcessImageRequest(
            state.image_path, state.sign_language, state.symbol, self._output_root,
            self._resources.hand_model, self._resources.pose_model,
        )
        run_id = self.controller.start()
        self._thread = QThread(self)
        self._worker = ProcessingWorker(run_id, request, self._processor)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.succeeded.connect(self._on_success)
        self._worker.failed.connect(self._on_failure)
        self._worker.finished.connect(self._thread.quit)
        self._worker.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._thread_finished)
        self._thread.finished.connect(self._thread.deleteLater)
        self._sync()
        self._thread.start()

    @Slot(int, object)
    def _on_progress(self, run_id: int, event: ProgressEvent) -> None:
        if not self._closing:
            self.controller.report_progress(run_id, event)
            self._sync()

    @Slot(int, object)
    def _on_success(self, run_id: int, result: ProcessImageResult) -> None:
        if self._closing or self.controller.state.active_run_id != run_id:
            return
        session = JointEditSession(result.skeleton)
        session.select(ALL_JOINTS[0])
        try:
            self.view.show_skeleton(result.skeleton)
            self.view.select_joint(session.selected)
        except Exception as error:
            self._on_failure(run_id, ProcessingError(
                ProcessingErrorCode.RENDERING_FAILED, ProcessingPhase.RENDERING_RESULT,
                f"The sample was saved but 3D rendering failed: {error}", result.output_dir,
                error,
            ))
            return
        self.controller.succeed(run_id, result)
        self.editor_session = session
        self._editor_source_dir = result.output_dir
        self._edit_error = ""
        self._validate_editor()
        self._sync()

    @Slot(int, object)
    def _on_failure(self, run_id: int, error: ProcessingError) -> None:
        if not self._closing:
            self.controller.fail(run_id, error)
            self._sync()

    @Slot()
    def _thread_finished(self) -> None:
        self._worker = None
        self._thread = None
        if self._closing:
            self.close()
        else:
            self._sync()

    def _sync(self) -> None:
        state = self.controller.state
        busy = self.is_processing or self._closing
        self.choose_button.setEnabled(not busy)
        self.choose_button.setText(
            "Replace image" if state.image_path is not None else "Choose image"
        )
        self.language_input.setEnabled(not busy)
        self.symbol_input.setEnabled(not busy)
        self.generate_button.setEnabled(state.can_generate and not busy)
        missing = []
        if state.image_path is None:
            missing.append("an image")
        if not state.sign_language:
            missing.append("a sign language")
        if not state.symbol:
            missing.append("a symbol")
        self.generate_button.setToolTip(
            "Add " + ", ".join(missing) + " to continue." if missing else "Detect the skeleton"
        )
        self.output_button.setEnabled(state.can_open_output and not busy)
        self.reset_button.setEnabled(self.view.skeleton is not None and not self._closing)
        self.progress_bar.setRange(0, 0 if self.is_processing else 1)
        self.progress_bar.setValue(1 if state.state is AppState.SUCCEEDED else 0)
        self.progress_bar.setVisible(self.is_processing)
        self.status_label.setText(state.status_text)
        self.error_label.setText(self._edit_error or (str(state.error) if state.error else ""))
        self.error_label.setVisible(bool(self.error_label.text()))
        self.output_label.setText(
            f"Saved to: {state.current_output_dir}" if state.current_output_dir else ""
        )
        self.output_label.setToolTip(
            str(state.current_output_dir) if state.current_output_dir else ""
        )
        self.output_label.setVisible(bool(self.output_label.text()))
        if self.error_label.text() or state.state is AppState.FAILED:
            status_tone, status_icon = "danger", "×"
        elif state.result is not None and state.result.completed_with_fallback:
            status_tone, status_icon = "warning", "!"
        elif state.state is AppState.SUCCEEDED:
            status_tone, status_icon = "success", "✓"
        elif state.state in (AppState.INPUT_READY, AppState.RUNNING):
            status_tone, status_icon = "info", "i"
        else:
            status_tone, status_icon = "neutral", "i"
        _set_style_property(self.status_panel, "tone", status_tone)
        _set_style_property(self.status_icon, "tone", status_tone)
        self.status_icon.setText(status_icon)
        if state.result is not None:
            components = state.result.components
            self.provenance_label.setText(
                f"Body: {components.body}    Left Hand: {components.left_hand}    "
                f"Right Hand: {components.right_hand}"
            )
            self._set_component_status("body", "Body", components.body)
            self._set_component_status("left_hand", "Left hand", components.left_hand)
            self._set_component_status("right_hand", "Right hand", components.right_hand)
            self.scene_label.setText(
                f"{state.result.skeleton.sign_language} · {state.result.skeleton.symbol}"
                f"  |  50 landmarks  |  {state.result.elapsed_ms / 1000:.2f} s"
            )
        else:
            self.provenance_label.setText("Body: —    Left Hand: —    Right Hand: —")
            for key, title in (
                ("body", "Body"),
                ("left_hand", "Left hand"),
                ("right_hand", "Right hand"),
            ):
                self._set_component_status(key, title, None)
            self.scene_label.setText(
                "Previous result · awaiting a new successful generation"
                if self.view.skeleton is not None else "No skeleton generated yet"
            )
        self._sync_editor()
        self._sync_workflow()

    def _set_component_status(self, key: str, title: str, value: str | None) -> None:
        label = self.component_status_labels[key]
        normalized = (value or "").strip().lower()
        if normalized == "detected":
            tone, marker, detail = "success", "✓", "Detected"
        elif normalized in {"default", "fallback", "estimated"}:
            tone, marker, detail = "warning", "!", "Fallback estimate"
        elif normalized in {"failed", "missing", "error"}:
            tone, marker, detail = "danger", "×", normalized.title()
        else:
            tone, marker, detail = "neutral", "", "Not available"
        label.setText(f"{marker} {title} · {detail}".strip())
        label.setAccessibleName(f"{title}: {detail}")
        _set_style_property(label, "tone", tone)

    def _sync_workflow(self) -> None:
        state = self.controller.state
        if (
            state.result is not None
            and self.editor_session is not None
            and self._validation_error is None
        ):
            current = 3
        elif state.can_generate or state.state in (AppState.RUNNING, AppState.FAILED):
            current = 2
        else:
            current = 1
        for index, (number, title) in enumerate(self.workflow_steps, start=1):
            stage = "complete" if index < current else "current" if index == current else "upcoming"
            _set_style_property(number, "stage", stage)
            _set_style_property(title, "stage", stage)
        for index, connector in enumerate(self.workflow_connectors, start=1):
            _set_style_property(
                connector, "stage", "complete" if index < current else "upcoming"
            )

    def _sync_editor(self) -> None:
        panel, session = self.editor_panel, self.editor_session
        active_session = session if self.controller.state.result is not None else None
        panel.show_session(active_session, self._validation_error)
        available = (
            active_session is not None
            and not self.is_processing
            and not self._closing
        )
        panel.setEnabled(available)
        editing = available and panel.edit_toggle.isChecked()
        for control in (panel.x_input, panel.y_input, panel.z_input, panel.depth_slider):
            control.setEnabled(editing and session is not None and session.selected is not None)
        for button in panel.coordinate_buttons:
            button.setEnabled(editing and session is not None and session.selected is not None)
        panel.undo_button.setEnabled(editing and session is not None and session.can_undo)
        panel.reset_button.setEnabled(editing)
        panel.swap_button.setEnabled(editing)
        panel.save_button.setEnabled(
            available and self._validation_error is None and self._gesture_start is None
        )
        preview_available = (
            available and self._validation_error is None and self._gesture_start is None
        )
        self.preview_svg_button.setEnabled(preview_available)
        self.export_svg_button.setEnabled(
            preview_available
            and self._asset_source_dir is not None
            and session is not None
            and not session.is_dirty
        )
        self.view.set_edit_mode(editing)
        self.help_label.setText(
            "Edit joints · Left-drag a joint · Right-drag to rotate · Esc to cancel"
            if editing else "Browse · Drag to rotate · Scroll to zoom · Reset Camera to restore"
        )

    def _clear_editor(self) -> None:
        self._gesture_start = None
        self.editor_session = None
        self._editor_source_dir = None
        self._asset_source_dir = None
        self._validation_error = None
        self._edit_error = ""
        self.view.set_edit_mode(False)
        self.view.select_joint(None)
        self._sync_editor()

    def _validate_editor(self) -> None:
        error = validate_reviewed_skeleton(self.editor_session.current) if (
            self.editor_session is not None
        ) else None
        self._validation_error = str(error) if error is not None else None

    def _can_edit(self) -> bool:
        return (
            self.editor_session is not None and self.editor_panel.edit_toggle.isChecked()
            and not self.is_processing and not self._closing
        )

    def _apply_edit(self, action: Callable[[JointEditSession], None]) -> bool:
        """Commit one intent only after the corresponding scene can be displayed."""
        if not self._can_edit():
            return False
        assert self.editor_session is not None
        previous = self._gesture_start or self.editor_session
        candidate = deepcopy(self.editor_session)
        try:
            action(candidate)
            self.view.refresh_skeleton(candidate.current)
            self.view.select_joint(candidate.selected)
        except Exception as error:
            self.editor_session = previous
            self._gesture_start = None
            self.view.set_edit_mode(False)
            self._edit_error = f"Could not update joints: {error}"
            try:
                self.view.refresh_skeleton(previous.current)
                self.view.select_joint(previous.selected)
            except Exception as restore_error:
                self._edit_error += f"; could not restore the scene: {restore_error}"
            self._validate_editor()
            self._sync()
            return False
        self.editor_session = candidate
        self._edit_error = ""
        self._validate_editor()
        with QSignalBlocker(self.editor_panel.depth_slider):
            self.editor_panel.depth_slider.setValue(0)
        self._sync()
        return True

    @Slot(bool)
    def _edit_mode_changed(self, enabled: bool) -> None:
        if not enabled:
            self._gesture_cancelled()
        self._sync_editor()

    @Slot(object)
    def _select_joint(self, ref: JointRef) -> None:
        if self.editor_session is None or self.is_processing or self._closing:
            return
        candidate = deepcopy(self.editor_session)
        try:
            candidate.select(ref)
            self.view.select_joint(ref)
        except Exception as error:
            self._edit_error = f"Could not select joint: {error}"
            try:
                self.view.select_joint(self.editor_session.selected)
            except Exception as restore_error:
                self._edit_error += f"; could not restore the highlight: {restore_error}"
        else:
            self.editor_session = candidate
            self._edit_error = ""
        self._sync()

    def _move_selected_to(self, target: Vec3) -> None:
        session = self.editor_session
        if session is not None and session.selected is not None:
            self._target_changed(session.selected, target)

    @Slot(object, object)
    def _target_changed(self, ref: JointRef, target: Vec3) -> None:
        self._apply_edit(lambda session: session.move_to(ref, target))

    @Slot(object, float)
    def _depth_changed(self, ref: JointRef, distance: float) -> None:
        def move(session: JointEditSession) -> None:
            direction = self.view.camera_direction()
            session.move_by(ref, Vec3(
                direction.x * distance, direction.y * distance, direction.z * distance
            ))
        self._apply_edit(move)

    @Slot(object)
    def _gesture_started(self, ref: JointRef) -> None:
        if self._can_edit() and self.editor_session is not None:
            self._gesture_start = deepcopy(self.editor_session)
            self._apply_edit(lambda session: session.begin_gesture(ref))

    @Slot(object)
    def _gesture_previewed(self, delta: Vec3) -> None:
        if self._gesture_start is not None:
            self._apply_edit(lambda session: session.preview_gesture(delta))

    @Slot()
    def _gesture_finished(self) -> None:
        if self._gesture_start is not None:
            self._apply_edit(lambda session: session.commit_gesture())
            self._gesture_start = None
            self._sync_editor()

    @Slot()
    def _gesture_cancelled(self) -> None:
        if self._gesture_start is not None:
            # Cancellation is also needed after switching back to Browse.
            with QSignalBlocker(self.editor_panel.edit_toggle):
                checked = self.editor_panel.edit_toggle.isChecked()
                self.editor_panel.edit_toggle.setChecked(True)
                self._apply_edit(lambda session: session.cancel_gesture())
                if not checked:
                    self.editor_panel.browse_toggle.setChecked(True)
            self._gesture_start = None
            self._sync_editor()

    @Slot()
    def open_output(self) -> None:
        output_dir = self.controller.state.current_output_dir
        if output_dir is None or not self.controller.state.can_open_output:
            return
        try:
            opened = self._folder_opener(output_dir)
            if opened is False:
                raise OSError("Windows did not open the folder")
        except Exception as error:
            self.error_label.setText(f"Could not open output folder: {output_dir}\n{error}")
            self.error_label.show()

    @Slot()
    def save_reviewed(self) -> bool:
        session = self.editor_session
        if (
            session is None or self._editor_source_dir is None
            or self.is_processing or self._closing or self._gesture_start is not None
        ):
            return False
        self._validate_editor()
        if self._validation_error is not None:
            self._sync_editor()
            return False
        saved: ReviewedSaveResult | None = None
        try:
            saved = self._reviewed_saver(ReviewedSaveRequest(
                self._editor_source_dir, session.current, session.edit_count
            ))
            self.view.refresh_skeleton(saved.skeleton)
            self.view.select_joint(session.selected)
        except Exception as error:
            self._edit_error = f"Could not save reviewed version: {error}"
            if saved is not None:
                self._edit_error += f"\nReviewed files were saved to: {saved.output_dir}"
                try:
                    self.view.refresh_skeleton(session.current)
                    self.view.select_joint(session.selected)
                except Exception as restore_error:
                    self._edit_error += f"; could not restore the scene: {restore_error}"
            self._sync()
            return False
        session.mark_saved()
        self._asset_source_dir = saved.output_dir
        self._edit_error = ""
        self.controller.set_current_output(saved.output_dir)
        self._sync()
        return True

    def _resolve_unsaved_changes(self) -> bool:
        # Closing or invoking a transition directly can precede Qt's normal
        # focus-out commit. Finish that edit before inspecting the session.
        panel = self.editor_panel
        for control in (panel.x_input, panel.y_input, panel.z_input):
            if control.hasFocus():
                control.interpretText()
                control.clearFocus()
                break
        session = self.editor_session
        if session is None or not session.is_dirty:
            return True
        choice = self._unsaved_prompt()
        if choice is UnsavedChoice.SAVE:
            return self.save_reviewed()
        return choice is UnsavedChoice.DISCARD

    def _prompt_unsaved(self) -> UnsavedChoice:
        if self._unsaved_dialog is None:
            dialog = QMessageBox(self)
            dialog.setWindowTitle("Unsaved joint changes")
            dialog.setText("Save your joint changes before continuing?")
            dialog.setIcon(QMessageBox.Icon.Question)
            dialog.setStandardButtons(
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel
            )
            dialog.setDefaultButton(QMessageBox.StandardButton.Save)
            dialog.setEscapeButton(QMessageBox.StandardButton.Cancel)
            self._unsaved_dialog = dialog
        choice = self._unsaved_dialog.exec()
        return {
            QMessageBox.StandardButton.Save: UnsavedChoice.SAVE,
            QMessageBox.StandardButton.Discard: UnsavedChoice.DISCARD,
        }.get(QMessageBox.StandardButton(choice), UnsavedChoice.CANCEL)

    @staticmethod
    def _open_folder(path: Path) -> bool:
        return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    @Slot()
    def reset_camera(self) -> None:
        try:
            self.view.reset_camera()
        except Exception as error:
            self.error_label.setText(f"Could not reset the camera: {error}")
            self.error_label.show()

    @Slot()
    def preview_svg(self) -> bool:
        session = self.editor_session
        if session is None or self.is_processing or self._closing:
            return False
        try:
            camera = self.view.camera_snapshot()
            dialog = self._svg_dialog_factory(
                session.current, camera, allow_export=False, parent=self
            )
            dialog.exec()
        except Exception as error:
            self._edit_error = f'Could not preview SVG: {error}'
            self._sync()
            return False
        self._edit_error = ''
        self._sync()
        return True

    @Slot()
    def export_svg(self) -> bool:
        session = self.editor_session
        source = self._asset_source_dir
        if (
            session is None
            or source is None
            or session.is_dirty
            or self.is_processing
            or self._closing
            or self._gesture_start is not None
        ):
            return False
        try:
            camera = self.view.camera_snapshot()
            dialog = self._svg_dialog_factory(
                session.current, camera, allow_export=True, parent=self
            )
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return False
            options = dialog.export_options
            if options is None:
                return False
            result = self._asset_exporter(
                AssetExportRequest(source, session.current, camera, options)
            )
        except Exception as error:
            self._edit_error = f'Could not export SVG: {error}'
            self._sync()
            return False
        self._edit_error = ''
        self._sync()
        self.status_label.setText(f'SVG saved to: {result.svg_path}')
        self.output_label.setText(f'Manifest: {result.manifest_path}')
        return True

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.is_processing:
            self._closing = True
            self._sync()
            self.status_label.setText("Finishing the current task before closing...")
            event.ignore()
            return
        if not self._closing and not self._resolve_unsaved_changes():
            event.ignore()
            return
        self.view.close()
        event.accept()


def _section_badge(step: str) -> QLabel:
    badge = QLabel(step)
    badge.setObjectName("sectionBadge")
    badge.setFixedSize(34, 32)
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return badge


def _section_heading(step: str, title: str, description: str) -> QHBoxLayout:
    layout = QHBoxLayout()
    layout.setSpacing(10)
    layout.addWidget(_section_badge(step), 0, Qt.AlignmentFlag.AlignTop)
    copy = QVBoxLayout()
    copy.setSpacing(1)
    heading = QLabel(title)
    heading.setObjectName("sectionTitle")
    detail = QLabel(description)
    detail.setObjectName("sectionDescription")
    detail.setWordWrap(True)
    copy.addWidget(heading)
    copy.addWidget(detail)
    layout.addLayout(copy, 1)
    return layout


def _set_style_property(widget: QWidget, name: str, value: str) -> None:
    if widget.property(name) == value:
        return
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()
