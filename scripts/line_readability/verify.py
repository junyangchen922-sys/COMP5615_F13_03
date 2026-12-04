"""Check frozen inputs, SVG provenance, prior files and actual preview results."""

from freeze import *
from xml.etree import ElementTree as ET
import subprocess


def strict_read(path):
    def reject(value):
        raise ValueError("Non-finite JSON value: " + value)

    return json.loads(path.read_text(encoding="utf8"), parse_constant=reject)


def verify():
    lock = read(P / "input-lock.json")
    for name, expected in lock["sha256"].items():
        assert sha(ROOT / name) == expected, name
    assert sha(P / "input.npz") == lock["arrays_sha256"]
    source = np.load(lock["source_pose"])["matrices"]
    assert np.array_equal(source, np.load(P / "input.npz")["matrices"])
    report = {
        "old_source_hashes_checked": len(lock["sha256"]),
        "frozen_e_inputs_unchanged": True,
        "svg": [],
        "visual_acceptance": "not claimed; E contains existing 3D defects",
    }
    for dest in [P, *[P / "checks" / v for v in ["palm", "back", "oblique"]]]:
        data = strict_read(dest / "manifest.json")
        assert data["metadata"]["input_sha256"] == sha(dest / "input.npz")
        assert data["metadata"]["standard_curve_resource_sha256"] == sha(
            P / "standard-curves-v2.json"
        )
        if dest != P:
            freeze_lock = read(dest / "input-lock.json")
            assert sha(Path(freeze_lock["source_pose"])) == freeze_lock["source_pose_sha256"]
            assert np.array_equal(
                np.load(dest / "input.npz")["matrices"],
                np.load(freeze_lock["source_pose"])["matrices"],
            )
        for layer in ["outline", "structure", "final", "structure-conservative"]:
            file = dest / (layer + ".svg")
            text = file.read_text(encoding="utf8")
            r = ET.fromstring(text)
            assert "currentColor" in text and "clipPath" not in text
            md = json.loads(next(e for e in r.iter() if e.tag.endswith("metadata")).text)
            assert md["publication_ready"] is False and md["default_changed"] is False
            assert md["input_sha256"] == sha(dest / "input.npz")
            assert not any(e.tag.endswith("image") for e in r.iter())
            report["svg"].append({"file": str(file.relative_to(P)), "sha256": sha(file)})
    for name, expected in read(P / "before/hashes.json").items():
        assert sha(P / "before" / name) == expected
    results = read(P / "browser-check/results.json")
    for name, row in results.items():
        source = P / "final.svg" if name.startswith("E") else P / "checks" / name / "final.svg"
        assert row["source_sha256"] == sha(source)
    report["preview"] = results
    report["branch"] = subprocess.check_output(
        ["git", "branch", "--show-current"], cwd=ROOT, text=True
    ).strip()
    report["head"] = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    report["tracked_diff"] = subprocess.check_output(
        ["git", "diff", "--name-only"], cwd=ROOT, text=True
    ).splitlines()
    report["staged_diff"] = subprocess.check_output(
        ["git", "diff", "--cached", "--name-only"], cwd=ROOT, text=True
    ).splitlines()
    report["new_code_sha256"] = {
        str(f.relative_to(ROOT)): sha(f) for f in Path(__file__).parent.glob("*.py")
    }
    (P / "verification.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print(
        "Verified",
        len(report["svg"]),
        "actual vector exports;",
        report["old_source_hashes_checked"],
        "prior hashes; tracked diff:",
        report["tracked_diff"],
        flush=True,
    )
    return report


if __name__ == "__main__":
    verify()
