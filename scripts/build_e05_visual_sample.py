"""Export the E_05 visual sample through the transactional SVG API, then regress E/F/M."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, replace

import cv2
import numpy as np
from diagnose_e05_visual_sample import ASSET, OUT, ROOT, data, diagnostics, raster
from fingerspelling_asset_generator.asset_manifest import (
    AssetExportOptions,
    AssetExportRequest,
    export_svg_asset,
)
from fingerspelling_asset_generator.illustration_fidelity import (
    prepare_fidelity_illustration,
)
from fingerspelling_asset_generator.svg_asset import SvgRenderOptions

from cv_experiment.pipeline import write_schema3_sample
from cv_experiment.schema3 import documents_from_skeleton


def label(im, text):
    top = np.full((42, im.shape[1], 3), 255, np.uint8)
    cv2.putText(top, text, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (30, 30, 30), 1, cv2.LINE_AA)
    return np.vstack([top, im])


def build():
    records = []
    # E front is generated and reviewed first; the other three entries are scoped regressions.
    for case, view in [
        ("E_05", "front"),
        ("E_05", "oblique"),
        ("F_05", "front"),
        ("M_05", "front"),
    ]:
        sk, old, cam = data(case)
        if view == "oblique":
            direction = np.asarray(cam.direction) + np.array([0.5, 0.15, 0])
            direction /= np.linalg.norm(direction)
            cam = replace(cam, direction=tuple(direction))
        key = case + "-" + view
        start = time.perf_counter()
        sample = prepare_fidelity_illustration(ASSET, sk, cam)
        duration = (time.perf_counter() - start) * 1000
        source = OUT / key / "source"
        metadata = {
            "review": {
                "status": "reviewed",
                "reviewed_at": None,
                "scope": "automated-visual-fixture-only",
            },
            "fixture_provenance": {
                "source": "illustration_golden/v2/" + case,
                "human_visual_acceptance": "rejected-phase45-new-sample-pending",
                "human_consultant_approved": False,
            },
        }
        documents = documents_from_skeleton(sk, metadata=metadata)
        if not source.exists():
            write_schema3_sample(documents, source)
        options = AssetExportOptions(
            "both",
            view,
            "NOASSERTION",
            "pending",
            None,
            "structure-first-v1",
            "illustration-golden-v2",
            illustration_profile="structure-first-v1",
            mesh_asset_version="opengameart-fps-arms-cc0-v2",
        )
        result = export_svg_asset(AssetExportRequest(source, sk, cam, options))
        svg = result.svg_path.read_text(encoding="utf8")
        raster(svg, OUT / (key + "-new.png"))
        old_art = __import__(
            "fingerspelling_asset_generator.line_art_renderer", fromlist=[""]
        ).project_mesh_line_art(sk, cam, *old)
        lr = __import__("fingerspelling_asset_generator.line_art_renderer", fromlist=[""])
        old_svg = lr.render_bezier_line_art_svg(
            old_art,
            SvgRenderOptions(
                key + "-before",
                "BSL " + sk.symbol,
                "Unchanged Phase 4.5 geometry at matching style widths",
                "both",
            ),
        )
        (OUT / (key + "-before.svg")).write_text(old_svg, encoding="utf8")
        raster(old_svg, OUT / (key + "-before.png"))
        records.append(
            {
                "sample": case,
                "view": view,
                "camera": asdict(cam),
                "scale_before": old_art.scale,
                "scale_after": sample.art.scale,
                "landmarks_unchanged": sample.pose.render_skeleton == sk,
                "mesh_asset": ASSET.asset_version,
                "prepare_ms": round(duration, 2),
                "svg_path": str(result.svg_path.relative_to(ROOT)),
                "svg_sha256": result.svg_sha256,
                "manifest_path": str(result.manifest_path.relative_to(ROOT)),
                "structure_counts": {side: len(paths) for side, paths in sample.structures.items()},
                "retarget_endpoint_error": sample.pose.max_endpoint_error_m,
            }
        )
        (OUT / (key + "-diagnostics.json")).write_text(
            json.dumps(sample.art.diagnostics, indent=2), encoding="utf8"
        )
        if case == "E_05" and view == "front":
            diagnostics(sk, old, cam, "original")
            diagnostics(sk, sample.meshes, cam, "sample", sample)
            # Final image is always re-read from the SVG returned by the actual export API.
            old_im = cv2.imread(str(OUT / (key + "-before.png")))
            new_im = cv2.imread(str(OUT / (key + "-new.png")))
            crop = (slice(450, 1200), slice(330, 1200))
            cv2.imwrite(str(OUT / "E_05-before-large.png"), old_im[crop])
            cv2.imwrite(str(OUT / "E_05-new-large.png"), new_im[crop])
            cv2.imwrite(
                str(OUT / "E_05-full-comparison.png"),
                np.hstack(
                    [
                        label(old_im[crop], "BEFORE / same camera, pose, scale, stroke"),
                        label(new_im[crop], "NEW / exported SVG, 3x raster"),
                    ]
                ),
            )
            tip = (slice(490, 660), slice(735, 925))
            folded = (slice(680, 880), slice(650, 845))
            sections = []
            for region, title in [(tip, "FINGERTIP CONTACT"), (folded, "FOLDED FINGERS")]:
                # Both sides use exactly the same crop and 2x zoom.
                a = cv2.resize(old_im[region], None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
                b = cv2.resize(new_im[region], None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
                sections.append(
                    np.hstack([label(a, title + " / BEFORE"), label(b, title + " / NEW")])
                )
            width = max(x.shape[1] for x in sections)
            cv2.imwrite(
                str(OUT / "E_05-contact-comparison.png"),
                np.vstack(
                    [
                        cv2.copyMakeBorder(
                            x,
                            0,
                            0,
                            0,
                            width - x.shape[1],
                            cv2.BORDER_CONSTANT,
                            value=(255, 255, 255),
                        )
                        for x in sections
                    ]
                ),
            )
        print(key, "exported", round(duration), "ms", records[-1]["structure_counts"], flush=True)
    rows = []
    for record in records[1:]:
        name = record["sample"] + "-" + record["view"]
        a = cv2.imread(str(OUT / (name + "-before.png")))[390:1260, 300:1290]
        b = cv2.imread(str(OUT / (name + "-new.png")))[390:1260, 300:1290]
        rows.append(np.hstack([label(a, name + " BEFORE"), label(b, name + " NEW")]))
    cv2.imwrite(str(OUT / "scoped-regression-comparison.png"), np.vstack(rows))
    report = {
        "profile": "structure-first-v1",
        "canvas": [512, 512],
        "raster": [1536, 1536],
        "outer_stroke": 2.8,
        "detail_stroke": 1.35,
        "new_structure_stroke": 1.8,
        "comparison_crop_svg": [110, 150, 400, 400],
        "reference_used_as_pose": False,
        "phase45_visual_acceptance": "rejected",
        "phase5_expansion": "paused",
        "sample_visual_acceptance": "pending",
        "source_review_scope": "automated-fixture-only; not human sign-off",
        "cases": records,
    }
    (OUT / "sample-report.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    reference = cv2.imread(str(ROOT / "output/phase45-visual-repair/reference-user-example.png"))
    if reference is not None:
        reference = cv2.resize(
            reference, (round(reference.shape[1] * 750 / reference.shape[0]), 750)
        )
        panel = np.full((750, 870, 3), 255, np.uint8)
        offset = (870 - reference.shape[1]) // 2
        panel[:, offset : offset + reference.shape[1]] = reference
        triptych = np.hstack(
            [
                label(panel, "STYLE REFERENCE / different gesture"),
                label(
                    cv2.imread(str(OUT / "E_05-before-large.png")), "BEFORE / fixed pose and scale"
                ),
                label(cv2.imread(str(OUT / "E_05-new-large.png")), "NEW / actual exported SVG"),
            ]
        )
        cv2.imwrite(str(OUT / "E_05-reference-before-after.png"), triptych)
    print("Saved", OUT)


if __name__ == "__main__":
    build()
