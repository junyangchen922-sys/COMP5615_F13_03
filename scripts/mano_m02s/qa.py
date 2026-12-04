"""Actual raster, structure and renderer checks; no generation API."""

from xml.etree import ElementTree as ET

import cv2
import numpy as np
from bootstrap import OUT, ROOT, read, save
from PIL import Image
from run import topology_gate
from scipy.ndimage import distance_transform_edt
from smooth_trace import topology

from scripts.g01b.review import browser_check
from scripts.g01b.trace import inspect_svg


def boundary(mask):
    return mask ^ cv2.erode(mask.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)


def distribution(v):
    if not len(v):
        return {}
    return {
        "mean_px": float(v.mean()),
        "p95_px": float(np.quantile(v, 0.95)),
        "max_px": float(v.max()),
    }


def transparent_check(svg_path, dest):
    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    root = ET.fromstring(svg_path.read_text())
    root.set("color", "#a52a54")
    s = ET.tostring(root, encoding="unicode")
    r = QSvgRenderer(QByteArray(s.encode()))
    im = QImage(1024, 1024, QImage.Format.Format_ARGB32)
    im.fill(0)
    painter = QPainter(im)
    r.render(painter)
    painter.end()
    im.save(str(dest / "transparent.png"))
    arr = np.asarray(Image.open(dest / "transparent.png").convert("RGBA"))
    opaque = arr[:, :, 3] > 240
    rgb = np.median(arr[:, :, :3][opaque], axis=0)
    return {
        "transparent_background": bool(arr[0, 0, 3] == 0),
        "transparent_pixels": int((arr[:, :, 3] == 0).sum()),
        "opaque_median_rgb": rgb.tolist(),
        "requested_rgb": [165, 42, 84],
        "color_pass": bool(np.max(abs(rgb - [165, 42, 84])) <= 1),
    }


def main():
    protocol = read(ROOT / "scripts/mano_m02s/protocol.json")
    dest = OUT / "checks"
    dest.mkdir(exist_ok=False)
    results = {}
    for case in protocol["inputs"]:
        source = np.asarray(Image.open(OUT / "baseline" / case / "source.png").convert("L"))
        up = cv2.resize(source.astype(np.float32), (4096, 4096), interpolation=cv2.INTER_LINEAR)
        src128 = up < 128
        edge128 = boundary(src128)
        edt = distance_transform_edt(~edge128) / 4
        base4 = (
            np.asarray(Image.open(OUT / "baseline" / case / "m02_svg-4x.png").convert("L")) < 200
        )
        baseedge = boundary(base4)
        baseedt = distance_transform_edt(~baseedge) / 4
        case_result = {
            "reference_boundary": (
                "bilinear interpolation of existing PNG grayscale, level128; "
                "estimate, not ground truth"
            ),
            "source_thresholds": {"128": topology(source < 128), "200": topology(source < 200)},
        }
        variants = {
            "old": OUT / "baseline" / case / "old_svg-4x.png",
            "M02": OUT / "baseline" / case / "m02_svg-4x.png",
            "S1": OUT / "S1" / case / "candidate-4x.png",
            "S2": OUT / "S2" / case / "candidate-4x.png",
        }
        for name, file in variants.items():
            mask = np.asarray(Image.open(file).convert("L")) < 200
            edge = boundary(mask)
            cdist = distance_transform_edt(~edge) / 4
            result = {
                "png_to_svg_boundary": distribution(cdist[edge128]),
                "svg_to_png_boundary": distribution(edt[edge]),
                "m02_to_candidate_boundary": distribution(cdist[baseedge]),
                "candidate_to_m02_boundary": distribution(baseedt[edge]),
                "ink_area_ratio_to_m02": float(mask.sum() / base4.sum()),
                "topology_4x": topology_gate(base4, mask),
                "regions": {},
            }
            for region, box in protocol["regions"][case].items():
                x0, y0, x1, y1 = [v * 4 for v in box]
                sub = edge[y0:y1, x0:x1]
                result["regions"][region] = {
                    "svg_to_png_boundary": distribution(edt[y0:y1, x0:x1][sub]),
                    "local_topology": topology(mask[y0:y1, x0:x1]),
                    "note": "Crop-edge connectivity is not whole-image topology",
                }
            case_result[name] = result
        # Preserve and describe every small source ink component, not automatically remove it.
        n, lab, st, _ = cv2.connectedComponentsWithStats((source < 200).astype(np.uint8), 8)
        case_result["small_regions"] = []
        for i in range(1, n):
            if st[i, 4] <= 30:
                vals = source[lab == i]
                case_result["small_regions"].append(
                    {
                        "area": int(st[i, 4]),
                        "bbox": st[i, :4].tolist(),
                        "min_gray": int(vals.min()),
                        "median_gray": float(np.median(vals)),
                        "policy": "preserve; semantic importance uncertain, no area-only deletion",
                    }
                )
        results[case] = case_result
        save(dest / (case + "-geometry.json"), case_result)
    for name in ["S1", "S2"]:
        for case in protocol["inputs"]:
            folder = dest / (name + "-" + case)
            folder.mkdir()
            svg = OUT / name / case / "candidate.svg"
            inspect_svg(svg.read_text())
            a = browser_check(svg, folder / "blue")
            b = browser_check(svg, folder / "green", color="#006b55")
            t = transparent_check(svg, folder)
            save(folder / "display.json", {"blue": a, "green": b, "transparent_qt": t})
    save(dest / "summary.json", results)
    print("Actual Edge/Qt checks complete; geometry metrics preserved")


if __name__ == "__main__":
    main()
