"""Local vector rerender distinguishes geometry from native raster sampling."""

import cv2
import numpy as np
from bootstrap import OUT, ROOT, read, save
from evaluate import board
from PIL import Image
from PySide6.QtCore import QByteArray, QRectF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer


def local_svg(svg, box, factor, dest):
    w, h = box[2] - box[0], box[3] - box[1]
    r = QSvgRenderer(QByteArray(svg.encode("utf8")))
    assert r.isValid()
    r.setViewBox(QRectF(box[0] / 4, box[1] / 4, w / 4, h / 4))
    im = QImage(w * factor, h * factor, QImage.Format.Format_ARGB32)
    im.fill(QColor("white"))
    p = QPainter(im)
    r.render(p, QRectF(0, 0, w * factor, h * factor))
    p.end()
    im.save(str(dest))
    return np.asarray(Image.open(dest).convert("L"))


def holes(a, t, c):
    n, _labels, stats, cent = cv2.connectedComponentsWithStats(
        (a >= t).astype("uint8"), connectivity=c
    )
    result = []
    for i in range(1, n):
        x, y, w, h, area = map(int, stats[i])
        if x > 0 and y > 0 and x + w < a.shape[1] and y + h < a.shape[0]:
            result.append({"area": area, "center": cent[i].tolist()})
    return result


def main():
    out = OUT / "geometry-check"
    out.mkdir(exist_ok=False)
    p = read(ROOT / "scripts/mano_m02rv1/protocol.json")
    g = cv2.cvtColor(np.asarray(Image.open(ROOT / p["input"]).convert("RGB")), cv2.COLOR_RGB2GRAY)
    stages = {
        "binary": OUT / "diagnostics-v02/binary_boundary.svg",
        "gray_unfitted": OUT / "diagnostics-v02/gray_boundary_unfitted.svg",
        "B": OUT / "replay-B/candidate-0.svg",
        "RV1-2": OUT / "candidate-2/candidate.svg",
    }
    results = {}
    for name, box in p["targets_diagnostic_only"].items():
        folder = out / name
        folder.mkdir()
        results[name] = {}
        for factor in [2, 8, 16]:
            images = {}
            items = []
            crop = g[box[1] : box[3], box[0] : box[2]]
            images["gray_bilinear"] = cv2.resize(
                crop, None, fx=factor, fy=factor, interpolation=cv2.INTER_LINEAR
            )
            Image.fromarray(images["gray_bilinear"]).save(folder / f"gray_bilinear-{factor}.png")
            items.append((folder / f"gray_bilinear-{factor}.png", "gray interpolation"))
            for stage, file in stages.items():
                dest = folder / f"{stage}-{factor}.png"
                images[stage] = local_svg(file.read_text(encoding="utf8"), box, factor, dest)
                items.append((dest, stage))
            results[name][str(factor)] = {
                stage: {str(t): {str(c): holes(a, t, c) for c in [4, 8]} for t in p["thresholds"]}
                for stage, a in images.items()
            }
            if factor == 8:
                board(items, folder / "geometry.png")
    save(out / "results.json", results)
    for n, r in results.items():
        print(n, {s: {t: len(cs["8"]) for t, cs in ts.items()} for s, ts in r["16"].items()})


if __name__ == "__main__":
    main()
