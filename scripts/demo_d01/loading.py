"""Animated indeterminate progress, with no invented percentage."""

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget


class LoadingView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.title = "Generating 3D hand model…"
        self.detail = "Please wait. You can still use the editor."
        self.angle = 0
        self.timer = QTimer(self)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self.advance)
        self.setAccessibleName("Generating 3D hand model. Please wait.")

    def set_message(self, title, detail):
        self.title, self.detail = title, detail
        self.setAccessibleName(title + " " + detail)
        self.update()

    def advance(self):
        self.angle = (self.angle + 15) % 360
        self.update()

    def showEvent(self, event):
        self.timer.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x = self.width() / 2
        compact = self.height() < 190
        diameter = 36 if compact else 52
        top = max(8, (self.height() - 180) / 2)
        title_top = top + diameter + 12
        detail_top = title_top + 36
        p.setPen(QPen(QColor("#becbd5"), 6))
        circle = QRectF(x - diameter / 2, top, diameter, diameter)
        p.drawEllipse(circle)
        p.setPen(QPen(QColor("#3285ba"), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(circle, -self.angle * 16, 100 * 16)
        p.setPen(self.palette().windowText().color())
        font = p.font()
        font.setPointSize(12 if compact else 14)
        font.setBold(True)
        p.setFont(font)
        p.drawText(
            QRectF(4, title_top, self.width() - 8, 32),
            Qt.AlignmentFlag.AlignCenter,
            self.title,
        )
        font.setPointSize(10)
        font.setBold(False)
        p.setFont(font)
        p.drawText(
            QRectF(8, detail_top, self.width() - 16, max(1, self.height() - detail_top - 8)),
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            self.detail,
        )
