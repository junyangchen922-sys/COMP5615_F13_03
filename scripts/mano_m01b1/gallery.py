"""Local image-led review index; no external services or publication."""

import html
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(os.environ.get("MANO_B1_OUTPUT", ROOT / "output/mano-m01b1"))


def main():
    dest = OUT / "gallery"
    dest.mkdir(exist_ok=False)
    parts = [
        '<!doctype html><meta charset="utf-8"><title>M01-B1 review</title><style>body{font:18px/1.6 system-ui;margin:28px;color:#202a35}img{max-width:100%;height:auto;border:1px solid #ccd4dc}a{color:#075e96}section{margin:50px 0}p{max-width:1050px}.fail{color:#a5281c}summary{cursor:pointer;font-weight:bold}table{border-collapse:collapse}td,th{padding:8px;border:1px solid #ccd4dc}</style><h1>M01-B1 — 局部改善，组合候选不通过</h1><p class="fail">E 张手稳定性改善；F 已知漏检被识别，但碰撞优化出现更差屈曲与分支。所有图是真实原始候选，未获自然手形验收，不进入默认流程。点击图片可打开原尺寸。</p><p>固定相机、900px 单格、尺度不变。噪声显示也使用未扰动样本坐标。蓝色为原代理；红色为实际相交面。哈希不是备份，输出仅在本机。</p>'  # noqa: E501 -- literal HTML or audit text
    ]

    def image(path, title):
        href = "../" + path
        assert (dest / href).is_file(), href
        parts.append(
            f'<h3>{html.escape(title)}</h3><a href="{href}"><img loading="lazy" src="{href}" alt="{html.escape(title)}"></a>'  # noqa: E501 -- literal HTML or audit text
        )

    for case in [
        "E_05/01_left",
        "F_05/01_right",
        "E_05/00_right",
        "F_05/00_left",
        "open_A0/00_left",
    ]:
        root = (
            "target-visuals-v01"
            if case in ["E_05/01_left", "F_05/01_right"]
            else "sidecheck-visuals-v01"
        )
        parts.append(
            f"<section><h2>{case}</h2><p>四列：B-P 冻结／组合，B-H 冻结／组合。F 右 H、E 指向手 P 的组合结果拒绝。</p>"  # noqa: E501 -- literal review caption
        )
        image(f"{root}/{case}/photo.png", "原始照片")
        image(f"{root}/{case}/observations.png", "原始观测；不是用户编辑点")
        for view in ["palm", "side", "oblique", "photo"]:
            image(f"{root}/{case}/comparison_{view}.png", f"固定尺度 {view}")
        image(f"{root}/{case}/fingers_2x.png", "指部同倍率局部 2×")
        parts.append("<details><summary>全部独立消融和初始状态</summary>")
        for route in ["B-P", "B-H"]:
            image(
                f"{root}/{case}/{route}_all_arms.png", f"{route}: 冻结 / 仅稳定性 / 仅碰撞 / 组合"
            )
            for view in ["palm", "side", "oblique"]:
                image(f"{root}/{case}/initial_{route}_{view}.png", f"{route} 原始初始化 {view}")
        parts.append("</details></section>")
    image("target-visuals-v01/proxy_crop.png", "F 漏检：实际皮肤与旧小球同位置")
    for arm in ["stability", "collision", "combined"]:
        parts.append(f"<section><h2>{arm} — 相同扰动、编辑与保留样本</h2>")
        for case in ["E_05/01_left", "E_05/00_right"]:
            parts.append(f"<h3>{case}</h3>")
            for variant in ["noise_9110", "noise_9109", "drag_2", "noise_9212"]:
                parts.append(
                    f"<details><summary>{variant}: 旧未扰动 / 旧目标 / 新未扰动 / 新目标，上 P 下 H</summary>"  # noqa: E501 -- literal review caption
                )
                for view in ["palm", "side"]:
                    image(f"stress-visuals-{arm}-v01/{case}/{variant}_{view}.png", view)
                image(f"stress-visuals-{arm}-v01/{case}/{variant}_fingers_2x.png", "局部 2×")
                parts.append("</details>")
        for route in ["P", "FullPosePerturbed"]:
            image(
                f"stress-visuals-{arm}-v01/synthetic/{route}.png",
                "保留的非对称弯指；完整姿态扰动不是 HaMeR",
            )
        parts.append("</section>")
    parts.append(
        '<h2>复现材料</h2><p><a href="../summary.json">全部数字汇总</a> · <a href="../diagnosis.json">原始诊断</a> · <a href="../candidate-protocol.json">公共配置</a></p>'  # noqa: E501 -- literal HTML or audit text
    )
    (dest / "index.html").write_text("\n".join(parts), encoding="utf-8")


if __name__ == "__main__":
    main()
