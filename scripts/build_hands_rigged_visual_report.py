"""Assemble visual evidence from real exports; never edit the SVG strokes."""

import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "output/hands-rigged-comparison"
OUT = BASE / "visual-comparison"
OUT.mkdir(exist_ok=True)
CROP = (300, 390, 1290, 1320)
MODELS = [
    ("fps", "fps-shared-pipeline", "FPS Arms / repaired pipeline"),
    ("candidate", "candidate-runtime", "Hands Rigged / same pipeline"),
]
CASES = ["E_05-front", "E_05-oblique", "F_05-front", "M_05-front"]


def im(path, crop=None):
    a = Image.open(path).convert("RGBA")
    white = Image.new("RGBA", a.size, "white")
    white.alpha_composite(a)
    result = white.convert("RGB")
    return result.crop(crop) if crop else result


def title(image, text):
    canvas = Image.new("RGB", (image.width, image.height + 44), "white")
    canvas.paste(image, (0, 44))
    ImageDraw.Draw(canvas).text((12, 14), text, fill="black")
    return canvas


def row(images):
    canvas = Image.new(
        "RGB", (sum(x.width for x in images), max(x.height for x in images)), "white"
    )
    x = 0
    for image in images:
        canvas.paste(image, (x, 0))
        x += image.width
    return canvas


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


for case in CASES:
    clay = []
    for model, folder, label in MODELS:
        shade = im(BASE / "blender-fixed-camera-v2" / f"{case}-{model}.png", CROP)
        shade.save(OUT / f"{case}-{model}-clay-large.png")
        clay.append(title(shade, label + " / Blender clay"))
        panels = [
            title(im(BASE / folder / f"{case}-skeleton.png", CROP), "1. Same input skeleton"),
            title(shade, "2. Deformed mesh / Blender, fixed camera"),
            title(
                im(BASE / folder / f"{case}-outline.png", CROP),
                "3. Visible contour + structure / no skin details",
            ),
            title(im(BASE / folder / f"{case}-actual-qt.png", CROP), "4. Actual exported SVG / Qt"),
        ]
        top = row(panels[:2])
        bottom = row(panels[2:])
        board = Image.new("RGB", (top.width, top.height + bottom.height), "white")
        board.paste(top, (0, 0))
        board.paste(bottom, (0, top.height))
        board.save(OUT / f"{case}-{model}-four-layers.png")
    row(clay).save(OUT / f"{case}-blender-clay-comparison.png")
    for suffix in ("actual-qt", "outline"):
        pair = row(
            [
                title(im(BASE / folder / f"{case}-{suffix}.png", CROP), label)
                for _, folder, label in MODELS
            ]
        )
        pair.save(OUT / f"{case}-{suffix}-comparison.png")
    for crop, name in [
        ((710, 465, 960, 705), "fingertip"),
        ((610, 650, 870, 915), "folded"),
        ((590, 865, 1120, 1315), "palm-wrist"),
    ]:
        pair = row(
            [
                title(
                    im(BASE / folder / f"{case}-actual-qt.png", crop).resize(
                        ((crop[2] - crop[0]) * 2, (crop[3] - crop[1]) * 2)
                    ),
                    label,
                )
                for _, folder, label in MODELS
            ]
        )
        pair.save(OUT / f"{case}-{name}-2x.png")
