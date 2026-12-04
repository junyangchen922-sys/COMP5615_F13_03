"""Assemble existing predictions and renders; never edits pose or mesh."""

import argparse
import html
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 24)
FINGERS = {
    "index": ([1, 2, 3], 320, "#e65100"),
    "middle": ([4, 5, 6], 443, "#009e73"),
    "ring": ([10, 11, 12], 554, "#0072b2"),
    "pinky": ([7, 8, 9], 671, "#cc79a7"),
    "thumb": ([13, 14, 15], 744, "#aa7700"),
}


def tile(image, title, width, height):
    # Upscale all full-photo panels identically; no model-specific framing.
    scale = min(width / image.width, height / image.height)
    im = image.convert("RGB").resize(
        (round(image.width * scale), round(image.height * scale)), Image.Resampling.LANCZOS
    )
    result = Image.new("RGB", (width, height + 56), "white")
    result.paste(im, ((width - im.width) // 2, 56 + (height - im.height) // 2))
    ImageDraw.Draw(result).text((12, 14), title, font=FONT, fill="black")
    return result


def montage(images, titles, output, width=800, height=800, columns=3):
    canvas = Image.new(
        "RGB", (width * columns, (height + 56) * ((len(images) + columns - 1) // columns)), "white"
    )
    for i, (im, title) in enumerate(zip(images, titles, strict=True)):
        canvas.paste(
            tile(im, title, width, height), (i % columns * width, i // columns * (height + 56))
        )
    canvas.save(output)


def main():
    p = argparse.ArgumentParser()
    for key in ["run", "photos", "visuals", "output"]:
        p.add_argument("--" + key, required=True)
    a = p.parse_args()
    run, photos, visuals, output = map(Path, [a.run, a.photos, a.visuals, a.output])
    output.mkdir(parents=True, exist_ok=False)
    rows = json.loads((run / "results.json").read_text())
    sections = []
    for row in rows:
        if row["status"] != "inferred_verified":
            continue
        name = Path(row["folder"]).as_posix()
        folder, pf, dest = run / name, photos / name, output / name
        dest.mkdir(parents=True)
        original = Image.open(folder.parent / "photo.png").convert("RGB")
        crop = Image.open(folder / "crop_256.png")
        projections = [Image.open(pf / f"{r}_overlay.png") for r in ["AH1", "AH2"]]
        outlines = [Image.open(pf / f"{r}_outline.png") for r in ["AH1", "AH2"]]
        montage(
            [original, *projections],
            ["Original photo", "AH1: predicted shape + pose", "AH2: same pose; betas = 0"],
            dest / "photo_comparison.png",
            height=650,
        )
        montage(
            [original, *outlines],
            ["Original photo", "AH1: projected contour", "AH2: projected contour"],
            dest / "outline_comparison.png",
            height=650,
        )
        montage(
            [original, crop, Image.open(folder / "network_192.png")],
            [
                "Original photo",
                "Actual 256 crop (left is flipped)",
                "Actual 192x256 backbone input",
            ],
            dest / "crop_evidence.png",
            height=650,
        )
        joints = []
        for route in ["AH1", "AH2"]:
            d = np.load(folder / f"{row['side']}_{route}.npz")
            im = original.copy()
            draw = ImageDraw.Draw(im)
            for ids, tip, color in FINGERS.values():
                pts = np.vstack([d["projected_joints"][[0, *ids]], d["projected_vertices"][tip]])
                draw.line([tuple(x) for x in pts], fill=color, width=2)
                for x, y in pts[1:]:
                    draw.ellipse((x - 2, y - 2, x + 2, y + 2), fill=color)
            joints.append(im)
            im.save(dest / f"{route}_diagnostic_joints.png")
        montage(
            [original, *joints],
            ["Original photo", "AH1: model joints (X-ray)", "AH2: model joints (X-ray)"],
            dest / "joint_projection.png",
            height=650,
        )
        # Copies only composed pixels, not original assets or models.
        rel = Path(name)
        sections.append(
            f"<section><h2>{html.escape(name)}</h2>"
            f"<p>逐手推理；未联合估计双手深度。彩色关节为模型输出诊断，未用于拟合。"
            f"食指橙，中指绿，无名指蓝，小指紫，拇指棕。</p>"
            + "".join(
                f'<figure><a href="{rel.as_posix()}/{file}">'
                f'<img src="{rel.as_posix()}/{file}"></a>'
                f"<figcaption>{label}</figcaption></figure>"
                for file, label in [
                    ("photo_comparison.png", "未经重定位的原图投影"),
                    ("outline_comparison.png", "轮廓回投"),
                    ("crop_evidence.png", "实际裁剪：左手先镜像成右手输入"),
                    ("joint_projection.png", "模型关节回投，仅诊断"),
                ]
            )
            + "".join(
                f'<figure><a href="../{visuals.name}/{name}/{file}">'
                f'<img src="../{visuals.name}/{name}/{file}"></a>'
                f"<figcaption>{label}</figcaption></figure>"
                for file, label in [
                    ("surface_comparison.png", "固定尺度三视图，上 AH1，下 AH2"),
                    ("intersections.png", "红色为相交面，不等于穿透深度"),
                    ("finger_inner_crop.png", "关节内侧，统一 2 倍"),
                    ("thumb_base_crop.png", "拇指根部，统一 2 倍"),
                    ("suspect_side_crop.png", "侧面可疑区域，统一 2 倍"),
                ]
            )
            + "</section>"
        )
    header = (
        '<!doctype html><html lang="zh"><meta '
        'charset="utf-8"><title>M01-AH '
        "实际推理对照</title><style>body{font:18px/1.65 system-ui;max-"
        "width:1600px;margin:32px auto;padding:24px;color:#203040}img{max-"
        "width:100%;height:auto}figure{margin:24px 0}section{border-"
        "top:2px solid #ddd;margin-"
        "top:40px}figcaption{color:#556}</style><h1>M01-AH · 完整 MANO "
        "参数直出</h1><p>真实照片 → 裁剪 → HaMeR → 完整 MANO 参数 → 原生网格。AH1 保留预测 "
        "shape；AH2 仅置 betas=0。不经过 21 "
        "点重建，不优化姿态，不修穿插。程序验证通过不等于自然性验收通过。</p><p>"
        "五只手均保留主要伸指／弯指分组；张手较清楚，E/F "
        "折叠区域仍有表面折角与相交。固定标准手形并未消除这些问题。相互遮挡的指端身份仍需人工确认。双手深度未知，不能据单手回投宣称接触正确"
        "。</p>"
    )
    (output / "index.html").write_text(header + "".join(sections) + "</html>", encoding="utf-8")
    (output / "contract.json").write_text(
        json.dumps(
            {
                "image_transform": "same full-photo fit for both routes; never per-mesh crop",
                "joint_overlay": "post-MANO output only; X-ray, no visibility claim",
                "publication_ready": False,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(output / "index.html")


if __name__ == "__main__":
    main()
