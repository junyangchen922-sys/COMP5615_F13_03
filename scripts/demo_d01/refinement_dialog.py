"""Guided instructions and explicit approval for editing a previous AI illustration."""

from pathlib import Path

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from scripts.g01b import client
from scripts.g01b.common import digest

from .prompts import PROMPT_CHARACTER_LIMIT, validate_prompt
from .upload_consent import consent_record


def guided_prompt(where, part, change, notes="", include_photo=False):
    text = (
        "Edit image 1, the previous AI hand illustration. It is the primary editing target. "
        "Apply the specific correction below, keeping the already-correct parts as unchanged "
        "as possible. Preserve the gesture, hand identity, finger bends, hand layout, scale, "
        "overlap and necessary contact. Do not redesign the hands or start a new composition.\n"
    )
    if include_photo:
        text += (
            "Image 2 is the original photograph, secondary evidence for finger identity and "
            "occlusion only. Do not copy its skin texture or replace image 1's style.\n"
        )
    text += (
        f"Requested correction: {where}; part: {part}; change: {change}.\n"
        + (f"Additional detail: {notes.strip()}\n" if notes.strip() else "")
        + "Image-left and image-right describe screen position, not anatomical handedness. "
        "Draw missing boundaries only where they should be visible; stop at occlusion. "
        "Do not add hidden fingers, nails on palms, or invented contacts. Preserve elegant "
        "black contours, thinner internal cues and existing line-width variation. White "
        "background, same square canvas and margins; no text, labels, watermark, shading "
        "or decorative marks. Return the complete corrected illustration."
    )
    return validate_prompt(text)


