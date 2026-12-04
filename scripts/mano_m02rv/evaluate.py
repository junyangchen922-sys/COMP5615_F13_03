"""Same-image RV measurements and actual-render boards; no model calls."""

import html
import re
from xml.etree import ElementTree as ET

import cv2
import numpy as np
from bootstrap import OUT, ROOT, qt_render, read, save, sha
from native_trace import image_native, structure
from PIL import Image, ImageDraw, ImageFont
from scipy.spatial import cKDTree

from scripts.g01b.review import browser_check
from scripts.g01b.trace import inspect_svg


def level_points(gray, level=128):
    # Crossings on original sample edges, linearly interpolated; no resize/low-res mask.
    g = gray.astype(float)
    points = []
    for a, b, axis in [(g[:, :-1], g[:, 1:], 0), (g[:-1, :], g[1:, :], 1)]:
        crossing = (a < level) != (b < level)
        y, x = np.where(crossing)
        t = (level - a[y, x]) / (b[y, x] - a[y, x])
        points.append(
            np.column_stack([x + 0.5 + (t if axis == 0 else 0), y + 0.5 + (t if axis == 1 else 0)])
        )
    return np.vstack(points)


def summary(d, points):
    k = int(d.argmax())
    return {
        "mean_native_px": float(d.mean()),
        "p95_native_px": float(np.quantile(d, 0.95)),
        "max_native_px": float(d[k]),
        "max_location_native_xy": points[k].tolist(),
    }


def line_stats(file):
    s = file.read_text(encoding="utf8")
    inspect_svg(s)
    root = ET.fromstring(s)
    d = " ".join(x.get("d", "") for x in root.iter() if x.tag.endswith("path"))
    return {
        "subpaths": d.count("M"),
        "C": d.count("C"),
        "L": d.count("L"),
        "control_nodes": d.count("M") + d.count("C") * 3 + d.count("L"),
        "bytes": file.stat().st_size,
        "sha256": sha(file),
        "nonfinite": bool(re.search("nan|inf", d)),
    }


def board(items, file):
    ims = [(Image.open(p).convert("RGB"), label) for p, label in items]
    im = Image.new(
        "RGB", (sum(a.width for a, _ in ims), max(a.height for a, _ in ims) + 40), "white"
    )
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 18)
    x = 0
    for a, label in ims:
        im.paste(a, (x, 40))
        d.text((x + 4, 8), label, font=font, fill="black")
        x += a.width
    im.save(file)


def region_diagnostics(gray, render, folder):
    original = (gray < 200).astype("uint8")
    cand = (render < 200).astype("uint8")
    marks = []
    # Locate new/split/lost enclosed white regions, including subpixel/diagonal ambiguity.
    na, la, sa, _ = cv2.connectedComponentsWithStats(1 - original, 8)
    nb, lb, sb, _ = cv2.connectedComponentsWithStats(1 - cand, 8)
    for k in range(1, nb):
        x, y, w, h, area = map(int, sb[k])
        if x == 0 or y == 0 or x + w == gray.shape[1] or y + h == gray.shape[0]:
            continue
        ids, counts = np.unique(la[lb == k], return_counts=True)
        ids = ids[ids > 0]
        if not len(ids):
            reason = "new enclosed white region with no source-white overlap"
        elif any(sa[i, 0] == 0 and sa[i, 1] == 0 for i in ids):
            reason = "source exterior white gap enclosed by vector"
        else:
            reason = "overlaps original hole; evaluate shape/diagonal connectivity"
        marks.append(
            {
                "bbox_native": [x, y, x + w, y + h],
                "area": area,
                "reason": reason,
                "source_ids": ids.tolist(),
            }
        )
    save(folder / "white-region-audit.json", marks)
    return marks


