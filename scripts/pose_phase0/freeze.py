"""Freeze/revalidate production bytes; reject overwriting an existing experiment."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXTRAS = (
    "output/hands-rigged-comparison/native-validation-final",
    "output/hand-model-candidates/blendswap-hands-rigged",
    "output/e05-visual-sample",
)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--verify", action="store_true")
    a = p.parse_args()
    if a.verify:
        manifest = json.loads((a.output / "freeze.json").read_text(encoding="utf8"))
        for name, h in manifest["files"].items():
            for path in (ROOT / name, a.output / "frozen" / name):
                assert hashlib.sha256(path.read_bytes()).hexdigest() == h, str(path)
        print("Verified", len(manifest["files"]), "frozen / live files")
        return
    a.output.mkdir(parents=True, exist_ok=False)
    snapshot = a.output / "frozen"
    files = [
        ROOT / x
        for x in subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
        .decode()
        .strip("\0")
        .split("\0")
        if not x.startswith("releases/windows-x64/demo.zip.part")
    ]
    files += [p for folder in EXTRAS for p in (ROOT / folder).rglob("*") if p.is_file()]
    hashes = {}
    for path in files:
        relative = path.relative_to(ROOT)
        target = snapshot / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        hashes[relative.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    record = {
        "schema": "pose-diagnostics-freeze/1.0",
        "commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip(),
        "branch": subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT)
        .decode()
        .strip(),
        "initial_status": subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=ROOT
        ).decode(),
        "files": hashes,
        "publication_ready": False,
        "default_behavior_change": False,
    }
    (a.output / "freeze.json").write_text(json.dumps(record, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
