"""Record final evidence without accepting a failed candidate or modifying old outputs."""

import os
import shutil
import subprocess
import sys
from xml.etree import ElementTree as ET

import numpy as np
from bootstrap import OUT, ROOT, read, save, sha
from repair import grouped_fallback, local_fallback, parse_paths


def same_geometry(a, b):
    aa, bb = parse_paths(a, 1), parse_paths(b, 1)
    if len(aa) != len(bb):
        return False
    for (start, x), (other, y) in zip(aa, bb, strict=True):
        if not np.array_equal(start, other) or len(x) != len(y):
            return False
        for (op, p), (op2, q) in zip(x, y, strict=True):
            if op != op2 or not np.array_equal(p, q):
                return False
    return True


def main():
    protected = read(OUT / "protection.json")["files"]
    changed = [
        name
        for name, digest in protected.items()
        if not (ROOT / name).is_file() or sha(ROOT / name) != digest
    ]
    assert not changed, changed
    z = np.load(OUT / "replay-B/boundaries-native.npz")
    source = [z[f"path_{i}"] for i in range(len(z.files))]
    baseline = (OUT / "replay-B/candidate-0.svg").read_text(encoding="utf8")
    candidates = {}
    for number, method in [(1, local_fallback), (2, grouped_fallback)]:
        folder = OUT / f"candidate-{number}"
        saved = (folder / "candidate.svg").read_text(encoding="utf8")
        manifest = read(folder / "manifest.json")
        replay, _ = method(baseline, source, manifest["events"], 2048)
        assert same_geometry(saved, replay)
        root = ET.fromstring(saved)
        assert "currentColor" in saved and '"publication_ready": false' in saved
        for e in root.iter():
            assert e.tag.rsplit("}", 1)[-1] not in ["image", "script", "foreignObject", "use"]
            assert not any(k.rsplit("}", 1)[-1] == "href" for k in e.attrib)
        candidates[str(number)] = {
            "final_source_geometry_reproduced": True,
            "xml_real_vectors_no_external_resource": True,
            "decision": "rejected_no_target_improvement",
        }
    f_png = ROOT / "output/g01b/deliverables/F_05/candidate.png"
    f_base = ROOT / "output/mano-m02rv/regression-F/B/final.svg"
    fm = read(OUT / "regression-F/manifest.json")
    assert sha(f_png) == fm["source_sha256"]
    assert sha(f_base) == fm["baseline_sha256"]
    assert same_geometry(
        f_base.read_text(encoding="utf8"),
        (OUT / "regression-F/candidate.svg").read_text(encoding="utf8"),
    )
    synthetic = read(OUT / "constructed/results.json")
    assert all(v["B"] == v["RV1"] for v in synthetic.values())
    env = os.environ | {"PYTHONDONTWRITEBYTECODE": "1"}
    checks = {}
    for name, command in {
        "tests": [
            sys.executable,
            "-m",
            "pytest",
            "scripts/mano_m02rv1/test_rv1.py",
            "-q",
            "-p",
            "no:cacheprovider",
        ],
        "lint": [sys.executable, "-m", "ruff", "check", "scripts/mano_m02rv1"],
    }.items():
        proc = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True)
        checks[name] = {"exit_code": proc.returncode, "output": proc.stdout + proc.stderr}
        assert proc.returncode == 0, checks[name]
    snapshot = OUT / "source-snapshot-final"
    snapshot.mkdir(exist_ok=False)
    originals = list((ROOT / "scripts/mano_m02rv1").glob("*.py"))
    originals += list((ROOT / "scripts/mano_m02rv1").glob("*.json"))
    originals += [
        ROOT / "scripts/mano_m02rv1/README.md",
        ROOT / "docs/demo/MANO_M02RV1_GRADED_GAP_2026-09-09.md",
    ]
    source_hashes = {}
    for f in originals:
        dest = snapshot / f.relative_to(ROOT)
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copy2(f, dest)
        source_hashes[f.relative_to(ROOT).as_posix()] = sha(f)

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    report = {
        "decision": "C: insufficient added benefit; neither candidate adopted",
        "candidate_count": 2,
        "api_calls": 0,
        "protected_file_count": len(protected),
        "protected_changed": changed,
        "candidate_checks": candidates,
        "checks": checks,
        "F": {
            "input": f_png.relative_to(ROOT).as_posix(),
            "baseline": f_base.relative_to(ROOT).as_posix(),
            "geometry_unchanged": True,
        },
        "synthetic_B_to_RV1_counts_unchanged": True,
        "git": {
            "branch": git("branch", "--show-current"),
            "HEAD": git("rev-parse", "HEAD"),
            "status": git("status", "--short", "--untracked-files=normal"),
            "output_ignore_rule": git("check-ignore", "-v", str(OUT / "review/metrics.json")),
        },
        "source_hashes": source_hashes,
        "backup": "Local-only snapshots; ignored outputs have no offsite backup",
        "render_validation": "review/metrics.json: actual Edge and Qt; not UI acceptance",
        "grading": {
            "gap1": "tier1: extraction creates closed hole, fitting enlarges ink barrier",
            "gap2": "tier2: gray ambiguity; changed geometry needs manual review",
        },
    }
    save(OUT / "final-verification.json", report)
    print(
        {
            "protected": len(protected),
            "changed": changed,
            "checks": checks,
            "branch": report["git"]["branch"],
            "decision": report["decision"],
        }
    )


if __name__ == "__main__":
    main()
