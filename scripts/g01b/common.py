"""Local provenance and explicit region policy; no credentials are serialized."""

import hashlib
import json
import os
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ROUTE = "generative-3d-guided-raster-trace-v0.1"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    return digest(Path(path).read_bytes())


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def write_json(path, value):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def local_record(path):
    path = Path(path).resolve()
    try:
        name = path.relative_to(ROOT).as_posix()
    except ValueError:
        name = path.name  # Do not serialize unrelated personal directories.
    return {"file": name, "sha256": sha(path), "bytes": path.stat().st_size}


def load_image(path):
    # Reuse Pillow's existing project image stack; remove EXIF on prepared copies.
    with Image.open(path) as im:
        im.load()
        rgba = ImageOps.exif_transpose(im).convert("RGBA")
    white = Image.new("RGBA", rgba.size, "white")
    return Image.alpha_composite(white, rgba).convert("RGB")


def square(im, size=1024):
    ratio = min(size / im.width, size / im.height)
    wh = (round(im.width * ratio), round(im.height * ratio))
    pos = ((size - wh[0]) // 2, (size - wh[1]) // 2)
    out = Image.new("RGB", (size, size), "white")
    out.paste(im.resize(wh, Image.Resampling.LANCZOS), pos)
    return out, {
        "scale_xy": [wh[0] / im.width, wh[1] / im.height],
        "offset_xy": list(pos),
        "input_size": list(im.size),
    }


def qt_render(svg, path, size=1024):
    # Same Qt SVG engine as the application, independent of its UI.
    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    r = QSvgRenderer(QByteArray(svg.encode()))
    if not r.isValid():
        raise ValueError("Qt rejected SVG")
    im = QImage(size, size, QImage.Format.Format_ARGB32)
    im.fill(0xFFFFFFFF)
    painter = QPainter(im)
    r.render(painter)
    painter.end()
    if not im.save(str(path)):
        raise OSError("Qt image save failed")
