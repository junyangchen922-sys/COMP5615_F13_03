"""One-request consent: exact frozen photo/references, service and configuration."""

import datetime as dt

from scripts.g01b import client
from scripts.g01b.common import canonical, digest

from .common import read, sha, write
from .generation import request_config
from .prompts import PROMPT_CHARACTER_LIMIT, base_prompt, compose_prompt, validate_prompt


def consent_record(
    source, input_id, size, additional_prompt="", *, reference_names=None, full_prompt=None,
):
    c = request_config(size)
    base = base_prompt()
    prompt = (
        compose_prompt(base, additional_prompt) if full_prompt is None
        else validate_prompt(full_prompt)
    )
    names = reference_names or ["photo.png", "shaded.png", "structure.png"]
    if names not in (
        ["photo.png", "shaded.png", "structure.png"],
        ["previous.png"], ["previous.png", "photo.png"],
    ):
        raise ValueError("Unsupported reference set")
    return {
        "input_id": input_id,
        "region": c["region"],
        "model": c["model"],
        "config_digest": digest(canonical(c)),
        "base_prompt_sha256": digest(base.encode("utf-8")),
        "additional_prompt": additional_prompt.strip(),
        "prompt_text": prompt,
        "prompt_sha256": digest(prompt.encode("utf-8")),
        "reference_hashes": {
            n: sha(source / n) for n in names
        },
        "reference_order": names,
        "checked_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "server_free_quota_only_effective": True,
        "remaining_images": 1,
        "user_confirmed": True,
        "scope": "single_explicit_payload",
        "evidence": "User confirmed upload, remaining allowance and account free-only guard",
        "account_balance_queried": False,
    }


def bind_confirmation(prepared, job):
    consent = job.get("upload_consent")
    c = read(prepared / "config.json")
    if not consent or consent.get("input_id") != job["input_id"]:
        raise ValueError("Explicit consent is required for this input version")
    if consent.get("config_digest") != digest(canonical(c)):
        raise ValueError("Generation settings changed after consent")
    if consent.get("prompt_sha256") != sha(prepared / "prompt.txt"):
        raise ValueError("Prompt changed after consent")
    from .generation import reference_order

    names = reference_order(job)
    if read(prepared / "prepared.json")["reference_order"] != names:
        raise ValueError("Reference order changed")
    if consent.get("reference_order", ["photo.png", "shaded.png", "structure.png"]) != names:
        raise ValueError("Reference order changed after consent")
    if set(consent.get("reference_hashes", {})) != set(names):
        raise ValueError("Reference set changed after consent")
    for name in names:
        if consent.get("reference_hashes", {}).get(name) != sha(prepared / name):
            raise ValueError("Reference changed after consent")
    payload = client.build_request(prepared, c)
    fingerprint = digest(canonical({"endpoint": client.ENDPOINTS[c["region"]], "payload": payload}))
    record = {**consent, "request_fingerprint": fingerprint}
    path = prepared / "upload-confirmation.json"
    write(path, record)
    return path


def confirm_upload(parent, source, input_id, size, *, full_prompt=None):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import (
        QDialog,
        QHBoxLayout,
        QLabel,
        QPlainTextEdit,
        QPushButton,
        QVBoxLayout,
    )

    # Capture before displaying. Any subsequent file/config change fails binding.
    record = consent_record(source, input_id, size, full_prompt=full_prompt)
    dialog = QDialog(parent)
    dialog.setWindowTitle("Generate one AI illustration")
    layout = QVBoxLayout(dialog)
    host = client.ENDPOINTS[record["region"]].split("/")[2]
    text = QLabel(
        f"Upload these three references to Bailian {record['region']} ({host}).\n"
        f"Model: {record['model']} • One {size.replace('*', ' × ')} image.\n"
        "Before continuing, check remaining allowance and enable Free Quota Only in your account.\n"
        "This app cannot verify your balance. No automatic retry or paid fallback."
    )
    text.setWordWrap(True)
    layout.addWidget(text)
    row = QHBoxLayout()
    layout.addLayout(row)
    for name, title in (
        ("photo.png", "Photo"),
        ("shaded.png", "3D reference"),
        ("structure.png", "Structure"),
    ):
        column = QVBoxLayout()
        row.addLayout(column)
        column.addWidget(QLabel(title))
        image = QLabel()
        image.setPixmap(
            QPixmap(str(source / name)).scaled(
                180,
                180,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        column.addWidget(image)
    layout.addWidget(QLabel("Base instructions (included automatically)"))
    base_view = QPlainTextEdit()
    base_view.setObjectName("basePrompt")
    base_view.setReadOnly(True)
    base_view.setPlainText(record["prompt_text"])
    base_view.setFixedHeight(96)
    layout.addWidget(base_view)
    layout.addWidget(QLabel("Additional instructions for this generation (optional)"))
    additional = QPlainTextEdit()
    additional.setObjectName("additionalPrompt")
    additional.setAccessibleName("Additional instructions for this generation")
    additional.setPlaceholderText(
        "For example: On the open hand, make the thumb's visible upper contour "
        "clearer while preserving its bend and overlap with the other hand."
    )
    additional.setFixedHeight(100)
    layout.addWidget(additional)
    hint = QLabel(
        "Describe the correction explicitly. The previous AI image is not uploaded. "
        "Leave blank to use the base instructions only."
    )
    hint.setWordWrap(True)
    layout.addWidget(hint)
    count = QLabel()
    count.setObjectName("promptCharacterCount")
    layout.addWidget(count)
    buttons = QHBoxLayout()
    layout.addLayout(buttons)
    cancel = QPushButton("Cancel")
    cancel.clicked.connect(dialog.reject)
    buttons.addWidget(cancel)
    accept = QPushButton("I checked allowance and free-only — Generate")
    accept.setObjectName("confirmGenerate")
    accept.clicked.connect(dialog.accept)
    buttons.addWidget(accept)
    base = record["prompt_text"]

    def update_prompt():
        try:
            text = compose_prompt(base, additional.toPlainText())
        except ValueError as exc:
            count.setText(str(exc))
            accept.setEnabled(False)
        else:
            count.setText(
                f"Combined instructions: {len(text)} / {PROMPT_CHARACTER_LIMIT} characters"
            )
            accept.setEnabled(True)

    additional.textChanged.connect(update_prompt)
    update_prompt()
    available = dialog.screen().availableGeometry()
    dialog.resize(min(780, available.width() - 48), min(780, available.height() - 64))
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    text = compose_prompt(base, additional.toPlainText())
    record.update(
        additional_prompt=additional.toPlainText().strip(),
        prompt_text=text,
        prompt_sha256=digest(text.encode("utf-8")),
    )
    return record
