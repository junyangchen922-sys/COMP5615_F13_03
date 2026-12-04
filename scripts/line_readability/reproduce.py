"""Reproduce this rendering experiment in a new output directory; never overwrite."""

import argparse, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
p = argparse.ArgumentParser()
p.add_argument("--output", required=True, help="New directory below output/")
args = p.parse_args()
dest = (ROOT / args.output).resolve()
if not dest.is_relative_to((ROOT / "output").resolve()) or dest.exists():
    raise SystemExit(
        "Choose a new directory inside this project output/. Existing baselines are not overwritten."
    )
env = dict(os.environ, LINE_READABILITY_OUTPUT=str(dest))
for script in [
    "freeze.py",
    "render.py",
    "checks.py",
    "deliver.py",
    "browser_check.py",
    "verify.py",
]:
    subprocess.run(
        [sys.executable, str(Path(__file__).parent / script)], cwd=ROOT, env=env, check=True
    )
print("Review:", dest / "index.html")
