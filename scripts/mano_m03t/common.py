"""Offline M03-T diagnostics; historical helpers are imported without invoking their mains."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT),
    str(ROOT / "scripts"),
    str(ROOT / "src"),
    str(ROOT / "fingerspelling-asset-generator/src"),
]
OUT = ROOT / "output/mano-m03t"


def read(p):
    return json.loads(Path(p).read_text(encoding="utf8"))


def save(p, x):
    Path(p).write_text(json.dumps(x, ensure_ascii=False, indent=2), encoding="utf8")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()
