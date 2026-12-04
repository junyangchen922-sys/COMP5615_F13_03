# ruff: noqa: E402
"""Final read-only asset/history audit and local evidence manifest."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(os.environ.get("MANO_B1_OUTPUT", ROOT / "output/mano-m01b1"))
sys.path.insert(0, str(ROOT / "fingerspelling-asset-generator/src"))
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset


def sha(p):
    h = hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()


def main():
    out = OUT / "final-v01"
    out.mkdir(exist_ok=False)
    protected = read(OUT / "protected-before.json")
    changed = [p for p, h in protected.items() if not (ROOT / p).is_file() or sha(ROOT / p) != h]
    assert not changed, changed
    assert not git("diff", "HEAD", "--name-only")
    initial_head = read(OUT / "diagnosis.json")["head"]
    assert git("rev-parse", "HEAD") == initial_head
    assetcfg = read(ROOT / "hand-assets/active_asset.json")
    asset = load_rigged_hand_asset(ROOT / "hand-assets" / assetcfg["asset_version"])
    pngs = list(OUT.rglob("*.png"))
    for p in pngs:
        with Image.open(p) as im:
            im.verify()
    gallery = OUT / "gallery/index.html"
    links = re.findall(r'(?:src|href)="([^"]+)"', gallery.read_text(encoding="utf-8"))
    assert all((gallery.parent / p).is_file() for p in links)
    protocol = sha(OUT / "candidate-protocol.json")
    rows = []
    for name in ["target-v01", "sidechecks-v01"]:
        for r in read(OUT / name / "results.json"):
            assert r["protocol_sha256"] == protocol
        assert read(OUT / name / "preregister.json")["protocol_sha256"] == protocol
        rows.extend(read(OUT / name / "results.json"))
    assert len(rows) == 30
    model = (
        Path(os.environ.get("MANO_MODEL_DIR", "D:/Code/mano_v1_2/mano_v1_2/models"))
        / "MANO_RIGHT.pkl"
    )
    assert sha(model) == "45d60aa3b27ef9107a7afd4e00808f307fd91111e1cfa35afd5c4a62de264767"
    files = list((ROOT / "scripts/mano_m01b1").glob("*"))
    files.append(ROOT / "docs/demo/MANO_M01B1_STABILITY_COLLISION_2026-09-09.md")
    snapshot = out / "code_snapshot"
    snapshot.mkdir()
    for p in files:
        if p.is_file():
            shutil.copy2(p, snapshot / p.name)
    verify = {
        "protected_file_count": len(protected),
        "changed_protected_files": changed,
        "HEAD": git("rev-parse", "HEAD"),
        "branch": git("branch", "--show-current"),
        "status": git("status", "--short"),
        "tracked_diff_empty": True,
        "default_asset_actual_load": asset.asset_version,
        "asset_file_hashes": asset.file_hashes,
        "png_files_valid": len(pngs),
        "gallery_links_valid": len(links),
        "same_protocol_for_30_main_results": protocol,
        "native_verification": read(OUT / "final-native-v01/verification.json"),
        "output_ignored": subprocess.run(
            ["git", "-C", str(ROOT), "check-ignore", "--quiet", str(OUT)]
        ).returncode
        == 0,
        "backup": "No off-machine backup or push. Hashes and same-disk snapshots are NOT a backup.",
        "publication_ready": False,
    }
    (out / "verification.json").write_text(json.dumps(verify, indent=2), encoding="utf-8")
    manifest = {
        "experiment": "M01-B1-stability-collision-coverage-v0.1",
        "base_protocol_experiment": read(OUT / "candidate-protocol.json")["experiment"],
        "decision": "Partial stability improvement; coverage verified; collision optimization rejected",  # noqa: E501 -- literal HTML or audit text
        "publication_ready": False,
        "source_commit": initial_head,
        "uncommitted_source": {str(p.relative_to(ROOT)): sha(p) for p in files if p.is_file()},
        "mano_model": {
            "path": str(model),
            "sha256": sha(model),
            "licence": str(model.parent.parent / "LICENSE.txt"),
            "redistribution_not_authorized": True,
        },
        "protected_baseline_manifest": sha(OUT / "protected-before.json"),
        "outputs": {
            p.relative_to(OUT).as_posix(): {"bytes": p.stat().st_size, "sha256": sha(p)}
            for p in OUT.rglob("*")
            if p.is_file()
        },
        "backup_status": "local only",
        "HaMeR_new_inferences": 0,
        "generation_API_calls": 0,
        "remote_push": False,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                k: v
                for k, v in verify.items()
                if k not in ["native_verification", "asset_file_hashes"]
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
