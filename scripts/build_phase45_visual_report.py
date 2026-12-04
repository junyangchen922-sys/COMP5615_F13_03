"""Build fixed-condition Phase 4.5 before/after visual review artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np

REPOSITORY = Path(__file__).resolve().parents[1]
OUTPUT = REPOSITORY / "output" / "phase45-visual-repair"
CASES = ("B_05", "E_05", "F_05", "M_05")
VIEWS = ("front", "oblique", "back")


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _label(image: np.ndarray, text: str) -> np.ndarray:
    result = image.copy()
    cv2.rectangle(result, (0, 0), (result.shape[1], 34), (255, 255, 255), -1)
    cv2.putText(result, text, (8, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)
    return result


def _image(folder: str, name: str) -> np.ndarray:
    value = cv2.imread(str(OUTPUT / folder / f"{name}.png"))
    if value is None:
        raise ValueError(f"missing comparison image: {folder}/{name}.png")
    return value


def build() -> dict[str, object]:
    before = {
        f"{item['sample']}:{item['view']}": item
        for item in _read(OUTPUT / "before" / "report.json")
    }
    after = {
        f"{item['sample']}:{item['view']}": item for item in _read(OUTPUT / "after" / "report.json")
    }
    rows = []
    cases: list[dict[str, object]] = []
    for case in CASES:
        cells = []
        records = []
        for view in VIEWS:
            name = f"{case}-{view}"
            cells.extend(
                (
                    _label(_image("before", name), f"{case} {view} BEFORE"),
                    _label(_image("after", name), f"{case} {view} AFTER"),
                )
            )
            old = before[f"{case}:{view}"]
            new = after[f"{case}:{view}"]
            diagnostic = _read(OUTPUT / "after" / f"{name}-diagnostics.json")
            records.append(
                {
                    "view": view,
                    "before_median_ms": old["median_ms"],
                    "after_median_ms": new["median_ms"],
                    "before_detail_count": old["detail_count"],
                    "after_detail_count": new["detail_count"],
                    "fallback_used": {
                        side: diagnostic[side]["fallback_used"] for side in ("left", "right")
                    },
                    "occlusion": diagnostic["occlusion"],
                    "fixed_camera": old["camera"] == new["camera"],
                    "fixed_scale": old["scale"] == new["scale"],
                    "fixed_bounds_input": True,
                }
            )
        rows.append(np.hstack(cells))
        cases.append({"sample": case, "views": records})
    cv2.imwrite(str(OUTPUT / "before-after-all-views.png"), np.vstack(rows))

    crops = []
    for case in ("E_05", "F_05", "M_05"):
        masks = [
            cv2.imread(str(OUTPUT / "before" / f"{case}-front-{side}-mask.png"), 0)
            for side in ("left", "right")
        ]
        overlap = (masks[0] > 0) & (masks[1] > 0)
        ys, xs = np.nonzero(overlap)
        if len(xs):
            x0, x1, y0, y1 = xs.min() // 4, xs.max() // 4, ys.min() // 4, ys.max() // 4
        else:
            x0, x1, y0, y1 = 176, 336, 176, 336
        margin = 36
        x0, x1 = max(0, x0 - margin), min(512, x1 + margin)
        y0, y1 = max(0, y0 - margin), min(512, y1 + margin)
        old = _image("before", f"{case}-front")[y0:y1, x0:x1]
        new = _image("after", f"{case}-front")[y0:y1, x0:x1]
        height = 360
        width = max(1, round(old.shape[1] * height / old.shape[0]))
        old = cv2.resize(old, (width, height), interpolation=cv2.INTER_CUBIC)
        new = cv2.resize(new, (width, height), interpolation=cv2.INTER_CUBIC)
        crops.append(
            np.hstack((_label(old, f"{case} CONTACT BEFORE"), _label(new, f"{case} CONTACT AFTER")))
        )
    target_width = max(row.shape[1] for row in crops)
    crops = [
        cv2.copyMakeBorder(
            row, 0, 0, 0, target_width - row.shape[1], cv2.BORDER_CONSTANT, value=(255, 255, 255)
        )
        for row in crops
    ]
    cv2.imwrite(str(OUTPUT / "contact-crops-E-F-M.png"), np.vstack(crops))

    report = {
        "schema": "fingerspelling-phase45-visual-comparison/1.0",
        "conditions": {
            "canvas": [512, 512],
            "outer_stroke": 3.5,
            "detail_stroke": 1.5,
            "pose_source": "frozen deterministic constrained-retarget pickle",
            "camera_changed_between_before_after": False,
            "scale_changed_between_before_after": False,
        },
        "cases": cases,
    }
    (OUTPUT / "phase45-comparison.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    build()
