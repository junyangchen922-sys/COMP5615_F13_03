"""Presentation only: equal crops and magnification, never redrawn hand assets."""

from depth import *
from PIL import Image, ImageDraw, ImageFont
import shutil, html

P = OUTPUT
V = P / "visuals"
V.mkdir(exist_ok=True)
font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 26)


def board(name, items, crop=None, mag=1):
    imgs = []
    for title, path in items:
        im = Image.open(path).convert("RGB")
        if crop:
            im = im.crop(crop)
        if mag != 1:
            im = im.resize((int(im.width * mag), int(im.height * mag)), Image.Resampling.LANCZOS)
        imgs.append((title, im))
    w = sum(im.width for _, im in imgs)
    h = max(im.height for _, im in imgs)
    out = Image.new("RGB", (w, h + 60), "white")
    draw = ImageDraw.Draw(out)
    x = 0
    for label, im in imgs:
        draw.text((x + 14, 15), label, font=font, fill="#173249")
        out.paste(im, (x, 60))
        x += im.width
    out.save(V / name)


E = P / "real/E_05"
old = ROOT / "output/pose-phase2a/results/E_05/C_2A"
new = E / "render-only"
board(
    "E-full-illustration.png",
    [
        ("FROZEN 2A SVG", old / "final.png"),
        ("SAME POSE: STRUCTURE", new / "structure.png"),
        ("SAME POSE: NEW SVG", new / "final.png"),
    ],
    (235, 310, 735, 820),
    1.8,
)
board(
    "E-full-pose.png",
    [("FROZEN 2A SHADED", old / "shaded.png"), ("RELATIVE-Z CANDIDATE", E / "observed.png")],
    (225, 310, 735, 820),
    1.8,
)
for name, box in [
    ("fold", (380, 405, 578, 605)),
    ("palm", (540, 465, 710, 645)),
    ("nail", (505, 330, 585, 410)),
]:
    board(
        "E-" + name + ".png",
        [
            ("SHADED / SAME POSE", old / "shaded.png"),
            ("OLD SVG", old / "final.png"),
            ("NEW STRUCTURE", new / "structure.png"),
            ("NEW SVG", new / "final.png"),
        ],
        box,
        3,
    )
for view in ["palm", "oblique", "back"]:
    d = P / "fixed" / view
    board(
        "fixed-" + view + ".png",
        [
            ("NATIVE FULL POSE", d / "shaded.png"),
            ("NO SKIN DETAILS", d / "structure.png"),
            ("BOUND DETAILS SVG", d / "final.png"),
        ],
        (550, 335, 815, 810),
        2,
    )
board(
    "fixed-fold.png",
    [
        ("NATIVE SHADED", P / "fixed/palm/shaded.png"),
        ("OLD STRUCTURE", P / "fixed/palm/old-structure.png"),
        ("NEW STRUCTURE", P / "fixed/palm/structure.png"),
        ("NEW SVG", P / "fixed/palm/final.png"),
    ],
    (645, 430, 727, 520),
    5,
)
board(
    "fixed-nail.png",
    [
        ("BACK: SHADED", P / "fixed/back/shaded.png"),
        ("BACK: OLD SVG", P / "fixed/back/old-final.png"),
        ("BACK: NEW SVG", P / "fixed/back/final.png"),
    ],
    (315, 357, 430, 475),
    4,
)
board(
    "F-depth.png",
    [
        ("F: REMOVED WRIST-Z GAUGE", P / "real/F_05/observed.png"),
        ("F: JOINT DEPTH CANDIDATE", P / "real/F_05/joint-depth-candidate.png"),
    ],
    (285, 480, 745, 680),
    2,
)
board(
    "M-depth.png",
    [
        ("M: FROZEN 2A", ROOT / "output/pose-phase2a/results/M_05/C_2A/shaded.png"),
        ("M: RELATIVE Z ONLY", P / "real/M_05/observed.png"),
    ],
    (325, 320, 750, 750),
    1.8,
)
# Reuse the already checked native weight candidate, not a new native scan.
for view in ["palm", "oblique"]:
    d = P / "native-defect"
    board(
        "native-defect-" + view + ".png",
        [
            ("NATIVE FULL POSE", d / "native" / view / "shaded.png"),
            ("BOUNDED WEIGHT TRIAL", d / "weight-candidate" / view / "shaded.png"),
            ("NATIVE STRUCTURE", d / "native" / view / "structure.png"),
            ("TRIAL STRUCTURE", d / "weight-candidate" / view / "structure.png"),
        ],
        (620, 445, 740, 625),
        3,
    )
# Explicit source annotation; no inference of metric contact.
im = (
    Image.open(ROOT / "output/pose-phase2a/results/F_05/input.jpg")
    .convert("RGB")
    .resize((880, 690))
)
draw = ImageDraw.Draw(im)
for x, y in read(P / "real/F_05/ordinal-depth.json")["source_annotation"]["pixels"]:
    draw.ellipse((x * 2 - 7, y * 2 - 7, x * 2 + 7, y * 2 + 7), outline="#ff2525", width=3)
im.save(V / "F-source-order.png")
print("Visual boards saved", len(list(V.glob("*.png"))))