def main():
    dest = OUT / "review"
    dest.mkdir(exist_ok=False)
    protocol = read(ROOT / "scripts/mano_m02rv/protocol.json")
    image = ROOT / protocol["input"]
    assert sha(image) == protocol["input_sha256"]
    im = image_native(image)
    gray = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2GRAY)
    reference = level_points(gray)
    tree = cKDTree(reference)
    im.resize((1024, 1024), Image.Resampling.LANCZOS).save(dest / "source-display.png")
    im.resize((4096, 4096), Image.Resampling.NEAREST).save(dest / "source-spatial4x.png")
    entries = [
        ("A", OUT / "RV-A/final.svg"),
        ("B", OUT / "RV-B/candidate-0.svg"),
        ("C2", OUT / "RV-C2/candidate-0.svg"),
    ]
    stats = {}
    native_arrays = {}
    for name, file in entries:
        folder = dest / name
        folder.mkdir()
        svg = file.read_text(encoding="utf8")
        qt_render(svg, folder / "display.png", 1024)
        qt_render(svg, folder / "native.png", 2048)
        qt_render(svg, folder / "spatial4x.png", 4096)
        a = np.asarray(Image.open(folder / "native.png").convert("L"))
        native_arrays[name] = a
        q = level_points(a)
        support = (gray < 250) | (a < 250)
        stats[name] = {
            "svg": line_stats(file),
            "source_to_svg": summary(cKDTree(q).query(reference)[0], reference),
            "svg_to_source": summary(tree.query(q)[0], q),
            "ink_union_gray_MAE_0_255": float(abs(gray.astype(float) - a)[support].mean()),
            "native_threshold_checks": {
                str(t): structure((gray < t).astype("uint8"), (a < t).astype("uint8"), 1)
                for t in [128, 160, 200]
            },
            "source_image_threshold_not_unique_truth": True,
        }
        stats[name]["white_regions"] = region_diagnostics(gray, a, folder)
        browser = browser_check(file, folder / "browser")
        stats[name]["browser"] = browser
        # Native-source signed pixel coverage difference: red lost ink, blue extra ink.
        diff = gray.astype(float) - a.astype(float)
        overlay = np.full((*gray.shape, 3), 255, np.uint8)
        overlay[np.abs(diff) < 15] = np.stack([gray, gray, gray], axis=-1)[np.abs(diff) < 15]
        overlay[diff < -15] = [215, 45, 45]
        overlay[diff > 15] = [35, 105, 220]
        Image.fromarray(overlay).save(folder / "coverage-difference-native.png")
    save(dest / "metrics.json", stats)
    items = [(dest / "source-display.png", "Original PNG at1024")] + [
        (dest / n / "display.png", n + (" frozen" if n == "A" else " rejected candidate"))
        for n, _ in entries
    ]
    board(items, dest / "full-canvas.png")
    cropped = []
    for p, label in items:
        f = p.parent / (p.stem + "-hands.png")
        Image.open(p).crop((240, 320, 740, 810)).save(f)
        cropped.append((f, label))
    board(cropped, dest / "hands-same-scale.png")
    for name, box in protocol["regions"].items():
        folder = dest / name
        folder.mkdir()
        pieces = []
        for n, p in [("PNG", dest / "source-spatial4x.png")] + [
            (n, dest / n / "spatial4x.png") for n, _ in entries
        ]:
            file = folder / (n + ".png")
            Image.open(p).crop(tuple(v * 4 for v in box)).save(file)
            pieces.append((file, n))
        board(pieces, folder / "comparison.png")
        for n, _ in entries:
            p = dest / n / "coverage-difference-native.png"
            Image.open(p).crop(tuple(v * 2 for v in box)).resize(
                ((box[2] - box[0]) * 4, (box[3] - box[1]) * 4), Image.Resampling.NEAREST
            ).save(folder / (n + "-difference.png"))
    # Explicitly locate failures outside fixed crops; these cannot influence fitting.
    suspicious = []
    for name, s in stats.items():
        for j, r in enumerate(s["white_regions"]):
            if "exterior" in r["reason"] or "no source" in r["reason"]:
                box = r["bbox_native"]
                pad = 18
                box = [
                    max(0, box[0] - pad),
                    max(0, box[1] - pad),
                    min(2048, box[2] + pad),
                    min(2048, box[3] + pad),
                ]
                items = []
                for n, a in [
                    ("PNG", gray),
                    ("A", native_arrays["A"]),
                    ("B", native_arrays["B"]),
                    ("C2", native_arrays["C2"]),
                ]:
                    f = dest / f"failure-{name}-{j}-{n}.png"
                    Image.fromarray(a).crop(box).resize(
                        ((box[2] - box[0]) * 4, (box[3] - box[1]) * 4), Image.Resampling.NEAREST
                    ).save(f)
                    items.append((f, n))
                f = dest / f"failure-{name}-{j}.png"
                board(items, f)
                suspicious.append(
                    {
                        "file": f.name,
                        "bbox_native": box,
                        "reason": r["reason"],
                        "render_note": (
                            "native raster diagnostic nearestx4; not curve-quality enlargement"
                        ),
                    }
                )
    save(dest / "supplemental-failures.json", suspicious)
    sections = [
        "<h1>M02-RV 同图原生矢量化</h1><p>PNG、RV-A冻结、RV-B与RV-C2候选。"
        "B/C2改善部分形状，但结构检查未通过，未生成伪装成功的final.svg。</p>",
        "<p>4096局部来自实际SVG重渲染；原PNG只作nearest×2同空间展示。红色=相对PNG墨迹减少，蓝色=增加；差异图仅为覆盖诊断。</p>",
        '<img src="hands-same-scale.png"><h2>完整画布</h2><img src="full-canvas.png">',
    ]
    for n, file in entries:
        rel = "../" + str(file.relative_to(OUT)).replace("\\", "/")
        sections.append(
            f'<p><a href="{html.escape(rel)}">{n} 实际SVG</a> · '
            f'<a href="{n}/native.png">2048实际重渲染</a> · '
            f'<a href="{n}/browser/preview.html">浏览器currentColor</a></p>'
        )
    for name in protocol["regions"]:
        sections.append(
            f'<h2>{name}</h2><img src="{name}/comparison.png">'
            "<details><summary>原生覆盖差异</summary>"
        )
        for n, _ in entries:
            sections.append(f'<img src="{name}/{n}-difference.png">')
        sections.append("</details>")
    sections.append("<h2>检查失败的具体区域（补充诊断，未用于调参）</h2>")
    for r in suspicious:
        sections.append("<p>" + html.escape(r["reason"]) + '</p><img src="' + r["file"] + '">')
    sections.append(
        "<p>C1紧拟合导致34227条C命令，Qt可加载但呈空白，原始失败文件仍保留。C2仅处理微小路径。无API调用、无默认流程改动。</p>"
    )
    (dest / "index.html").write_text(
        '<!doctype html><meta charset="utf-8">'
        "<style>body{font-family:Segoe UI;margin:24px}"
        "p{max-width:1100px}img{vertical-align:top}</style>" + "\n".join(sections),
        encoding="utf8",
    )
    print(
        {
            n: {
                "boundary_mean": v["svg_to_source"]["mean_native_px"],
                "MAE": v["ink_union_gray_MAE_0_255"],
                "C": v["svg"]["C"],
                "L": v["svg"]["L"],
            }
            for n, v in stats.items()
        }
    )


if __name__ == "__main__":
    main()
