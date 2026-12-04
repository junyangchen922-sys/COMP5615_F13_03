"""Refine one saved AI PNG through the existing worker; never rebuild a 3D pose."""

import shutil
from pathlib import Path
from uuid import uuid4

from . import revisions
from .common import fingerprint, new_job, sha, write


def refresh_actions(studio):
    key = fingerprint({"records": studio.records, "photo": studio.photo_identity()})
    if key != getattr(studio, "_revision_key", None):
        studio._revision_key = key
        studio._ai_result = revisions.ai_result(studio.records)
        result = studio._ai_result
        pairs = getattr(studio, "revision_pairs", [])
        path = result["record"]["path"] if result else None
        known = any(
            r["path"] == path for pair in pairs for side in ("before", "after") for r in pair[side]
        )
        if not known:
            try:
                studio.revision_pairs = revisions.history(result) if result else []
            except (OSError, ValueError, KeyError):
                studio.revision_pairs = []
    available = studio._ai_result is not None
    studio.refine_button.setVisible(available)
    studio.refine_button.setEnabled(available and not studio.jobs.busy)
    studio.compare_button.setVisible(bool(getattr(studio, "revision_pairs", [])))
    studio.compare_button.setEnabled(not studio.jobs.busy)


def begin(studio):
    if studio.jobs.busy:
        return
    result = revisions.ai_result(studio.records)
    if result is None:
        studio.task_note.setText("Open an AI PNG with its saved local provenance before refining.")
        return
    from PIL import Image

    from .generation import preflight
    from .refinement_dialog import confirm_refinement

    parent = Path(result["record"]["path"])
    before = [dict(r) for r in studio.records]
    context = revisions.context(before, studio.photo_identity())
    try:
        with Image.open(parent) as im:
            if im.format != "PNG" or im.size not in ((1024, 1024), (2048, 2048)):
                raise ValueError("Unsupported saved image size")
            im.load()
            size = f"{im.width}*{im.height}"
        preflight(size, studio.settings.get("quota_confirmation"))
    except (ValueError, OSError, RuntimeError):
        studio.task_note.setText(
            "Refinement unavailable. Check the saved PNG and local API/region configuration. "
            "No request sent."
        )
        return
    original = revisions.original_photo(result)
    # Immutable local input snapshot. Cancellation leaves evidence, not a submitted job.
    source = studio.root / ("refinement-inputs-" + uuid4().hex[:12])
    source.mkdir(parents=True)
    shutil.copyfile(parent, source / "previous.png")
    if sha(source / "previous.png") != result["png_sha256"]:
        studio.task_note.setText("The selected image changed. No request sent.")
        return
    if original:
        shutil.copyfile(original["path"], source / "photo.png")
        if sha(source / "photo.png") != original["sha256"]:
            studio.task_note.setText("Original photo changed. No request sent.")
            return
    write(source / "source.json", {
        "parent": result["record"], "parent_sha256": result["png_sha256"],
        "original_photo": original, "generation_submitted": False,
    })
    ident = result["record"].get("input_id")
    consent = confirm_refinement(studio, source, ident, size, original is not None)
    if consent is None:
        studio.task_note.setText("Refinement cancelled. No generation request sent.")
        return
    if revisions.context(studio.records, studio.photo_identity()) != context:
        studio.task_note.setText("Selected image changed during preparation. No request sent.")
        return
    job = new_job(studio.root, "generate", {
        "mode": "refine", "input_id": ident,
        "refinement_context": context, "display_photo": studio.photo_identity(),
        "size": size, "references_directory": str(source),
        "reference_order": consent["reference_order"],
        "reference_hashes": consent["reference_hashes"],
        "prompt_text": consent["prompt_text"], "additional_prompt": "",
        "upload_consent": consent, "ledger": str(studio.root / "requests"),
        "parent_result": result["record"], "parent_records": before,
        "parent_png_sha256": result["png_sha256"], "original_photo": original,
        "guided_fields": consent["guided_fields"], "prompt_edited": consent["prompt_edited"],
    })
    studio.task_note.setText(
        "Refining the selected AI image. The original remains saved; SVG conversion follows."
    )
    studio.jobs.start(job)


def compare(studio):
    if studio.jobs.busy:
        return
    pairs = getattr(studio, "revision_pairs", [])
    if not pairs:
        return
    from fingerspelling_asset_generator.widgets import ImagePreview
    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import (
        QComboBox,
        QDialog,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QVBoxLayout,
    )

    dialog = QDialog(studio)
    dialog.setWindowTitle("Compare illustration versions")
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel(
        "Same illustration history only. Selecting a version sends no AI request."
    ))
    selector = QComboBox()
    selector.setObjectName("revisionComparison")
    selector.addItems([f"Revision {i + 1}: before / after" for i in range(len(pairs))])
    selector.setCurrentIndex(len(pairs) - 1)
    layout.addWidget(selector)
    columns = QHBoxLayout()
    layout.addLayout(columns, 1)
    views = {}
    for side, title in (("before", "Before"), ("after", "After")):
        column = QVBoxLayout()
        columns.addLayout(column)
        column.addWidget(QLabel(title))
        view = ImagePreview()
        view.setMinimumSize(300, 300)
        views[side] = view
        column.addWidget(view, 1)
        button = QPushButton("Use this version")
        button.setObjectName("use-" + side)

        def choose(checked=False, side=side):
            revisions.select_records(studio, pairs[selector.currentIndex()][side])
            dialog.accept()

        button.clicked.connect(choose)
        column.addWidget(button)

    def display(*args):
        pair = pairs[selector.currentIndex()]
        for side in ("before", "after"):
            png = next((r for r in pair[side] if Path(r["path"]).suffix.lower() == ".png"), None)
            views[side].show_image(QPixmap(png["path"]) if png else QPixmap())

    selector.currentIndexChanged.connect(display)
    display()
    close = QPushButton("Close")
    close.clicked.connect(dialog.reject)
    layout.addWidget(close)
    available = dialog.screen().availableGeometry()
    dialog.resize(min(1100, available.width() - 48), min(760, available.height() - 64))
    dialog.exec()
