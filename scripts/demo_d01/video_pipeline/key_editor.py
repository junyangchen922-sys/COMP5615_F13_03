"""Restore a selected video key into the existing skeleton/MANO editor."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLayout,
    QMessageBox,
    QPushButton,
    QTabBar,
    QVBoxLayout,
    QWidget,
)

from ..common import read, sha, write
from . import key_revisions as saved


class KeyEditor(QWidget):
    def __init__(self, editor, dialog):
        super().__init__(editor)
        self.editor, self.dialog = editor, dialog
        self.active = self.switching = False
        self.package = self.frame = self.revision = None
        self.baseline_state = None
        self.model_error = ""
        self.scene = next(
            layout
            for layout in editor.centralWidget().findChildren(QLayout)
            if layout.indexOf(editor.view) >= 0
        )
        # Keep the original native VTK skeleton widget in place on Linux/Xvfb.
        self.tabs = QTabBar(self)
        self.tabs.setObjectName("videoKeyModelTabs")
        self.tabs.addTab("MediaPipe 3D Skeleton")
        self.tabs.addTab("MANO Hand Model")
        self.tabs.setExpanding(True)
        self.tabs.setMinimumHeight(48)
        self.tabs.setStyleSheet("""
            QTabBar::tab {font-size:16px; font-weight:600; padding:12px 18px;
                background:#e5ebf3; border:1px solid #c5d2e2; margin-right:4px;}
            QTabBar::tab:selected {background:#285d8f; color:white;}
        """)
        self.scene.parentWidget().layout().insertWidget(1, self.tabs)
        self.tabs.hide()
        self.empty_model = QLabel("Select a video keyframe to preview its MANO hand model.")
        self.empty_model.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_model.setWordWrap(True)
        self.scene.insertWidget(self.scene.indexOf(editor.view), self.empty_model, 1)
        self.empty_model.hide()
        self.tabs.currentChanged.connect(self.switch_model)
        editor.centralWidget().layout().insertWidget(1, self)
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        layout.addLayout(row)
        row.addWidget(QLabel("Video key"))
        self.keys = QComboBox()
        self.keys.setObjectName("editVideoKey")
        self.keys.currentIndexChanged.connect(self.change_key)
        row.addWidget(self.keys)
        row.addWidget(QLabel("Version"))
        self.versions = QComboBox()
        self.versions.setObjectName("keyModelVersions")
        self.versions.currentIndexChanged.connect(self.change_version)
        row.addWidget(self.versions, 1)
        self.save = QPushButton("Save new version")
        self.save.setObjectName("saveKeyModelVersion")
        self.save.clicked.connect(self.save_current)
        row.addWidget(self.save)
        self.update_animation = QPushButton("Update animation…")
        self.update_animation.setObjectName("updateEditedAnimation")
        self.update_animation.clicked.connect(self.prepare_animation)
        row.addWidget(self.update_animation)
        self.back = QPushButton("Back to video")
        self.back.clicked.connect(self.return_to_video)
        row.addWidget(self.back)
        models = QHBoxLayout()
        self.note = QLabel()
        self.note.setWordWrap(True)
        models.addWidget(self.note, 1)
        layout.addLayout(models)
        self.hide()

    def dirty(self):
        s = self.editor.editor_session
        studio = self.editor.studio
        return bool(
            self.active
            and s
            and (
                s.is_dirty
                or (
                    studio.preview_directory
                    and self.baseline_state
                    and sha(studio.preview_directory / "native-state.json") != self.baseline_state
                )
            )
        )

    def resolve_unsaved(self):
        if self.switching or not self.dirty():
            return True
        choice = QMessageBox.question(
            self.editor,
            "Unsaved video key",
            "This key has unsaved changes. Save creates a new version and keeps the original.",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if choice == QMessageBox.StandardButton.Save:
            return self.save_current()
        return choice == QMessageBox.StandardButton.Discard

    def open_preview(self, preview, frame):
        return self.open_key(None, frame["source_frame"], preview=(Path(preview), frame))

    def open_key(self, package, frame, revision="latest", *, preview=None):
        if (
            self.editor.is_processing
            or self.dialog.jobs.busy
            or (self.editor.studio and self.editor.studio.jobs.busy)
        ):
            self.dialog.note.setText("Wait for the current model job before switching keys.")
            return False
        if not self.resolve_unsaved():
            return False
        try:
            from cv_experiment.processing import ComponentStatus, ProcessImageResult

            from ..studio import Studio

            if preview:
                from uuid import uuid4
                import numpy as np
                from cv_experiment.schema3 import load_sign_skeleton
                from ..view_camera import front_camera
                from .motion import validate_state

                source, source_frame = preview
                if read(source / "status.json").get("status") != "complete":
                    raise ValueError("MANO generation did not complete")
                validate_state(read(source / "native-state.json"))
                if read(source / "job.json").get("photo", {}).get("original_sha256") != source_frame["sha256"]:
                    raise ValueError("MANO preview belongs to another source frame")
                folder = self.dialog.root / "key-edits" / ("edit-" + uuid4().hex[:12])
                saved.copy_pose(source, folder)
                skeleton = load_sign_skeleton(folder / "targets")
                origin = f"Generated source frame · {source_frame['time_s']:.3f}s"
                with np.load(folder / "meshes.npz", allow_pickle=False) as mesh:
                    camera = front_camera(np.concatenate([
                        mesh[name] for name in mesh.files if name.startswith("vertices_")
                    ]))
                revision = None
            else:
                options = saved.revisions(self.dialog.root, package, frame)
                if revision == "latest":
                    revision = options[-1] if options else None
                folder, skeleton, origin = saved.workspace(self.dialog.root, package, frame, revision)
                camera = saved.key_data(package, frame)[0]["camera"]
            self.switching = True
            self.editor.select_image(folder / "photo.png")
            if self.editor.controller.state.image_path != folder / "photo.png":
                return False
            self.editor.language_input.setText(skeleton.sign_language)
            self.editor.symbol_input.setText(skeleton.symbol)
            result = ProcessImageResult(
                sample_id=folder.name,
                output_dir=folder / "targets",
                skeleton=skeleton,
                components=ComponentStatus(
                    str(skeleton.body.data_status),
                    str(skeleton.left_hand.data_status),
                    str(skeleton.right_hand.data_status),
                ),
                backend="saved-video-key",
                model_sha256={},
                elapsed_ms=0,
                completed_with_fallback=any(
                    str(part.data_status) == "default"
                    for part in (skeleton.body, skeleton.left_hand, skeleton.right_hand)
                ),
            )
            self.editor._on_success(self.editor.controller.start(), result)
            if self.editor.studio is None:
                self.editor.studio = Studio(self.editor)
            studio = self.editor.studio
            if not hasattr(self, "studio_splitter"):
                self.studio_splitter = studio.view_pane.parentWidget()
                studio.jobs.finished.connect(self.model_finished)
            if self.scene.indexOf(studio.view_pane) < 0:
                self.scene.insertWidget(self.scene.indexOf(self.editor.view), studio.view_pane, 1)
            studio.hide()
            studio.show_mesh(folder / "meshes.npz")
            studio.preview_directory = folder
            studio.import_photo = sha(folder / "photo.png")
            studio.preview_target = studio.target()
            studio.mano_resume = folder
            studio.preview_geometry_accepted = read(folder / "status.json")["geometry_accepted"]
            studio.scales = None
            studio.output_camera = camera
            write(
                folder / "job.json",
                {
                    "kind": "preview",
                    "backend": "hamer_mano",
                    "input_id": studio.target(),
                    "photo": {"original_sha256": preview[1]["sha256"] if preview else sha(folder / "photo.png")},
                },
            )
            self.package, self.frame, self.revision = (
                Path(package) if package else None,
                frame,
                Path(revision) if revision else None,
            )
            self.preview_frame = preview[1] if preview else None
            self.baseline_state = sha(folder / "native-state.json")
            self.active = True
            self.origin = origin
            self.model_error = ""
            self.keys.blockSignals(True)
            self.keys.clear()
            if package:
                for i, key in enumerate(saved.load_package(package)["keys"]):
                    self.keys.addItem(f"{i + 1} · {key['source_time_s']:.2f}s", key["frame"])
            else:
                self.keys.addItem(f"Source frame {frame} · {self.preview_frame['time_s']:.3f}s", frame)
            self.keys.setCurrentIndex(self.keys.findData(frame))
            self.keys.blockSignals(False)
            self.refresh_versions()
            self.show()
            self.tabs.show()
            self.dialog.visual.player.media.pause()
            self.dialog.hide()
            self.editor.show()
            self.editor.raise_()
            if getattr(self.editor, "panel_workspace", None):
                self.editor.panel_workspace.open_dynamic_model()
            self.tabs.setCurrentIndex(0)
            self.switch_model(0)
            self.editor._refresh_confirmation()
            self.refresh()
            return True
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.dialog.note.setText("Could not restore key: " + str(exc))
            return False
        finally:
            self.switching = False

    def refresh_versions(self):
        self.versions.blockSignals(True)
        self.versions.clear()
        self.versions.addItem(
            "Original model / illustration / video" if self.package else "Generated model snapshot", None
        )
        for number, path in enumerate(
            saved.revisions(self.dialog.root, self.package, self.frame) if self.package else [], 1
        ):
            record = saved.load_revision(path, self.package, self.frame)
            suffix = "reviewed" if record["geometry_accepted"] else "surface findings recorded"
            self.versions.addItem(f"Revision {number} · {suffix}", str(path))
        self.versions.setCurrentIndex(
            max(0, self.versions.findData(str(self.revision)) if self.revision else 0)
        )
        self.versions.blockSignals(False)

    def change_key(self, *_):
        frame = self.keys.currentData()
        if self.package and frame is not None and self.active and not self.open_key(self.package, frame):
            self.keys.blockSignals(True)
            self.keys.setCurrentIndex(self.keys.findData(self.frame))
            self.keys.blockSignals(False)

    def change_version(self, *_):
        if self.package and self.active and not self.open_key(self.package, self.frame, self.versions.currentData()):
            self.refresh_versions()

    def switch_model(self, index):
        self.empty_model.hide()
        if self.active:
            self.editor.view.setVisible(index == 0)
            self.editor.studio.view_pane.setVisible(index == 1)
            self.editor._sync_editor()
            self.editor._refresh_confirmation()
        elif getattr(self.editor, "panel_workspace", None):
            self.editor.view.setVisible(index == 0)
            self.empty_model.setVisible(index == 1)
            self.editor._sync_editor()

    def sync_model_tab(self):
        if self.active and self.tabs.currentIndex() == 1:
            self.editor.editor_panel.setEnabled(False)
            self.editor.view.set_edit_mode(False)
            self.editor.help_label.setText(
                "MANO preview · Rotate / zoom here; switch to 3D Skeleton to edit joints."
            )

    def show_mano(self):
        self.tabs.setCurrentIndex(1)
        self.editor.show()
        self.editor.raise_()

    def model_finished(self, folder, status):
        if self.active and read(Path(folder) / "job.json").get("kind") == "preview":
            self.show_mano()
            if status.get("status") != "complete":
                self.model_error = (
                    "Adjustment not accepted. Previous model retained. "
                    + status.get("message", "Review the edited targets.")
                )
                self.refresh()
            else:
                self.model_error = ""
                self.refresh()

    def refresh(self):
        if not self.active:
            return
        studio = self.editor.studio
        current = studio.preview_target == studio.target()
        busy = studio.jobs.busy or self.dialog.jobs.busy or self.editor.is_processing
        if busy:
            self.model_error = ""
        self.keys.setEnabled(not busy)
        self.versions.setEnabled(not busy and bool(self.package))
        self.save.setEnabled(not busy and current and self.editor._validation_error is None)
        self.update_animation.setEnabled(
            not busy
            and not self.dirty()
            and bool(self.revision)
            and current
        )
        geometry = (
            "Geometry checks passed"
            if studio.preview_geometry_accepted
            else "Surface findings recorded · model available"
        )
        self.note.setText(
            self.origin
            + ". "
            + (
                geometry
                if current
                else self.model_error or "Skeleton changed — update MANO before saving."
            )
            + " Viewing/saving uses 0 AI requests; old images and videos stay saved."
        )

    def save_current(self):
        try:
            studio = self.editor.studio
            if not self.active or studio.jobs.busy or studio.preview_target != studio.target():
                raise ValueError("Update MANO to match the edited skeleton before saving")
            if not self.package:
                from .motion import save_key

                save_key(self.dialog.session, self.preview_frame, studio.preview_directory)
                self.editor.editor_session.mark_saved()
                self.baseline_state = sha(studio.preview_directory / "native-state.json")
                self.note.setText("New model snapshot saved. Original model retained; 0 AI requests.")
                return True
            self.revision = saved.save_revision(
                self.dialog.root,
                self.package,
                self.frame,
                studio.preview_directory,
                self.editor.editor_session.current,
                parent_revision=self.revision,
            )
            self.editor.editor_session.mark_saved()
            self.baseline_state = sha(studio.preview_directory / "native-state.json")
            self.refresh_versions()
            self.refresh()
            self.dialog.note.setText(
                "Model revision saved; existing illustrations/video are unchanged. "
                + "Update animation to confirm extra AI usage."
            )
            self.dialog.visual.gallery_stamp = None
            self.note.setText(
                "New model version saved. Original model, illustration and video retained. "
                + "Confirm AI usage before updating the animation."
            )
            return True
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.note.setText("Version not saved: " + str(exc))
            return False

    def prepare_animation(self):
        if not self.update_animation.isEnabled():
            return
        if self.return_to_video():
            self.dialog.start("prepare-revision", revision=str(self.revision))

    def detach(self):
        if self.editor.editor_session:
            self.editor.editor_session.mark_saved()
        self.active = False
        self.hide()
        self.tabs.setVisible(bool(getattr(self.editor, "panel_workspace", None)))
        self.empty_model.hide()
        self.tabs.setCurrentIndex(0)
        studio = self.editor.studio
        self.editor.view.show()
        studio.view_pane.hide()
        if self.scene.indexOf(studio.view_pane) >= 0:
            self.scene.removeWidget(studio.view_pane)
            self.studio_splitter.insertWidget(0, studio.view_pane)
        self.editor._sync_editor()

    def return_to_video(self):
        if not self.resolve_unsaved():
            return False
        workspace = getattr(self.editor, "panel_workspace", None)
        if workspace:
            workspace.open_video()
        else:
            self.detach()
            self.dialog.show()
            self.dialog.raise_()
        return True
