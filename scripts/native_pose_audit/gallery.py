"""Build a local image-first audit gallery and separate stage timing summary."""

import html
import json
import sys
from pathlib import Path

import numpy as np

P = Path(sys.argv[1]).resolve()
boards = P / "boards"


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def im(path, label):
    rel = path.relative_to(P).as_posix()
    return f'<figure><figcaption>{html.escape(label)}</figcaption><a href="{rel}"><img loading="lazy" src="{rel}" alt="{html.escape(label)}"></a><p><a href="{rel}">打开原尺寸图片</a></p></figure>'


parts = [
    """<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Hands Rigged 原生姿态审计</title><style>body{max-width:1700px;margin:32px auto;padding:0 24px;font:18px/1.65 system-ui;color:#20252b;background:#f7f8fa}h1,h2{line-height:1.3}figure{background:white;padding:16px;margin:24px 0}img{display:block;width:auto;max-width:100%;height:auto}figcaption{font-weight:600;margin-bottom:12px}a{color:#175ba8}table{border-collapse:collapse;background:white}td,th{padding:10px 18px;border:1px solid #ddd}.notice{padding:18px;background:#fff0cd}details{margin:20px 0}code{overflow-wrap:anywhere}</style><h1>Hands Rigged 原生控制与姿态来源审计</h1><p class="notice">测试方向已修正；自然手形视觉验收未通过。原 C 保持冻结，C_axis_sign_probe 仅用于诊断。默认 UI、默认模型与历史 SVG 未改动。</p><p>本页明暗图来自 Blender 实际求值的网格，使用统一 VTK 灯光与相机。每张图可点击查看原尺寸。所有姿态均有完整数据，不是生成式图片或手工描修。</p>"""
]
for name, label in [
    ("pose-fix-side.png", "首先看方向：旧压力姿态 / 原生掌侧候选；固定侧面"),
    ("pose-fix-palm-region.png", "同倍率掌侧：深槽减轻，但拇指根部与指根仍不自然"),
    ("historical-ABC-palm-region.png", "旧 fist 的 A / B_structure / C 同区域"),
    (
        "fist-palmar-100-ABC-palm.png",
        "新原生候选：A / B_structure / 冻结 C / 仅修正屈曲符号的 C 探针",
    ),
]:
    parts.append(im(boards / name, label))
parts.append(
    "<h2>原生姿态：张手、逐级弯指、逐级对掌、握拳候选</h2><p>front 是固定规范坐标方向，不保证是掌面；额外提供 palm 反向视图。右手掌侧为 palm，左手掌侧为 front。所有路线不单独调整相机或对齐结果。</p>"
)
for side in ["right", "left"]:
    for group in ["index", "opposition", "fist"]:
        parts.append(
            im(boards / (side + "-" + group + "-sequence.png"), side + "：" + group + " 逐级检查")
        )
    parts.append(
        im(
            boards / (side + "-native-fist-views.png"),
            side + " 握拳候选：front / oblique / side / palm",
        )
    )
    parts.append(
        im(
            boards
            / (side + "-native-" + ("palm" if side == "right" else "front") + "-wire-region.png"),
            side + " 基础控制笼局部：张手 / 对掌 / 握拳；并非细分后全部边",
        )
    )
parts.append("<h2>最小消融：单改符号、保体积、拇指运动分配</h2>")
for view in ["side", "palm"]:
    p = boards / ("sign-only-" + view + ".png")
    if p.exists():
        parts.append(im(p, "旧姿态 / 只反转四指方向 / 原生局部姿态修正；" + view))
    parts.append(
        im(
            boards / ("volume-" + view + "-region.png"),
            "同姿态：原生 LBS / Blender Preserve Volume；" + view,
        )
    )
    parts.append(
        im(
            boards / ("thumb-distribution-" + view + ".png"),
            "减少根部运动、增加下一节运动；仍有带状褶皱；" + view,
        )
    )
parts.append(
    '<h2>补充：握拳候选仍有相交</h2><p>原生握拳候选检测到跨指区域三角面相交；保体积和小幅侧摆调整均未消除。不能把 C 的低残差视作自然姿态验收。</p><p><a href="native-intersections.json">有限相交诊断</a> · <a href="contact-check-intersections.json">补充侧摆检查</a></p>'
)
if (P / "boards/contact-check-palm.png").exists():
    parts.append(
        im(P / "boards/contact-check-palm.png", "小范围原生侧摆/拇指调整仍未达标，保留失败证据")
    )
