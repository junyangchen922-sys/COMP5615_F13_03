"""Versioned job IO and explicit local resource configuration."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
VERSION = "demo-d01-v0.1"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf8")
    os.replace(tmp, path)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fingerprint(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def config():
    path = Path(os.environ.get("D01_CONFIG", ROOT / ".d01.local.json"))
    c = read(path) if path.is_file() else {}
    c.setdefault("resource_root", str(ROOT))
    c.setdefault("output_root", str(Path.home() / "Documents/FingerspellingAssetGenerator/d01"))
    return c


def setup_imports():
    for p in [
        ROOT,
        ROOT / "src",
        ROOT / "scripts",
        ROOT / "fingerspelling-asset-generator/src",
        ROOT / "schema3.0viewer/src",
    ]:
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))


def input_identity(skeleton, photo, camera, size):
    return fingerprint(
        {"targets": asdict(skeleton), "photo": sha(photo), "camera": camera, "size": size}
    )


def implementation_hashes():
    return {
        str(p.relative_to(ROOT)): sha(p) for p in sorted((ROOT / "scripts/demo_d01").glob("*.py"))
    }


def new_job(root, kind, payload):
    dest = Path(root) / (kind + "-" + uuid4().hex[:12])
    dest.mkdir(parents=True, exist_ok=False)
    write(
        dest / "job.json",
        {
            "schema": VERSION,
            "kind": kind,
            "publication_ready": False,
            "implementation_sha256": implementation_hashes(),
            **payload,
        },
    )
    write(dest / "status.json", {"status": "queued", "kind": kind})
    return dest


def freeze_photo(photo, dest):
    from PIL import Image, ImageOps

    with Image.open(photo) as im:
        rgba = ImageOps.exif_transpose(im).convert("RGBA")
        Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba).convert("RGB").save(
            dest / "photo.png"
        )
    return {
        "original_sha256": sha(photo),
        "prepared_sha256": sha(dest / "photo.png"),
        "exif_transposed": True,
    }


def validate_svg(path):
    from xml.etree import ElementTree as ET

    text = Path(path).read_text(encoding="utf8")
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise ValueError("External XML declarations are not supported")
    root = ET.fromstring(text)
    if "currentColor" not in text or not any(e.tag.endswith("path") for e in root.iter()):
        raise ValueError("Not a currentColor vector SVG")
    for e in root.iter():
        css = e.attrib.get("style", "")
        if e.tag.rsplit("}", 1)[-1] == "style":
            css += e.text or ""
        if "url(" in css.lower() or "@import" in css.lower():
            raise ValueError("External styles are not supported")
        if e.tag.rsplit("}", 1)[-1] in ("script", "image", "foreignObject", "use"):
            raise ValueError("Unsupported SVG content")
        if any(k.rsplit("}", 1)[-1].startswith("on") or "href" in k for k in e.attrib):
            raise ValueError("External or active SVG content")
    return text



def svg_raster(path, size=None):
    """Render a validated SVG to RGBA without changing its vector geometry."""
    import io

    from PIL import Image
    from PySide6.QtCore import QByteArray, QBuffer, QIODevice
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    renderer = QSvgRenderer(QByteArray(validate_svg(path).encode()))
    if not renderer.isValid():
        raise ValueError("Qt rejected SVG")
    dimensions = renderer.defaultSize()
    width, height = size or (dimensions.width(), dimensions.height())
    if not 0 < width <= 8192 or not 0 < height <= 8192:
        raise ValueError("Invalid SVG raster dimensions")
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise OSError("Qt image save failed")
    return Image.open(io.BytesIO(bytes(buffer.data()))).convert("RGBA")


def export_result(source, target, manifest):
    source, target = Path(source), Path(target)
    if source.resolve() == target.resolve():
        raise ValueError("Choose a new export path; original results are immutable")
    if source.suffix.lower() == ".svg":
        validate_svg(source)
    shutil.copyfile(source, target)
    write(
        target.with_suffix(target.suffix + ".manifest.json"),
        {**manifest, "file": target.name, "sha256": sha(target), "publication_ready": False},
    )
