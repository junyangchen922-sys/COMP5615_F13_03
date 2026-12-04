"""Offline evidence index and SVG audits; never sends generation requests."""

import html
import re
from xml.etree import ElementTree as ET

import numpy as np
from bootstrap import OUT, read, save
from compare import board
from experiment import contract
from PIL import Image
from PySide6.QtCore import QByteArray, QRectF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer


def audit(svg):
    root = ET.parse(svg).getroot()
    tags = [e.tag.split("}")[-1] for e in root.iter()]
    assert not {"image", "script", "foreignObject", "clipPath"} & set(tags)
    assert not any(k.endswith("href") for e in root.iter() for k in e.attrib)
    paths = [e for e in root.iter() if e.tag.endswith("path")]
    assert all(e.get("fill") == "currentColor" for e in paths)
    meta = next(e for e in root if e.tag.endswith("metadata"))
    import json

    assert json.loads(meta.text)["publication_ready"] is False
    commands = "".join(e.get("d", "") for e in paths)
    alpha = {}
    for color in ["#000000", "#1b6388"]:
        root.set("color", color)
        renderer = QSvgRenderer(QByteArray(ET.tostring(root)))
        assert renderer.isValid()
        im = QImage(1024, 1024, QImage.Format.Format_ARGB32)
        im.fill(QColor(0, 0, 0, 0))
        painter = QPainter(im)
        renderer.render(painter, QRectF(0, 0, 1024, 1024))
        painter.end()
        file = svg.parent / ("transparent-" + color[1:] + ".png")
        assert im.save(str(file))
        a = np.asarray(Image.open(file).convert("RGBA"))
        assert a[0, 0, 3] == 0 and (a[:, :, 3] > 0).any()
        solid = a[:, :, 3] == 255
        expected = np.array([int(color[n : n + 2], 16) for n in (1, 3, 5)])
        assert np.all(a[solid, :3] == expected)
        alpha[color] = {
            "transparent_pixels": int((a[:, :, 3] == 0).sum()),
            "opaque_pixels": int(solid.sum()),
            "color_exact_on_opaque": True,
        }
    return {
        "xml_and_qt_valid": True,
        "currentColor": True,
        "no_bitmap_or_external_resource": True,
        "path_elements": len(paths),
        "subpaths": commands.count("M"),
        "cubic_commands": commands.count("C"),
        "line_commands": commands.count("L"),
        "bytes": svg.stat().st_size,
        "alpha_render": alpha,
        "allowed_commands_only": not (set(re.findall("[A-Za-z]", commands)) - set("MCLZ")),
    }


def main():
    contract()
    dest = OUT / "comparison"
    results = {}
    items = []
    # One shared crop removes blank page margins; no individual fitting or resizing.
    crop = (240, 320, 740, 810)
    for name, source, label in [
        ("old_png", dest / "historical-original-1024.png", "Historical PNG 1024"),
        ("new_png", dest / "2048-downsample-Lanczos.png", "2048 PNG shown at 1024"),
        ("old_svg", OUT / "historical/vector/final.png", "Historical frozen SVG"),
        ("new_svg", dest / "vector-2048/final.png", "2048 frozen SVG"),
    ]:
        target = dest / (name + "-common-crop.png")
        Image.open(source).crop(crop).save(target)
        items.append((target, label))
    board(items, dest / "hands-same-scale.png")
    for name, folder in [
        ("historical", OUT / "historical/vector"),
        ("native2048", dest / "vector-2048"),
    ]:
        m = read(folder / "manifest.json")
        results[name] = audit(folder / "final.svg")
        results[name].update(
            {k: m[k] for k in ["seconds", "pixel_ink_iou", "topology_source", "attempts"]}
        )
    save(
        dest / "svg-audit.json",
        {
            "results": results,
            "common_display_crop_1024": crop,
            "no_geometry_or_raster_retouch": True,
        },
    )
    sections = [
        "<h1>M02-R · 原生 2048，单次请求已完成</h1>",
        "<p>部分改善：新 PNG 边缘更清晰，但线条内容也发生变化。"
        "不是严格确定性的像素消融；视觉验收仍待确认。</p>",
        "<p>同一幅 E 历史参考（Hands Rigged），仅请求 size 改为 2048*2048。"
        "新请求 1 次；未查询账单。</p>",
        '<p><a href="comparison/actual-original-2048.png">原始 2048 PNG</a> · '
        '<a href="comparison/historical-original-1024.png">原始 1024 PNG</a> · '
        '<a href="comparison/vector-2048/final.svg">实际 SVG</a> · '
        '<a href="reference-board.png">冻结输入参考板</a> · '
        '<a href="comparison/manifest.json">Manifest</a></p>',
        "<h2>完整手形：共同去白边裁剪，同尺度</h2><p>四列：旧 PNG／新 PNG／旧 SVG／新 SVG。"
        "两者均使用共同画布坐标裁剪，未分别缩放手形。</p>",
        '<img src="comparison/hands-same-scale.png" width="2000">',
        '<h2>完整画布：统一 1024 展示</h2><img src="comparison/same-display.png" width="3072">',
    ]
    for key, title in [
        ("long_outline", "长轮廓"),
        ("tip_turn", "指尖接触"),
        ("narrow_gap", "指间窄缝"),
        ("fine_marks", "细掌纹与腕纹"),
        ("junction_micro", "交汇与微孔"),
    ]:
        sections += [
            f"<h2>{html.escape(title)} · 固定区域同空间四倍</h2>",
            "<p>旧PNG ×4 nearest／新PNG ×2 nearest／旧SVG／新SVG。"
            "SVG 直接渲染到4096后裁剪；生成内容并非严格对应。</p>",
            f'<img src="comparison/regions/{key}-spatial4x.png">',
            "<details><summary>原生像素近看（1图像像素=1显示像素，足迹大小不同）</summary>",
            f'<p>1024:</p><img src="comparison/regions/{key}-native-1024.png">',
            f'<p>2048:</p><img src="comparison/regions/{key}-native-2048.png"></details>',
        ]
    sections += [
        "<h2>浏览器／Qt：相同蓝色 currentColor</h2>",
        "<p>存在抗锯齿差异，未见缺线；非完整交互验收。</p>",
        '<img src="comparison/browser/edge.png" width="1024">'
        '<img src="comparison/browser/qt.png" width="1024">',
        "<p>冻结 M02 先归一到1024；小孔回退边界仍有台阶。"
        "未改算法、默认UI或模型。输出只存本机。</p>",
    ]
    (OUT / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>M02-R actual results</title>'
        "<style>body{font-family:Segoe UI,sans-serif;margin:24px;color:#17212b}"
        "img{vertical-align:top}p{max-width:1000px;line-height:1.6}h2{margin-top:38px}</style>"
        + "\n".join(sections),
        encoding="utf8",
    )
    print(
        {
            k: {
                n: v[n] for n in ["subpaths", "cubic_commands", "line_commands", "bytes", "seconds"]
            }
            for k, v in results.items()
        }
    )


if __name__ == "__main__":
    main()
