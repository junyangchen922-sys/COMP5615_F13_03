# ruff: noqa: E402
"""Shared experiment IO; original routines are imported without modification."""

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "fingerspelling-asset-generator/src")]
from scripts.g01b.common import load_image, qt_render, read, sha, write_json

OUT = ROOT / "output/mano-m02"


def fresh(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=False)
    return path


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, value)


def digest_array(a):
    return hashlib.sha256(a.tobytes()).hexdigest()


__all__ = [
    "ROOT",
    "OUT",
    "read",
    "sha",
    "write_json",
    "qt_render",
    "load_image",
    "fresh",
    "save",
    "digest_array",
]
