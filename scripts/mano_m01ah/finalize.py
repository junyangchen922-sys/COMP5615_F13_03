"""Final read-only protection and reproducibility checks; writes only a new audit folder."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "fingerspelling-asset-generator/src"))
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset  # noqa: E402


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, help="M01-AH local output root")
    parser.add_argument("--output", required=True)
    parser.add_argument("--baseline-commit", required=True)
    args = parser.parse_args()
    exp, output = Path(args.root).resolve(), Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    protected = json.loads((exp / "protected-before.json").read_text())
    changed = [name for name, expected in protected.items() if sha(ROOT / name) != expected]
    assert not changed, changed
    assert git("rev-parse", "HEAD") == args.baseline_commit
    assert not git("diff", "HEAD", "--name-only"), "Tracked work changed; inspect, do not overwrite"
    active = json.loads((ROOT / "hand-assets/active_asset.json").read_text())
    asset = load_rigged_hand_asset(ROOT / "hand-assets" / active["asset_version"])
    original = np.load(exp / "real-v01/E_05/00_right/prediction.npz")
    repeated = np.load(exp / "confirm-v01/E_05/00_right/prediction.npz")
    differences = {}
    for key in original.files:
        differences[key] = float(np.abs(original[key] - repeated[key]).max())
        np.testing.assert_allclose(original[key], repeated[key], rtol=0, atol=1e-6)
    image_count = 0
    for folder in ["real-v01", "visuals-v01", "photo-v01", "gallery-v01"]:
        for path in (exp / folder).rglob("*.png"):
            with Image.open(path) as im:
                im.verify()
            image_count += 1
    gallery = exp / "gallery-v01/index.html"
    targets = re.findall(r'(?:src|href)="([^"]+)"', gallery.read_text(encoding="utf-8"))
    assert all((gallery.parent / t).is_file() for t in targets)
    audit = json.loads((exp / "real-v01/audit.json").read_text())
    for path, record in audit["files"].items():
        assert sha(path) == record["sha256"], path
    hr = Path(next(k for k in audit["files"] if k.endswith("hamer.ckpt"))).parents[3]
    official_dirty = subprocess.check_output(
        ["git", "-C", str(hr), "status", "--porcelain"], text=True
    )
    assert not official_dirty
    verification = {
        "status": "passed",
        "protected_M01A_files_checked": len(protected),
        "protected_changed": changed,
        "tracked_diff_empty": True,
        "baseline_commit": args.baseline_commit,
        "current_branch": git("branch", "--show-current"),
        "current_status": git("status", "--short"),
        "default_asset_actually_loaded": asset.asset_version,
        "default_asset_file_hashes": asset.file_hashes,
        "repeat_E_right_prediction_max_abs_by_field": differences,
        "png_files_decoded_verified": image_count,
        "gallery_link_targets_checked": len(targets),
        "asset_hashes_rechecked": len(audit["files"]),
        "output_ignored": subprocess.run(
            ["git", "-C", str(ROOT), "check-ignore", "--quiet", str(exp)], check=False
        ).returncode
        == 0,
        "publication_ready": False,
        "visual_acceptance": "not passed by automatic checks",
    }
    (output / "verification.json").write_text(json.dumps(verification, indent=2), encoding="utf-8")
    files = list((ROOT / "scripts/mano_m01ah").glob("*"))
    files += [ROOT / "docs/demo/MANO_M01AH_FULL_POSE_VALIDATION_2026-09-09.md"]
    files += [ROOT / "scripts/mano_m01a" / p for p in ["native.py", "render.py", "diagnostics.py"]]
    files += [
        hr / p
        for p in [
            "hamer/models/hamer.py",
            "hamer/models/heads/mano_head.py",
            "hamer/models/mano_wrapper.py",
            "hamer/datasets/vitdet_dataset.py",
            "hamer/datasets/utils.py",
            "hamer/utils/renderer.py",
        ]
    ]
    code = {str(p): sha(p) for p in files if p.is_file()}
    artifacts = {
        p.relative_to(exp).as_posix(): {"bytes": p.stat().st_size, "sha256": sha(p)}
        for p in exp.rglob("*")
        if p.is_file()
    }
    manifest = {
        "experiment": "M01-AH",
        "baseline_commit": args.baseline_commit,
        "code_status": "uncommitted local experiment, not a recoverable Git snapshot",
        "code_sha256": code,
        "assets": audit["files"],
        "outputs": artifacts,
        "output_backup": "local only; ignored by Git; not uploaded",
        "publication_ready": False,
        "self_hash_excluded": True,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(verification, indent=2))


if __name__ == "__main__":
    main()
