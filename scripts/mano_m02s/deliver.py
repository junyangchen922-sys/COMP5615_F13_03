"""Review gallery: fixed full-scale and 4x evidence, no output substitution."""

import shutil

from bootstrap import OUT, ROOT, read, save, sha
from PIL import Image
from run import board


def main():
    protocol = read(ROOT / "scripts/mano_m02s/protocol.json")
    out = OUT / "review"
    out.mkdir(exist_ok=False)
    sections = []
    for case, files in protocol["inputs"].items():
        d = out / case
        d.mkdir()
        shutil.copyfile(ROOT / files["png"]["path"], d / "original.png")
        shutil.copyfile(ROOT / files["m02_svg"]["path"], d / "m02-frozen.svg")
        for name in ("S1", "S2"):
            shutil.copyfile(OUT / name / case / "candidate.svg", d / (name + ".svg"))
        board(
            [
                (Image.open(d / "original.png"), "Original PNG"),
                (Image.open(OUT / "baseline" / case / "m02_svg.png"), "Frozen M02"),
                (Image.open(OUT / "S2" / case / "candidate.png"), "M02-S S2 (candidate)"),
            ],
            d / "full.png",
        )
        sections.append(
            "<h2>" + case + "</h2><p>Original composition; 1024 pixels per column. "
            '<a href="' + case + '/full.png">Open full-size comparison</a></p>'
            '<img src="'
            + case
            + '/full.png"><p><a href="'
            + case
            + '/original.png">Original PNG</a> | '
            '<a href="' + case + '/m02-frozen.svg">Frozen M02 SVG</a> | '
            '<a href="'
            + case
            + '/S1.svg">S1 SVG</a> | <a href="'
            + case
            + '/S2.svg">S2 SVG</a></p>'
        )
        for region, box in protocol["regions"][case].items():
            items = []
            for p, label in [
                (OUT / "baseline" / case / "source-4x.png", "PNG"),
                (OUT / "baseline" / case / "old_svg-4x.png", "Old SVG"),
                (OUT / "baseline" / case / "m02_svg-4x.png", "M02"),
                (OUT / "S1" / case / "candidate-4x.png", "S1"),
                (OUT / "S2" / case / "candidate-4x.png", "S2"),
            ]:
                items.append((Image.open(p).crop(tuple(v * 4 for v in box)), label))
            board(items, d / (region + ".png"))
            sections.append(
                "<h3>" + region + '</h3><a href="' + case + "/" + region + '.png">'
                '<img src="' + case + "/" + region + '.png"></a>'
            )
    box = (405, 563, 478, 622)
    items = []
    for p, label in [
        (OUT / "baseline/F_05/source-4x.png", "PNG"),
        (OUT / "baseline/F_05/old_svg-4x.png", "Old SVG"),
        (OUT / "baseline/F_05/m02_svg-4x.png", "M02"),
        (OUT / "S2/F_05/candidate-4x.png", "S2"),
    ]:
        items.append((Image.open(p).crop(tuple(v * 4 for v in box)), label))
    board(items, out / "supplemental-F-hole-ambiguity.png")
    page = '<!doctype html><html><meta charset="utf-8"><title>M02-S review</title><style>'
    page += (
        "body{font:17px "
        "system-ui;margin:24px;color:#192b3a}img{max-width:100%;display:block;margin:16px"
        " 0}p{line-height:1.6}</style>"
    )
    page += "<h1>M02-S: existing PNG smoothing and structure preservation</h1>"
    page += (
        "<p>Two common configurations only. No API calls. S2 has limited visual "
        "improvement and fewer nodes; "
    )
    page += "it is NOT automatically adopted. Thin irregular marks and input ambiguities remain. "
    page += (
        "All vector magnifications are actual 4096 renders; PNG is "
        "nearest-neighbor pixel enlargement.</p>"
    )
    page += "".join(sections)
    page += (
        '<h2>Supplemental: pre-existing F tiny-hole ambiguity</h2><img '
        'src="supplemental-F-hole-ambiguity.png">'
    )
    page += (
        "<p>This region was added after the high-resolution audit, not used to tune parameters. "
    )
    page += (
        "M02 already changed some pixel-scale white connections relative to the old polygon trace. "
    )
    page += (
        "S1/S2 preserve the frozen M02 relationships; no gesture correctness is claimed.</p></html>"
    )
    (out / "index.html").write_text(page, encoding="utf-8")
    save(
        out / "manifest.json",
        {
            "publication_ready": False,
            "selection": "S2 review candidate; no automatic replacement",
            "protocol_sha256": sha(ROOT / "scripts/mano_m02s/protocol.json"),
            "API_requests": 0,
            "original_inputs": protocol["inputs"],
            "note": "Local-only outputs, no remote backup",
        },
    )


if __name__ == "__main__":
    main()
