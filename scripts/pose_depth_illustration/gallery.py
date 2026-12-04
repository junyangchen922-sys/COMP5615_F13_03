from depth import *
import html

P = OUTPUT
sections = [
    (
        "真实 E：只改渲染，姿态完全不变",
        "不是新求解结果。旧 SVG / 新结构线 / 新细节。掌背提示出现，但折叠指缘仍需改善。",
        ["E-full-illustration.png", "E-fold.png", "E-palm.png", "E-nail.png"],
    ),
    (
        "真实输入的深度候选",
        "E：移除默认腕 Z 后的完整同尺度姿态对照。F：按来源顺序约束的联合候选，因大间隙仍不采用。M：未编造局部深度标签。",
        ["E-full-pose.png", "F-source-order.png", "F-depth.png", "M-depth.png"],
    ),
    (
        "固定原生完整姿态：隔离插画问题",
        "已有单食指协调弯曲 40° 完整变换；不是照片识别，也不是产品手势模板。每个视图的明暗/结构/最终 SVG 完全同姿态同相机。",
        [
            "fixed-palm.png",
            "fixed-oblique.png",
            "fixed-back.png",
            "fixed-fold.png",
            "fixed-nail.png",
        ],
    ),
    (
        "原生鱼际缺陷与有限权重候选",
        "单独账目：复用已有原生权重候选，非 C 新错误。正面/斜视均仍有凹槽和结构线问题；不采用。",
        ["native-defect-palm.png", "native-defect-oblique.png"],
    ),
]
body = [
    '<p><a href="../pose-phase2a/results/E_05/input.jpg">E 原始照片</a> · <a href="real/E_05/input-audit.json">输入来源与坐标记录</a></p>',
    "<h1>深度分支与插画表达：独立验证</h1><p>实验实现完成；视觉仍未达标。默认 UI、模型、生产出口不变。图片可点击打开原尺寸。</p>",
]
for title, note, files in sections:
    body.append("<section><h2>" + title + "</h2><p>" + note + "</p>")
    for f in files:
        body.append(f'<a href="visuals/{f}"><img src="visuals/{f}" alt="{f}"></a>')
    body.append("</section>")
body.append("<h2>实际文件与核查</h2><ul>")
for f in sorted(P.rglob("manifest.json")):
    if "browser-check" in str(f):
        continue
    rel = f.relative_to(P).as_posix()
    body.append(f'<li><a href="{rel}">{html.escape(rel)}</a>')
    for style in ["structure", "final"]:
        svg = f.parent / (style + ".svg")
        if svg.exists():
            body.append(f' · <a href="{svg.relative_to(P).as_posix()}">{style}.svg</a>')
    body.append("</li>")
for f in [
    "nail-candidate/manifest.json",
    "standard-curves.json",
    "real-summary.json",
    "real/F_05/ordinal-depth.json",
    "real/F_05/joint-depth.json",
    "browser-check/results.json",
    "verification.json",
]:
    body.append(f'<li><a href="{f}">{f}</a></li>')
body.append(
    "</ul><p>右拇指指甲吸附失败已记录；无相邻手指回退。currentColor，publication_ready=false。工程检查不能替代视觉验收。</p>"
)
(P / "index.html").write_text(
    '<!doctype html><html lang="zh"><meta charset="utf-8"><title>独立姿态与插画验证</title><style>body{font:18px system-ui;margin:32px;color:#183249;background:#f7f8fa}section{margin:38px 0}img{display:block;background:white;max-width:100%;height:auto;margin:20px 0;border:1px solid #ddd}a{color:#146294}p{line-height:1.6}li{margin:10px}</style>'
    + "".join(body),
    encoding="utf8",
)
