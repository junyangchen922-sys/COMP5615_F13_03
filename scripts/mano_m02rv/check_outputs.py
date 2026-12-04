"""Final actual SVG compatibility and F regression evidence; offline only."""

import importlib.util
from xml.etree import ElementTree as ET

import numpy as np
from bootstrap import OUT, ROOT, read, save
from evaluate import board, line_stats
from fingerspelling_asset_generator.contour_vectorizer import count_path_self_intersections
from PIL import Image
from PySide6.QtCore import QByteArray, QRectF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

from scripts.g01b.review import browser_check


def color_audit(file, folder):
    folder.mkdir(exist_ok=False, parents=True)
    root = ET.fromstring(file.read_text(encoding="utf8"))
    results = {}
    for color in ["#000000", "#1b6388"]:
        root.set("color", color)
        renderer = QSvgRenderer(QByteArray(ET.tostring(root)))
        assert renderer.isValid()
        im = QImage(1024, 1024, QImage.Format.Format_ARGB32)
        im.fill(QColor(0, 0, 0, 0))
        painter = QPainter(im)
        renderer.render(painter, QRectF(0, 0, 1024, 1024))
        painter.end()
        p = folder / (color[1:] + ".png")
        im.save(str(p))
        a = np.asarray(Image.open(p).convert("RGBA"))
        opaque = a[:, :, 3] == 255
        expected = np.array([int(color[k : k + 2], 16) for k in [1, 3, 5]])
        results[color] = {
            "nonempty": bool(opaque.any()),
            "transparent_background": bool(a[0, 0, 3] == 0),
            "currentColor_exact": bool(opaque.any() and np.all(a[opaque, :3] == expected)),
        }
    return results


def main():
    # Reuse only the existing path decoder, NOT M02-S's refitting strategy.
    spec = importlib.util.spec_from_file_location(
        "historical_path_decoder", ROOT / "scripts/mano_m02s/refit.py"
    )
    parser = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parser)
    results = {}
    for name, file in [
        ("A", OUT / "RV-A/final.svg"),
        ("B", OUT / "RV-B/candidate-0.svg"),
        ("C2", OUT / "RV-C2/candidate-0.svg"),
    ]:
        decoded = parser.decode(file.read_text(encoding="utf8"))
        crossings = [count_path_self_intersections(tuple(map(tuple, p))) for p, _ in decoded]
        results[name] = {
            "paths": line_stats(file),
            "sampled_proper_self_crossings_per_path": crossings,
            "sampling": (
                "0.25 at canonical1024 =0.5 native px; not continuous proof or cross-path proof"
            ),
            "color": color_audit(file, OUT / "checks" / name),
        }
    results["C1_blank_failure"] = color_audit(OUT / "RV-C/candidate-0.svg", OUT / "checks/C1")
    results["C1_browser"] = browser_check(OUT / "RV-C/candidate-0.svg", OUT / "checks/C1-browser")
    folder = OUT / "review/regression-F"
    folder.mkdir()
    items = [(ROOT / "output/g01b/deliverables/F_05/candidate.png", "F original1024")]
    fresult = {}
    for name in ["A", "B", "C2"]:
        base = OUT / "regression-F" / name
        fresult[name] = read(base / "manifest.json")
        items.append((base / "final.png", name))
    board(items, folder / "full.png")
    # Known F micro-region supplied by previous protocol is evaluation-only.
    regions = read(ROOT / "scripts/mano_m02s/protocol.json")
    save(folder / "prior_evaluation_protocol.json", regions)
    save(OUT / "checks/results.json", results)
    save(
        folder / "results.json",
        {
            n: {"status": m["status"], "seconds": m["seconds"], "attempts": m["attempts"]}
            for n, m in fresult.items()
        },
    )
    print("checks saved; C1", results["C1_blank_failure"], results["C1_browser"])


if __name__ == "__main__":
    main()
