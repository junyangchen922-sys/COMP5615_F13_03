"""Local-file drops on the input preview; reuse the existing photo selection flow."""

from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt

from cv_experiment.pipeline import IMAGE_EXTENSIONS


def dropped_photo(mime):
    urls = mime.urls() if mime.hasUrls() else []
    if len(urls) != 1 or not urls[0].isLocalFile():
        return None
    path = Path(urls[0].toLocalFile())
    try:
        return path if path.suffix.lower() in IMAGE_EXTENSIONS and path.is_file() else None
    except OSError:
        return None


class PhotoDropTarget(QObject):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.preview = editor.preview
        self.idle_style = self.preview.styleSheet()
        self.preview.setAcceptDrops(True)
        self.preview.setText("Drag an image here\nor click Choose Image")
        # The empty-state copy already explains drag and drop. A persistent tooltip
        # obscures landmarks while reviewing a selected photo.
        self.preview.setToolTip("")
        self.preview.setAccessibleName("Input photo - drop an image or use Choose Image")
        self.preview.installEventFilter(self)

    def highlight(self, active):
        self.preview.setStyleSheet(
            "#imagePreview {border:2px dashed #285D8F;background:#EDF5FC;}"
            if active else self.idle_style
        )

    def eventFilter(self, watched, event):
        if watched is not self.preview:
            return super().eventFilter(watched, event)
        kind = event.type()
        if kind == QEvent.Type.DragLeave:
            self.highlight(False)
            event.accept()
            return True
        if kind not in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
            return super().eventFilter(watched, event)
        path = dropped_photo(event.mimeData())
        allowed = (
            path is not None and not self.editor.is_processing and not self.editor._closing
            and bool(event.possibleActions() & Qt.DropAction.CopyAction)
        )
        self.highlight(allowed and kind != QEvent.Type.Drop)
        if not allowed:
            event.ignore()
            return True
        # Import by reference only. Never advertise a move/delete to the drag source.
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        if kind == QEvent.Type.Drop:
            # Existing decoding, unsaved-edit prompt, preview and version handling.
            # This does not start detection, model fitting or an AI request.
            self.editor.select_image(path)
        return True
