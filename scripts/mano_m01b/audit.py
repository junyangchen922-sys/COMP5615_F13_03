"""Final integrity audit; no Git staging, commits, pushes, or asset changes."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "fingerspelling-asset-generator/src"))
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset  # noqa: E402


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    root = Path(a.root).resolve()
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    protected = json.loads((root / "protected-before.json").read_text())
    changed = [k for k, v in protected.items() if sha(ROOT / k) != v]
    assert not changed, changed

    def git(*args):
        return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()

    assert git("rev-parse", "HEAD") == "c7370d90029ed2509c54544700c212d378a3cddd"
    assert not git("diff", "HEAD", "--name-only")
    active = json.loads((ROOT / "hand-assets/active_asset.json").read_text())
    asset = load_rigged_hand_asset(ROOT / "hand-assets" / active["asset_version"])
    png_count = 0
    for path in root.rglob("*.png"):
        with Image.open(path) as im:
            im.verify()
        png_count += 1
    gallery = root / "gallery-v01/index.html"
    links = re.findall(r'(?:src|href)="([^"]+)"', gallery.read_text(encoding="utf-8"))
    assert all((gallery.parent / x).is_file() for x in links)
    protocol = ROOT / "scripts/mano_m01b/protocol.json"
    saved = json.loads((root / "real-v01/preregister.json").read_text())
    assert sha(protocol) == saved["protocol_source_sha256"]
    for run in (root / "real-v01").rglob("run.json"):
        assert json.loads(run.read_text())["shared_protocol_sha256"] == sha(protocol)
    model = Path("D:/Code/mano_v1_2/mano_v1_2/models/MANO_RIGHT.pkl")
    assert sha(model) == "45d60aa3b27ef9107a7afd4e00808f307fd91111e1cfa35afd5c4a62de264767"
    audit = {
        "status": "passed",
        "protected_files": len(protected),
        "changed_protected_files": changed,
        "tracked_diff_empty": True,
        "branch": git("branch", "--show-current"),
        "HEAD": git("rev-parse", "HEAD"),
        "git_status": git("status", "--short"),
        "default_asset_actual_load": asset.asset_version,
        "default_asset_hashes": asset.file_hashes,
        "png_integrity_checks": png_count,
        "gallery_link_targets": len(links),
        "shared_protocol_original_hash_unchanged": sha(protocol),
        "output_ignored": subprocess.run(
            ["git", "-C", str(ROOT), "check-ignore", "--quiet", str(root)], check=False
        ).returncode
        == 0,
        "backup_status": "local only; no remote/other-machine backup",
        "publication_ready": False,
    }
    (out / "verification.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    files = [p for p in (ROOT / "scripts/mano_m01b").rglob("*") if p.is_file()]
    files.append(ROOT / "docs/demo/MANO_M01B_DUAL_INITIALIZATION_2026-09-09.md")
    reused = [
        ROOT / "scripts/mano_m01a" / p
        for p in ["native.py", "actions.py", "render.py", "diagnostics.py"]
    ]
    manifest = {
        "experiment": "M01-B-dual-init-v0.1",
        "decision": "D",
        "publication_ready": False,
        "source_commit": audit["HEAD"],
        "code_status": "new source uncommitted; not a Git version snapshot",
        "code": {str(p): sha(p) for p in files},
        "reused_source": {str(p): sha(p) for p in reused},
        "asset": {
            "path": str(model),
            "sha256": sha(model),
            "licence": str(model.parent.parent / "LICENSE.txt"),
        },
        "observations_root": str(root / "observations-v01"),
        "HaMeR_input": "previous local M01-AH predictions; no new forward pass",
        "outputs": {
            p.relative_to(root).as_posix(): {"bytes": p.stat().st_size, "sha256": sha(p)}
            for p in root.rglob("*")
            if p.is_file()
        },
        "self_hash_excluded": True,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