for preset in ("open", "fist"):
    row(
        [
            title(im(BASE / "deformation-checks" / preset / model / "actual-qt.png", CROP), label)
            for model, _, label in MODELS
        ]
    ).save(OUT / f"{preset}-svg-comparison.png")
    row(
        [
            title(im(BASE / "blender-fixed-camera-v2" / f"{preset}-{model}.png", CROP), label)
            for model, _, label in MODELS
        ]
    ).save(OUT / f"{preset}-clay-comparison.png")
    row(
        [
            title(im(BASE / "blender-fixed-camera-v2" / f"{preset}-{key}.png", CROP), label)
            for key, label in [
                ("native", "Native evaluated deform matrices"),
                ("candidate", "Same 21 landmarks / runtime retarget"),
            ]
        ]
    ).save(OUT / f"{preset}-native-runtime-comparison.png")
    # Same fixed rectangle and enlargement on both native and runtime renders.
    crop = (415, 610, 750, 980)
    row(
        [
            title(
                im(BASE / "blender-fixed-camera-v2" / f"{preset}-{key}.png", crop).resize(
                    (670, 740)
                ),
                label,
            )
            for key, label in [("native", "Native / 2x"), ("candidate", "Runtime / 2x")]
        ]
    ).save(OUT / f"{preset}-native-runtime-2x.png")
rows = []
for model, folder, _label in MODELS:
    run = json.loads((BASE / folder / "run.json").read_text(encoding="utf8"))
    for record in run["cases"]:
        manifest = BASE / folder / record["manifest"]
        asset = json.loads(manifest.read_text(encoding="utf8"))["assets"][0]
        rows.append(
            {
                "model": model,
                "sample": record["sample"],
                "source_hashes": record["source_sha256"],
                "svg": str((BASE / folder / record["svg"]).relative_to(BASE)),
                "manifest": str(manifest.relative_to(BASE)),
                "manifest_sha256": sha(manifest),
                "svg_sha256": record["svg_sha256"],
                "camera": record["camera"],
                "scale": record["scale"],
                "export_ms": record["single_run_export_ms"],
                "fallback": asset["presentation"]["fallback_used"],
                "publication_ready": asset["publication_ready"],
            }
        )
for name in CASES:
    left, right = [r for r in rows if r["sample"] == name]
    assert left["source_hashes"] == right["source_hashes"]
    assert left["camera"] == right["camera"] and left["scale"] == right["scale"]
manifest = {
    "schema": "hands-rigged-candidate-experiment/1.0",
    "decision": "C",
    "decision_scope": "No consistent SVG gain with original geometry and shared pipeline.",
    "human_visual_acceptance": "pending; default asset unchanged",
    "publication_ready": False,
    "pipeline_snapshot": "comparison-pipeline-v2/snapshot.json",
    "previous_snapshot": "frozen-baseline/snapshot.json",
    "candidate_asset_manifest_sha256": sha(
        ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1/asset_manifest.json"
    ),
    "provenance": "candidate-provenance.json",
    "native_equivalence": "native-equivalence-final.json",
    "shared_deformation_tests": "deformation-checks/report.json",
    "browser_test": "browser-check/report.json",
    "normalization": "Uniform MCP span 0.085m; native forearms and left/right shape retained.",
    "details": "Shared short accents; no authored curves; anchors use candidate topology.",
    "native_quad_triangulation": "Fixed diagonals; fist changes 22 L / 34 R rows.",
    "cases": rows,
}
(BASE / "experiment-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
provenance = json.loads((BASE / "candidate-provenance.json").read_text(encoding="utf8"))
provenance.update(
    source_file="D:/Edge涓嬭浇/Hands Rigged.zip",
    source_sha256=sha(
        ROOT / "output/hand-model-candidates/blendswap-hands-rigged/Hands Rigged.zip"
    ),
    blend_sha256=sha(
        ROOT
        / "output/hand-model-candidates/blendswap-hands-rigged/extracted/Hands + armature.blend"
    ),
    embedded_license="CC0-1.0 in 92895 - LICENSE.html; embedded text also allows free use",
    legacy_asset_id="92895",
    legacy_title="Human Hands with armature",
    acquisition_status="downloaded by user; archive inspected and retained",
    candidate_converted=True,
    candidate_visual_decision="C - not recommended as default under current comparison conditions",
)
(BASE / "candidate-provenance.json").write_text(
    json.dumps(provenance, indent=2, ensure_ascii=False), encoding="utf8"
)
print("VISUAL_EVIDENCE_COMPLETE")