class RefinementDialog(QDialog):
    def __init__(self, parent, source, input_id, size, has_photo):
        super().__init__(parent)
        self.source = Path(source)
        self.manual = False
        self.setWindowTitle("Refine AI illustration")
        names = ["previous.png"] + (["photo.png"] if has_photo else [])
        initial = guided_prompt("Both hands", "Thumb", "Clarify missing boundary",
                                include_photo=has_photo)
        self.record = consent_record(
            self.source, input_id, size, reference_names=names, full_prompt=initial,
        )
        self.hashes = dict(self.record["reference_hashes"])
        layout = QVBoxLayout(self)
        intro = QLabel(
            "Edit the current AI image. Choose a part and a correction; a few words are enough.\n"
            "The original remains saved. Changes outside the requested area are still possible."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)
        pictures = QHBoxLayout()
        layout.addLayout(pictures)
        for name, title in (("previous.png", "Image to modify"), ("photo.png", "Original photo")):
            if name not in names:
                continue
            column = QVBoxLayout()
            pictures.addLayout(column)
            column.addWidget(QLabel(title))
            label = QLabel()
            pixmap = QPixmap()
            pixmap.loadFromData(QByteArray((self.source / name).read_bytes()))
            label.setPixmap(pixmap.scaled(220, 170, Qt.AspectRatioMode.KeepAspectRatio,
                                          Qt.TransformationMode.SmoothTransformation))
            column.addWidget(label)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.where = QComboBox()
        self.where.setObjectName("refineWhere")
        self.where.addItems(["Image-left hand", "Image-right hand", "Both hands"])
        self.part = QComboBox()
        self.part.setObjectName("refinePart")
        self.part.setEditable(True)
        self.part.addItems(["Thumb", "Index finger", "Folded fingers", "Palm", "Contact boundary"])
        self.change = QComboBox()
        self.change.setObjectName("refineChange")
        self.change.setEditable(True)
        self.change.addItems(["Clarify missing boundary", "Improve finger separation",
                              "Remove stray line", "Clarify overlap"])
        for title, widget in (("Where", self.where), ("Part", self.part), ("Change", self.change)):
            column = QVBoxLayout()
            column.addWidget(QLabel(title))
            column.addWidget(widget)
            row.addLayout(column)
        self.notes = QLineEdit()
        self.notes.setObjectName("refineNotes")
        self.notes.setPlaceholderText("Optional detail, e.g. upper edge near the palm (Chinese OK)")
        layout.addWidget(self.notes)
        self.photo = QCheckBox("Include original photo as a secondary gesture reference")
        self.photo.setChecked(has_photo)
        self.photo.setEnabled(has_photo)
        self.has_photo = has_photo
        layout.addWidget(self.photo)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.preview_button = QPushButton("Preview full prompt")
        self.preview_button.setCheckable(True)
        controls.addWidget(self.preview_button)
        self.edit_button = QPushButton("Edit full prompt")
        self.edit_button.setObjectName("editRefinementPrompt")
        controls.addWidget(self.edit_button)
        self.prompt = QPlainTextEdit()
        self.prompt.setObjectName("refinementPrompt")
        self.prompt.setReadOnly(True)
        self.prompt.setMinimumHeight(130)
        self.prompt.setMaximumHeight(200)
        layout.addWidget(self.prompt)
        self.prompt.hide()
        self.counter = QLabel()
        layout.addWidget(self.counter)
        host = client.ENDPOINTS[self.record["region"]].split("/")[2]
        protection = QLabel(
            f"One {size.replace('*', ' x ')} image via {host}.\n"
            f"Model: {self.record['model']}. Check remaining allowance and Free Quota Only.\n"
            "No automatic retry or paid fallback. The app does not query your balance."
        )
        protection.setWordWrap(True)
        layout.addWidget(protection)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.submit = QPushButton("I checked allowance and free-only - Refine")
        self.submit.setObjectName("confirmRefinement")
        self.submit.clicked.connect(self.accept)
        buttons.addWidget(self.submit)
        for widget in (self.where, self.part, self.change):
            widget.currentTextChanged.connect(self.refresh_prompt)
        self.notes.textChanged.connect(self.refresh_prompt)
        self.photo.toggled.connect(self.refresh_prompt)
        self.prompt.textChanged.connect(self.validate)
        self.preview_button.toggled.connect(self.prompt.setVisible)
        self.edit_button.clicked.connect(self.toggle_edit)
        self.refresh_prompt()
        available = self.screen().availableGeometry()
        self.resize(min(850, available.width() - 48), min(760, available.height() - 64))

    def refresh_prompt(self, *args):
        if self.manual:
            return
        try:
            text = guided_prompt(
                self.where.currentText(), self.part.currentText(), self.change.currentText(),
                self.notes.text(), self.photo.isChecked(),
            )
        except ValueError as exc:
            self.counter.setText(str(exc))
            self.submit.setEnabled(False)
            return
        self.prompt.setPlainText(text)
        self.validate()

    def validate(self):
        try:
            text = validate_prompt(self.prompt.toPlainText())
            if not self.manual and (
                not self.part.currentText().strip() or not self.change.currentText().strip()
            ):
                raise ValueError("Specify the part and requested change")
        except ValueError as exc:
            self.counter.setText(str(exc))
            self.submit.setEnabled(False)
        else:
            self.counter.setText(f"Full prompt: {len(text)} / {PROMPT_CHARACTER_LIMIT} characters")
            self.submit.setEnabled(True)

    def toggle_edit(self):
        if self.manual and QMessageBox.question(
            self, "Return to guided instructions?",
            "Replace your edited prompt with the guided fields?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        self.manual = not self.manual
        for widget in (self.where, self.part, self.change, self.notes):
            widget.setEnabled(not self.manual)
        self.photo.setEnabled(self.has_photo and not self.manual)
        self.prompt.setReadOnly(not self.manual)
        self.preview_button.setChecked(True)
        self.edit_button.setText("Use guided fields" if self.manual else "Edit full prompt")
        if not self.manual:
            self.refresh_prompt()
        else:
            self.prompt.setFocus()

    def accepted_record(self):
        text = validate_prompt(self.prompt.toPlainText())
        names = ["previous.png"] + (["photo.png"] if self.photo.isChecked() else [])
        return {
            **self.record, "prompt_text": text, "prompt_sha256": digest(text.encode("utf-8")),
            "reference_order": names, "reference_hashes": {n: self.hashes[n] for n in names},
            "prompt_edited": self.manual,
            "guided_fields": {"where": self.where.currentText(), "part": self.part.currentText(),
                              "change": self.change.currentText(), "detail": self.notes.text()},
        }


def confirm_refinement(parent, source, input_id, size, has_photo):
    dialog = RefinementDialog(parent, source, input_id, size, has_photo)
    return dialog.accepted_record() if dialog.exec() == QDialog.DialogCode.Accepted else None