parts.append("<h2>逐姿态完整文件</h2>")
for root in [
    "corrected",
    "rigid-control",
    "sweeps",
    "legacy-native",
    "sign-only",
    "distributed",
] + (["contact-check"] if (P / "contact-check").exists() else []):
    m = read(P / root / "manifest.json")
    parts.append(
        f'<details><summary>{root}：{len(m["recipes"])} 个姿态</summary><p><a href="{root}/native-review.blend">完整 Blender 审阅副本（按时间轴标记切换）</a> · <a href="{root}/manifest.json">原生 Manifest</a></p><ul>'
    )
    for r in m["recipes"]:
        n = r["id"]
        parts.append(
            f'<li>{html.escape(n)} · <a href="{root}/{n}/full-pose.json">全部控制骨与完整矩阵</a>'
        )
        for side in ["right", "left"]:
            parts.append(f' · <a href="{root}/{n}/{side}.npz">{side} 网格数据</a>')
            for view in ["front", "oblique", "side", "palm"]:
                rel = f"{root}/{n}/registered-images/{side}/{view}.png"
                if (P / rel).exists():
                    parts.append(f' · <a href="{rel}">{side}/{view}</a>')
        parts.append("</li>")
    parts.append("</ul></details>")
parts.append(
    "<h2>分阶段耗时与失败保留</h2><p>单位秒，按该次运行样本统计。原生求值包含细分、基础笼求值及保存；它不能与纯求解时间直接比较。没有将渲染耗时当作求解成本。</p>"
)
timings = {}
failures = {}
for group in ["comparison-v2", "rigid-comparison"]:
    summary = read(P / group / "summary.json")
    for case, m in summary.items():
        for route, r in m["routes"].items():
            for key in ["solve_seconds", "skin_seconds", "render_seconds"]:
                for value in r.get(key, {}).values():
                    timings.setdefault(group + "/" + route + "/" + key, []).append(value)
            if "status" in r:
                failures[group + "/" + case + "/" + route] = r["status"]
rows = []
for k, v in timings.items():
    rows.append({"stage": k, "n": len(v), "median_s": float(np.median(v)), "max_s": float(max(v))})
(P / "timing-summary.json").write_text(json.dumps(rows, indent=2), encoding="utf8")
parts.append(
    "<table><tr><th>实验 / 路线 / 阶段</th><th>次数</th><th>中位数</th><th>最大值</th></tr>"
)
for r in rows:
    parts.append(
        f"<tr><td>{r['stage']}</td><td>{r['n']}</td><td>{r['median_s']:.4f}</td><td>{r['max_s']:.4f}</td></tr>"
    )
parts.append(
    '</table><p><a href="timing-summary.json">耗时 JSON</a> · <a href="stage-evidence.json">原生提取等价性、缩放与区域压缩诊断</a> · <a href="native-audit.json">原生控制器、约束及权重审计</a></p>'
)
for root in ["comparison-v2", "rigid-comparison"]:
    parts.append(f"<details><summary>{root} 的全部 A/B/C 结果</summary>")
    for folder in sorted((P / root).glob("*/manifest.json")):
        name = folder.parent.name
        parts.append(
            f'<h3>{name}</h3><p><a href="{root}/{name}/manifest.json">状态、误差与独立耗时</a></p>'
        )
        for route in ["A_native", "B_default", "B_structure", "C_locked", "C_axis_sign_probe"]:
            for side in ["right", "left"]:
                for view in ["front", "oblique", "side", "palm"]:
                    rel = f"{root}/{name}/{route}/{side}/{view}.png"
                    parts.append(f'<a href="{rel}">{route}/{side}/{view}</a> · ')
    parts.append("</details>")
parts.append(
    "<p>original author scale 1.097131 保留在 corrected；rigid-control 仅用于隔离形状差异。sweeps 中早期 images 未统一整体摆放，不用于比较；本页仅链接 registered-images。comparison/ 是首次发现缩放拒绝后的中止诊断，正式结果为 comparison-v2 与 rigid-comparison。publication_ready=false。</p></html>"
)
(P / "index.html").write_text("".join(parts), encoding="utf8")
