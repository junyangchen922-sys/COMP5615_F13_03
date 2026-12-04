"""M02-S bootstrap; imports frozen M02 IO, not generation clients."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/mano_m02"))
import common as base  # noqa: E402

OUT = ROOT / "output/mano-m02s"
sha, read, save, qt_render = base.sha, base.read, base.save, base.qt_render
