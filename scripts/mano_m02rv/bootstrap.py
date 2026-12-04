# ruff: noqa: E402
"""Independent RV bootstrap; shared frozen helpers remain unchanged."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "scripts/mano_m02"),
    str(ROOT),
    str(ROOT / "fingerspelling-asset-generator/src"),
]
from common import qt_render, read, save, sha

OUT = ROOT / "output/mano-m02rv"
__all__ = ["ROOT", "OUT", "read", "save", "sha", "qt_render"]
