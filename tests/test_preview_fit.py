"""Full-canvas previews must survive constrained panels and paused-window resizing."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtMultimedia import QVideoFrameFormat

from scripts.demo_d01.common import sha
from tests.test_asset_workspace import workspace as workspace
from tests.test_video_guidance import editor as editor


def corners(image):
    colors = set()
    for y in range(image.height()):
        for x in range(image.width()):
            pixel = image.pixelColor(x, y)
            if pixel.red() > 200 and pixel.green() < 60 and pixel.blue() < 60:
                colors.add("red")
            if pixel.blue() > 200 and pixel.red() < 60 and pixel.green() < 60:
                colors.add("blue")
    return colors


def sample_frame():
    image = QImage(600, 900, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.white)
    p = QPainter(image)
    p.fillRect(20, 20, 80, 80, Qt.GlobalColor.red)
    p.fillRect(500, 800, 80, 80, Qt.GlobalColor.blue)
    p.end()
    return image


class DecodedFrame:
    def isValid(self):
        return True

    def pixelFormat(self):
        return QVideoFrameFormat.PixelFormat.Format_BGRA8888

    def toImage(self):
        return sample_frame()


def test_video_panel_controls_and_all_four_edges_fit_in_a_short_view(qtbot):
    from scripts.demo_d01.video_pipeline.visual import VideoPlayer

    player = VideoPlayer()
    qtbot.addWidget(player)
    player.setFixedSize(620, 180)
    player.show()
    player.stack.setCurrentWidget(player.video)
    player.show_frame(DecodedFrame())
    qtbot.wait(30)
    assert player.stack.geometry().bottom() < player.play.geometry().top()
    assert player.play.geometry().bottom() < player.height()
    assert player.video.width() <= player.stack.width()
    assert player.video.height() <= player.stack.height()
    assert corners(player.grab().toImage()) == {"red", "blue"}


def test_paused_video_and_poster_rescale_without_a_new_decoded_frame(qtbot, tmp_path):
    from scripts.demo_d01.video_pipeline.visual import VideoPlayer

    player = VideoPlayer()
    qtbot.addWidget(player)
    player.resize(800, 600)
    player.show()
    player.stack.setCurrentWidget(player.video)
    player.show_frame(DecodedFrame())
    qtbot.wait(30)
    player.resize(420, 200)
    qtbot.wait(30)
    pixmap = player.video.pixmap()
    assert pixmap.height() <= player.video.height() and pixmap.width() <= player.video.width()
    assert corners(player.grab().toImage()) == {"red", "blue"}


@pytest.mark.parametrize("size", [(1040, 820), (1440, 960)])
@pytest.mark.parametrize("kind", ["svg", "png"])
def test_static_preview_keeps_both_opposite_corners_visible(workspace, tmp_path, qtbot, size, kind):
    workspace.open_static_studio()
    studio = workspace.editor.studio
    source = tmp_path / ("corners." + kind)
    if kind == "svg":
        source.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 900">'
            '<path fill="currentColor" d="M270 400h30v30h-30z"/>'
            '<path fill="red" d="M20 20h80v80h-80z"/>'
            '<path fill="blue" d="M500 800h80v80h-80z"/></svg>'
        )
    else:
        sample_frame().save(str(source))
    before = sha(source)
    studio.add_record(source, "Fit regression", tmp_path, None)
    workspace.editor.resize(*size)
    qtbot.wait(80)
    current = studio.stack.currentWidget()
    assert current.width() <= studio.stack.width()
    assert current.height() <= studio.stack.height()
    assert corners(studio.stack.grab().toImage()) == {"red", "blue"}
    assert sha(source) == before


def test_static_poster_resizes_to_the_visible_player_area(qtbot, tmp_path):
    from scripts.demo_d01.common import write
    from scripts.demo_d01.video_pipeline.visual import VideoPlayer

    sample_frame().save(str(tmp_path / "poster.png"))
    write(tmp_path / "manifest.json", {"video": None, "png": "poster.png"})
    player = VideoPlayer()
    qtbot.addWidget(player)
    player.resize(800, 600)
    player.show()
    player.load_result(tmp_path)
    player.resize(420, 200)
    qtbot.wait(30)
    assert player.poster.pixmap().height() <= player.poster.height()
    assert corners(player.grab().toImage()) == {"red", "blue"}
