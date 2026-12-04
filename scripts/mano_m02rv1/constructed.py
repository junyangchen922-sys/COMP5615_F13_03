"""End-to-end synthetic regression fixtures, distinctly not hand-image results."""

import numpy as np
from bootstrap import OUT, qt_render, read, save
from curves import polycommand
from diagnose import counts
from native_trace import boundaries, parameters, run
from PIL import Image
from repair import grouped_fallback, white_closures
from smooth_trace import make_svg, transform_command

from scripts.g01b.trace import binary_ink


def main():
    out = OUT / "constructed"
    out.mkdir(exist_ok=False)
    small = np.full((64, 64), 255, np.uint8)
    small[8:56, 8:56] = 0
    small[20:44, 20:44] = 255
    fixtures = {"closed-hole": small.copy()}
    a = small.copy()
    a[8:22, 30:33] = 255
    fixtures["open-gap"] = a
    a = np.full((64, 64), 255, np.uint8)
    a[20:23, 10:25] = 0
    a[20:23, 28:43] = 0
    fixtures["short-lines"] = a
    a = small.copy()
    for i in range(8, 21):
        a[i, i] = 190
    fixtures["diagonal-weak"] = a
    results = {}
    for name, g in fixtures.items():
        folder = out / name
        folder.mkdir()
        whole = np.full((1024, 1024), 255, np.uint8)
        whole[480:544, 480:544] = g
        rgb = Image.fromarray(whole).convert("RGB")
        source = folder / "synthetic-input.png"
        rgb.save(source)
        run(source, folder / "B", "B")
        bsvg = (folder / "B/candidate-0.svg").read_text(encoding="utf8")
        b = np.asarray(Image.open(folder / "B/candidate-0-native.png").convert("L"))
        mask, _ = binary_ink(rgb, 200, 3)
        q, _ = boundaries(whole, mask, parameters(1024))
        raw = make_svg(
            " ".join(transform_command(polycommand(p, True), 0.5) for p in q),
            {"publication_ready": False, "synthetic": True},
        )
        qt_render(raw, folder / "unfitted.png", 1024)
        u = np.asarray(Image.open(folder / "unfitted.png").convert("L"))
        events = white_closures(whole, u, b, association=1.5)
        svg, rec = grouped_fallback(bsvg, q, events, 1024)
        (folder / "RV1.svg").write_text(svg, encoding="utf8")
        qt_render(svg, folder / "RV1.png", 1024)
        final = np.asarray(Image.open(folder / "RV1.png").convert("L"))
        result = {
            "synthetic_not_experiment_photo": True,
            "B_status": read(folder / "B/manifest.json")["status"],
            "events": events,
            "source": {str(t): counts(whole, t) for t in [128, 160, 200]},
            "B": {str(t): counts(b, t) for t in [128, 160, 200]},
            "RV1": {str(t): counts(final, t) for t in [128, 160, 200]},
            "fallback": rec,
        }
        results[name] = result
        for key, file in [
            ("input", source),
            ("B", folder / "B/candidate-0-native.png"),
            ("RV1", folder / "RV1.png"),
        ]:
            Image.open(file).crop((472, 472, 552, 552)).resize(
                (320, 320), Image.Resampling.NEAREST
            ).save(folder / (key + "-diagnostic.png"))
    save(out / "results.json", results)
    print(
        {
            name: {
                "events": len(v["events"]),
                "counts200": [v[k]["200"] for k in ["source", "B", "RV1"]],
            }
            for name, v in results.items()
        }
    )


if __name__ == "__main__":
    main()
