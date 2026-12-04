"""Verify M03-T provenance, saved transforms and protected defaults; no renderer changes."""

import ast
import shutil
import subprocess

import numpy as np
from common import OUT, ROOT, read, save, sha
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from pose_phase0.run import endpoints
from study import thumb_change


def main():
    protection = read(OUT / "protection.json")["files"]
    differences = [
        p for p, h in protection.items() if not (ROOT / p).is_file() or sha(ROOT / p) != h
    ]
    assert not differences, differences
    a = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
    t = np.load(ROOT / "output/line-readability/input.npz")["matrices"]
    metrics = read(OUT / "controlled/summary.json")
    base = metrics["baseline"]
    axis = np.array(base["thumb_axis_world"])
    pivot = np.array(base["thumb_pivot_world_m"])
    tests = {}
    for n, r in metrics.items():
        saved = np.load(OUT / "controlled" / n / "full-pose.npz")["matrices"]
        assert np.isfinite(saved).all()
        if n.startswith("camera") or n == "baseline":
            assert np.array_equal(t, saved)
        else:
            assert np.allclose(saved, thumb_change(t, a, float(n[5:]), axis, pivot), atol=1e-14)
        assert np.allclose(endpoints(a, t, "right"), endpoints(a, saved, "right"), atol=1e-14)
        assert r["other_bone_matrices_equal"] and r["lengths_equal_to_baseline"]
        tests[n] = "saved full pose restored; non-thumb matrices and lengths preserved"
    forward = thumb_change(t, a, 8, axis, pivot)
    assert np.allclose(thumb_change(forward, a, -8, axis, pivot), t, atol=1e-14)
    tests["inverse_rotation"] = "8-degree local experiment reversed within1e-14; no bone scaling"
    for f in (ROOT / "scripts/mano_m03t").glob("*.py"):
        ast.parse(f.read_text(encoding="utf8"))
    snapshot = OUT / "source-snapshot-final"
    snapshot.mkdir(exist_ok=False)
    files = list((ROOT / "scripts/mano_m03t").glob("*"))
    files += [ROOT / "docs/demo/MANO_M03T_THUMB_PROVENANCE_2026-09-09.md"]
    hashes = {}
    for f in files:
        if not f.is_file():
            continue
        target = snapshot / f.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, target)
        hashes[f.relative_to(ROOT).as_posix()] = sha(f)

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    result = {
        "protected_count": len(protection),
        "changed": differences,
        "tests": tests,
        "source_hashes": hashes,
        "api_calls": 0,
        "default_changed": False,
        "publication_ready": False,
        "git": {
            "branch": git("branch", "--show-current"),
            "HEAD": git("rev-parse", "HEAD"),
            "status": git("status", "--short"),
            "output_ignore": git("check-ignore", "-v", "output/mano-m03t/provenance.json"),
        },
        "backup": "Local-only ignored outputs and source snapshot, not offsite backup",
        "acceptance": "All four altered camera/thumb variants diagnostic only, none selected for production or generation.",
    }
    save(OUT / "verification.json", result)
    print(
        {
            "protected": len(protection),
            "changed": differences,
            "tests": tests,
            "branch": result["git"]["branch"],
        }
    )


if __name__ == "__main__":
    main()
