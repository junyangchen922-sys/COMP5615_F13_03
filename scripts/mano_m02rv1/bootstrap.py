# ruff: noqa: E402
"""Independent RV1 bootstrap; frozen helper functions are reused, never edited."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "scripts/mano_m02rv"),
    str(ROOT / "scripts/mano_m02"),
    str(ROOT),
    str(ROOT / "fingerspelling-asset-generator/src"),
]
from common import qt_render, read, save, sha

OUT = ROOT / "output/mano-m02rv1"
__all__ = ["ROOT", "OUT", "read", "save", "sha", "qt_render"]
