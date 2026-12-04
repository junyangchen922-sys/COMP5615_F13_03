"""Local evidence index and provenance inventory, no uploads or model copying."""

import argparse
import hashlib
import html
import json
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    args = parser.parse_args()
    root = Path(args.root)
    index = root / "index.html"
    manifest = root / "manifest.json"
    if index.exists() or manifest.exists():
        raise FileExistsError("Index/manifest exists; choose a new experiment root")
    parts = [
        """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>M01-A · MANO 原生验证</title><style>
body{font:18px/1.6 system-ui,sans-serif;color:#22303e;background:#f5f6f8;margin:0}
main{max-width:1500px;margin:auto;padding:36px}h1{font-size:32px}h2{margin-top:48px}
figure{margin:20px 0;background:white;padding:16px;border:1px solid #d9dde3}
img{display:block;max-width:100%;height:auto}a{color:#175bab}li{margin:7px 0}
.notice{padding:20px;background:#fff2e5;border-left:5px solid #c4792c}
.table{overflow:auto}table{border-collapse:collapse;background:white;width:100%}
td,th{text-align:left;border-bottom:1px solid #ddd;padding:9px;white-space:nowrap}
small{color:#5d6873}</style><main><h1>M01-A：MANO 原生手形验证</h1>
<p class="notice"><strong>B：资产可读，但大屈曲存在明确局部问题。</strong>
先处理局部问题，不进入 M01-B。程序与接口检查通过，不等于自然手形验收通过。</p>
<p>使用实际左右 MANO 原生资产、固定 beta=0。无照片识别、无 21 点重建、无图片生成。
所有完整图相机和尺度固定；蓝色骨架为 X-ray 注释。点击图片打开原尺寸。</p>"""
    ]
    panels = [
        (
            "关键证据",
            "key_evidence.png",
            "张手、单指弯曲与拇指候选具有可读结构；右下红色面显示孤立 PIP 大屈曲失败。",
        ),
        (
            "局部失败：65° / 85° / 原生平均轴 85°",
            "isolated_pip_failure_crop.png",
            "同倍率；左为明暗，中为平面法线显示，右为相交面。85°两种轴都确认实际穿越。",
        ),
        (
            "拇指根部",
            "thumb_base_crop.png",
            "固定区域 2×：张手、对掌候选、拇指深弯。网格与表面一一对应。",
        ),
        (
            "指根",
            "finger_roots_crop.png",
            "固定区域 2×：张手、单食指深弯、松拳。没有手工修图或修改顶点。",
        ),
        (
            "握拳设置前后：均未验收",
            "fist_setting_comparison.png",
            "v01 爪形与 v02 收拢候选。角度设置修改没有解决表面问题，v02 新增接触相交。",
        ),
        (
            "握拳接触局部",
            "fist_contact_crop.png",
            "原图和网格同时保留；不能因手指看似靠拢就认为接触正确。",
        ),
        (
            "左右手对照",
            "left_right.png",
            "分别使用 MANO_LEFT / RIGHT。beta=0 下几何镜像一致；非零 shape 尚有已知疑点。",
        ),
    ]
    for title, filename, caption in panels:
        url = f"evidence-v01/{filename}"
        parts.append(
            f'<h2>{title}</h2><p>{caption}</p><figure><a href="{url}">'
            f'<img loading="lazy" src="{url}" alt="{title}"></a></figure>'
        )
    parts.append(
        "<h2>所有动作：完整姿态与掌／背／侧视图</h2><p>每项同时保存三个固定视角的"
        "明暗与网格图。单张图 900×900，无逐动作缩放。所有姿态均为参数候选，不是真人真值。</p>"
    )
    for folder, views in [
        ("actions-v01", "action-views-v01"),
        ("closure-v02", "closure-views-v02"),
        ("local-fold-v01", "local-fold-views-v01"),
    ]:
        parts.append(
            f'<h3>{folder}</h3><div class="table"><table><tr><th>动作</th>'
            "<th>完整图</th><th>掌面</th><th>手背</th><th>侧面</th><th>参数</th></tr>"
        )
        for path in sorted((root / folder).glob("*.npz")):
            name = html.escape(path.stem)
            links = [
                f'<a href="{views}/{name}_{v}.png">{v}</a>'
                for v in ("views", "palm", "back", "side")
            ]
            parts.append(
                f"<tr><td>{name}</td>"
                + "".join(f"<td>{x}</td>" for x in links)
                + f'<td><a href="{folder}/{name}.json">完整姿态 JSON</a></td></tr>'
            )
        parts.append("</table></div>")
    parts.append("<details><summary>关节正负 10°方向扫描（两只手）</summary><ul>")
    for path in sorted((root / "scan-views-v01").glob("*_views.png")):
        parts.append(f'<li><a href="scan-views-v01/{path.name}">{path.stem}</a></li>')
    parts.append("</ul></details><h2>来源与复现</h2><ul>")
    for name in (
        "audit-v01/audit.json",
        "verification-v01.json",
        "closure-verification-v01.json",
        "local-verification-v01.json",
        "local-fold-intersections-v02.json",
        "protection.json",
        "manifest.json",
    ):
        parts.append(f'<li><a href="{name}">{name}</a></li>')
    parts.append("""</ul><p>模型：Romero / Tzionas / Black，Max Planck。
本地许可用途受限，模型、几何、图像未上传。详细结论与运行步骤见项目文档。</p>
<p><strong>已在 M01-A 停止。</strong>没有切换默认资产、修改 UI、求解器或生产 SVG。</p>
</main></html>""")
    index.write_text("\n".join(parts), encoding="utf-8")
    repo = Path(__file__).resolve().parents[2]
    code = list(Path(__file__).parent.glob("*.py")) + [Path(__file__).with_name("README.md")]
    code += [repo / "docs/demo/MANO_M01A_NATIVE_VALIDATION_2026-09-09.md"]
    report = {
        "experiment": "M01-A",
        "result": "B",
        "publication_ready": False,
        "assets": json.loads((root / "audit-v01/audit.json").read_text())["files"],
        "asset_location": "external, supplied by --models or MANO_MODEL_DIR; not copied",
        "source": "https://mano.is.tue.mpg.de/",
        "licence": "Restricted MANO licence; no redistribution or product approval inferred",
        "version_identification": "local package v1.2 label; no official package checksum obtained",
        "code_sha256": {str(p.relative_to(repo)).replace("\\", "/"): digest(p) for p in code},
        "artifacts": {
            str(p.relative_to(root)).replace("\\", "/"): {
                "bytes": p.stat().st_size,
                "sha256": digest(p),
            }
            for p in sorted(root.rglob("*"))
            if p.is_file()
        },
        "storage": "Local ignored output only, not committed or uploaded",
        "units": "Native coordinates retained; metre interpretation consistent with MANO tooling",
        "visual_acceptance": "Not passed for deep flexion / fist; no default switch",
    }
    manifest.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(index)
    print("Inventoried artifacts:", len(report["artifacts"]))


if __name__ == "__main__":
    main()
