"""Same-scale large evidence boards and a local review page."""

from freeze import *
from PIL import Image, ImageDraw, ImageFont
import shutil, html

V = P / "visuals"
V.mkdir(exist_ok=True)
FONT = "C:/Windows/Fonts/msyh.ttc"


def board(name, items, box, columns=2, factor=1.6, foot=""):
    width = round((box[2] - box[0]) * factor)
    height = round((box[3] - box[1]) * factor)
    rows = (len(items) + columns - 1) // columns
    image = Image.new("RGB", (columns * (width + 24) + 24, rows * (height + 80) + 72), "#edf1f5")
    draw = ImageDraw.Draw(image)
    for i, (label, path) in enumerate(items):
        x = 24 + (i % columns) * (width + 24)
        y = 18 + (i // columns) * (height + 80)
        draw.text((x, y), label, font=ImageFont.truetype(FONT, 23), fill="#173044")
        im = (
            Image.open(path)
            .convert("RGB")
            .crop(box)
            .resize((width, height), Image.Resampling.LANCZOS)
        )
        image.paste(im, (x, y + 43))
    draw.text((24, image.height - 47), foot, font=ImageFont.truetype(FONT, 20), fill="#3b4c59")
    image.save(V / (name + ".png"))


source = ROOT / "output/pose-depth-illustration/real/E_05/render-only"
before = P / "before"
before.mkdir(exist_ok=True)
for name in [
    "shaded.png",
    "structure.svg",
    "structure.png",
    "final.svg",
    "final.png",
    "pose.npz",
    "manifest.json",
]:
    dst = before / name
    if not dst.exists():
        shutil.copy2(source / name, dst)
    assert sha(dst) == sha(source / name)
shutil.copy2(source / "shaded.png", P / "shaded.png")
box = (245, 322, 738, 809)
board(
    "E-before-after",
    [("修改前：上一轮实际 SVG", before / "final.png"), ("本轮候选：实际 SVG", P / "final.png")],
    box,
    factor=1.9,
    foot="同一完整姿态、网格、相机与尺度；仅等倍率裁去空白。视觉仍有未解决项。",
)
board(
    "E-layers",
    [
        ("1 明暗手模（输入未变）", P / "shaded.png"),
        ("2 仅外轮廓（路径未变）", P / "outline.png"),
        ("3 外轮廓＋可见结构线", P / "structure.png"),
        ("4 表面提示后的实际 SVG", P / "final.png"),
    ],
    box,
    factor=1.45,
    foot="三维穿插未修正；标准表面提示不代表照片纹理，也不证明接触正确。",
)
for name, box in [
    ("fold", (390, 420, 558, 560)),
    ("palm", (539, 480, 710, 645)),
    ("tip", (488, 329, 590, 423)),
]:
    board(
        "E-" + name,
        [
            ("同一明暗区域", P / "shaded.png"),
            ("修改前", before / "final.png"),
            ("本轮候选", P / "final.png"),
        ],
        box,
        columns=3,
        factor=3.5,
        foot="所有列使用同一裁切坐标与放大倍率；请检查短线、终止和手形解释是否合理。",
    )
board(
    "E-intersection-evidence",
    [
        ("原明暗表面", P / "shaded.png"),
        ("红色：实际三角面相交投影", P / "intersection-locations.png"),
    ],
    (390, 420, 558, 560),
    factor=4,
    foot="红色是网格相交证据，并非接触成功。实际表面交界与三维缺陷分别记录；没有修改穿插或推断正确接触。",
)
board(
    "E-boundary-policy",
    [
        ("省略相交区交界的版本", P / "structure-conservative.png"),
        ("忠实表示当前可见表面", P / "structure.png"),
        ("绿色可见指缘／红色三维相交", P / "boundary-provenance.png"),
    ],
    (390, 420, 558, 560),
    columns=3,
    factor=3.5,
    foot="第二列不是接触已修复；仅描出当前可见的几何交界，没有跨遮挡或无依据续线。",
)

for view, title in [("palm", "掌面"), ("back", "背面"), ("oblique", "斜视")]:
    dest = P / "checks" / view
    old = ROOT / "output/pose-depth-illustration/fixed" / view
    board(
        "check-" + view,
        [
            (title + "：已有完整姿态明暗图", dest / "shaded.png"),
            ("修改前", old / "final.png"),
            ("本轮同规则", dest / "final.png"),
        ],
        (197, 350, 785, 817),
        columns=3,
        factor=1.25,
        foot="已有单食指协调弯曲 40° 完整姿态；不是自动识别结果，不是产品姿态模板。",
    )

body = [
    "<h1>固定 E：线稿可读性实验</h1><p>默认 UI、模型、姿态和生产导出未改。掌背提示与部分折叠指缘连续性改善；当前表面交界含已标记的三维相交，不能视为接触或视觉通过。</p>",
    '<p><a href="final.svg">打开实际最终 SVG</a> · <a href="structure.svg">无皮肤细节 SVG</a> · <a href="outline.svg">仅外轮廓</a> · <a href="manifest.json">Manifest／逐曲线诊断</a> · <a href="input-lock.json">输入哈希</a> · <a href="browser-check/results.json">Qt／浏览器对照</a></p>',
]
for title, files in [
    ("E 同尺度完整大图", ["E-before-after", "E-layers"]),
    ("折叠手指、掌部和指尖局部", ["E-fold", "E-palm", "E-tip"]),
    ("三维问题单独列账", ["E-intersection-evidence", "E-boundary-policy"]),
    ("同规则小范围检查", ["check-palm", "check-back", "check-oblique"]),
]:
    body.append("<h2>" + title + "</h2>")
    for f in files:
        body.append(f'<a href="visuals/{f}.png"><img src="visuals/{f}.png" alt="{f}"></a>')
body.append(
    "<h2>具体缺失原因</h2><ul><li>折叠中指／无名指：交线含真实网格相交；只沿当前可见表面的切换绘制，红色来源图明确标出，不能算作正确接触。</li><li>贴近轮廓的细线：外轮廓优先，避免重叠加黑。</li><li>隐藏或近侧向指甲：局部朝向、深度和片段完整性筛选；不强行输出。</li><li>连续皮肤上的区域分界：经网格连通性核查后不画成接缝。</li><li>原生鱼际凹槽：网格未改；新增鱼际弧线只作标准掌面提示，不能认作凹槽已修复。</li></ul><p>currentColor；publication_ready=false；实际 SVG 无 clipPath；无生产回退和默认切换。</p>"
)
(P / "index.html").write_text(
    '<!doctype html><html lang="zh"><meta charset="utf-8"><title>固定 E 线稿对照</title><style>body{font:18px system-ui;margin:32px;color:#193348;background:#f5f7fa;line-height:1.7}img{display:block;max-width:100%;height:auto;margin:24px 0;border:1px solid #ccc}a{color:#075e88}h2{margin-top:42px}</style>'
    + "".join(body),
    encoding="utf8",
)
(P / "before" / "hashes.json").write_text(
    json.dumps(
        {f.name: sha(f) for f in before.iterdir() if f.is_file() and f.name != "hashes.json"},
        indent=2,
    ),
    encoding="utf8",
)
print("large boards and review page ready", flush=True)
