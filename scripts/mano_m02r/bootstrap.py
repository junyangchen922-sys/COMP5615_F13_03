"""Independent M02-R paths; frozen helpers only, no default production changes."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/mano_m02"), str(ROOT)]
OUT = ROOT / "output/mano-m02r"

from common import read, save, sha  # noqa: E402

__all__ = ["ROOT", "OUT", "read", "save", "sha"]
