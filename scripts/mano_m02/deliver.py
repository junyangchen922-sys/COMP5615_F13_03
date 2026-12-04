"""Build review boards from actual preserved outputs; never generate substitute imagery."""

import html
import shutil
import subprocess

from common import OUT, ROOT, fresh, qt_render, read, save, sha
from PIL import Image, ImageDraw, ImageFont

FONT = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 26)


def board(items, destination):
    images = [(Image.open(path).convert("RGB"), label) for path, label in items]
    height = max(im.height for im, _ in images)
    canvas = Image.new("RGB", (sum(im.width for im, _ in images), height + 64), "white")
    draw = ImageDraw.Draw(canvas)
    x = 0
    for im, label in images:
        canvas.paste(im, (x, 64))
        draw.text((x + 12, 18), label, font=FONT, fill="black")
        x += im.width
    canvas.save(destination)


def main():
    dest = fresh(OUT / "final-v01")
    sections = []
    for case in ("open", "point", "stress"):
        frozen = OUT / "frozen-v01" / case
        direct = OUT / "direct-v03" / case
        board(
            [
                (frozen / "photo.png", "Photo crop (includes context)"),
                (direct / "shaded.png", "Frozen MANO - geometry unchanged"),
                (direct / "04-final.png", "M02-V SVG - no validated skin details"),
            ],
            dest / (case + "-comparison.png"),
        )
        board(
            [
                (direct / "shaded.png", "Frozen shaded surface"),
                (direct / "01-outer.png", "1. Outer contour"),
                (direct / "02-structure.png", "2. Visible structure"),
                (direct / "04-final.png", "3/4. Final - skin details unavailable"),
            ],
            dest / (case + "-layers.png"),
        )
        crop = read(frozen / "manifest.json")["detail_crop_1024"]
        parts = []
        for source, label in [
            (direct / "shaded.png", "Same frozen geometry"),
            (direct / "04-final.png", "Actual SVG, same region"),
        ]:
            target = dest / (case + "-" + source.stem + "-detail.png")
            if source.suffix == ".png" and source.stem == "04-final":
                large = dest / (case + "-actual-svg-2x.png")
                qt_render((direct / "04-final.svg").read_text(encoding="utf-8"), large, size=2048)
                Image.open(large).convert("RGB").crop(tuple(v * 2 for v in crop)).save(target)
            else:
                Image.open(source).convert("RGB").crop(tuple(crop)).resize(
                    ((crop[2] - crop[0]) * 2, (crop[3] - crop[1]) * 2), Image.Resampling.NEAREST
                ).save(target)
            parts.append((target, label))
        board(parts, dest / (case + "-detail.png"))
        sections.append(
            "<h2>" + case + "</h2><p>Same pose / camera / scale. Geometry is not repaired.</p>"
            '<img src="' + case + '-comparison.png"><img src="' + case + '-layers.png">'
            '<img src="'
            + case
            + '-detail.png"><p><a href="../direct-v03/'
            + case
            + '/04-final.svg">Actual M02-V SVG</a> | <a href="../quality-v02/'
            + case
            + '/intersection-wire-xray.png">Intersection diagnostic (x-ray)</a></p>'
        )
    for case, crop in [("E_05", (370, 345, 670, 645)), ("F_05", (410, 485, 710, 685))]:
        trace = OUT / "offline-trace-v04" / case
        original = ROOT / "output/g01b/deliverables" / case / "candidate.png"
        normalized = dest / (case + "-source.png")
        from scripts.g01b.common import square

        square(Image.open(original).convert("RGB"), 1024)[0].save(normalized)
        board(
            [
                (normalized, "Historical G01-B PNG (not new M02-G)"),
                (trace / "old.png", "Frozen polygon SVG"),
                (trace / "final.png", "M02 smooth SVG v04"),
            ],
            dest / (case + "-trace-comparison.png"),
        )
        source_crop = dest / (case + "-png-detail.png")
        Image.open(normalized).crop(crop).resize(
            ((crop[2] - crop[0]) * 4, (crop[3] - crop[1]) * 4), Image.Resampling.NEAREST
        ).save(source_crop)
        parts = [(source_crop, "Original PNG pixels, 4x")]
        for name, label in [
            ("old", "Old SVG, actual 4x render"),
            ("final", "Smooth SVG, actual 4x render"),
        ]:
            target = dest / (case + "-" + name + "-detail.png")
            Image.open(trace / (name + "-4x.png")).crop(tuple(v * 4 for v in crop)).save(target)
            parts.append((target, label))
        board(parts, dest / (case + "-trace-detail.png"))
        sections.append(
            "<h2>Historical G01-B "
            + case
            + ': offline tracing only</h2><img src="'
            + case
            + '-trace-comparison.png"><img src="'
            + case
            + '-trace-detail.png"><p><a href="../offline-trace-v04/'
            + case
            + '/final.svg">Actual smooth SVG</a></p>'
        )
    current = dest / "source-snapshot"
    shutil.copytree(
        ROOT / "scripts/mano_m02", current, ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
    )
    requests = list((OUT / "requests-v01").glob("*/state.json"))
    if requests:
        raise RuntimeError(
            "Generation status changed; update delivery explicitly from actual ledger."
        )
    save(
        dest / "manifest.json",
        {
            "experiment": "M02",
            "publication_ready": False,
            "status": (
                "M02-V and offline tracing complete; M02-G new generation pending current"
                " free-quota confirmation"
            ),
            "branch": subprocess.check_output(
                ["git", "branch", "--show-current"], cwd=ROOT, text=True
            ).strip(),
            "HEAD": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
            "new_API_POST_count": 0,
            "new_generated_candidates": 0,
            "billing_queried": False,
            "frozen_lock_sha256": sha(OUT / "frozen-v01/lock.json"),
            "reference_protocol_sha256": sha(OUT / "references-v02/protocol.json"),
            "trace_config_sha256": sha(ROOT / "scripts/mano_m02/trace-v04.json"),
            "source_files": {
                p.relative_to(current).as_posix(): sha(p) for p in current.rglob("*") if p.is_file()
            },
            "backup": (
                "New source uncommitted; all outputs ignored and only local. Hashes are "
                "not backups."
            ),
            "prior_snapshot": "output/mano-m02/source-snapshots/pre-format",
        },
    )
    title = "M02 review - offline evidence"
    page = (
        '<!doctype html><html><meta charset="utf-8"><title>'
        + html.escape(title)
        + "</title><style>"
    )
    page += (
        "body{font-family:Arial;margin:24px;color:#17212b}img{display:block;max-width:100%;margin:16px"
        " 0}a{color:#126495}p{max-width:1000px;line-height:1.6}</style>"
    )
    page += (
        "<h1>"
        + title
        + (
            "</h1><p><strong>M02-G has not generated new images.</strong> Current "
            "free-quota protection confirmation is pending. Zero M02 POSTs; account "
            "billing not queried. Historical G01-B images below only test "
            "tracing.</p>"
        )
    )
    page += (
        "<p>Open: E left AH-2. Point: E right AH-2. Stress: F right frozen M01-B "
        "B-H. Fixed betas=0. No B1 rejected candidates. Review is not visual or "
        "product acceptance.</p>"
    )
    page += "".join(sections) + (
        '<p><a href="manifest.json">Provenance</a> | <a '
        'href="../quality-v02/summary.json">Actual geometry and browser/Qt '
        "checks</a></p></html>"
    )
    (dest / "index.html").write_text(page, encoding="utf-8")
    print(dest)


if __name__ == "__main__":
    main()
