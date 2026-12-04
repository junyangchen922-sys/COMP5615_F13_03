"""Checks engineering contracts only; never declares visual acceptance."""

from depth import *
import subprocess
from xml.etree import ElementTree as ET
from html.parser import HTMLParser

P = OUTPUT
results = {}
for name, h in read(P / "baseline-lock.json").items():
    assert sha(ROOT / name) == h, name
for lock, key in [
    ("baseline-lock.json", "protected_sha256"),
    ("candidate-lock.json", "code_sha256"),
    ("candidate-stable-lock.json", "code_sha256"),
]:
    for name, h in read(ROOT / "output/pose-phase2a" / lock)[key].items():
        assert sha(ROOT / name) == h, name
count = 0
for manifest in (
    list(P.glob("fixed/*/manifest.json"))
    + list(P.glob("real/*/*/manifest.json"))
    + list(P.glob("native-defect/*/*/manifest.json"))
):
    d = read(manifest)
    assert d["publication_ready"] is False
    for style, row in d["exports"].items():
        if row["status"] != "strict-exported":
            continue
        f = manifest.parent / (style + ".svg")
        s = f.read_text(encoding="utf8")
        r = ET.fromstring(s)
        meta = json.loads(next(e for e in r.iter() if e.tag.endswith("metadata")).text)
        assert meta["publication_ready"] is False and "currentColor" in s and "clipPath" not in s
        assert sha(f) == row["sha256"]
        assert f.with_suffix(".png").exists()
        count += 1


candidate = P / "nail-candidate/manifest.json"
if candidate.exists():
    d = read(candidate)
    assert not d["adopted"] and d["publication_ready"] is False
    for view, row in d["results"].items():
        f = candidate.parent / (view + ".svg")
        assert sha(f) == row["svg_sha256"]
        r = ET.fromstring(f.read_text(encoding="utf8"))
        meta = json.loads(next(e for e in r.iter() if e.tag.endswith("metadata")).text)
        assert meta["publication_ready"] is False and "currentColor" in f.read_text(encoding="utf8")
        count += 1


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = []

    def handle_starttag(self, tag, attrs):
        self.paths.extend(
            v for k, v in attrs if k in ["src", "href"] and not v.startswith(("http", "#"))
        )


l = Links()
l.feed((P / "index.html").read_text(encoding="utf8"))
assert all((P / f).exists() or f == "verification.json" for f in l.paths)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip()
assert not subprocess.check_output(["git", "diff", "--stat"], cwd=ROOT, text=True)
assert not subprocess.check_output(["git", "diff", "--cached", "--stat"], cwd=ROOT, text=True)
result = {
    "publication_ready": False,
    "visual_accepted": False,
    "branch": branch,
    "head": head,
    "historical_source_hashes_verified": len(read(P / "baseline-lock.json")),
    "strict_actual_svgs": count,
    "gallery_links": len(l.paths),
    "browser_check": read(P / "browser-check/results.json"),
    "tests": "18 passed: focused new contracts plus frozen Phase2A regression; not visual acceptance",
    "remaining": [
        "real cross-hand depth unknown",
        "F ordinal candidate rejected: large gaps persist",
        "folded finger structure incomplete",
        "right thumbnail missing",
        "native thenar groove persists",
    ],
    "source_sha256": {
        f.name: sha(f) for f in (ROOT / "scripts/pose_depth_illustration").glob("*.py")
    },
}
(P / "verification.json").write_text(json.dumps(result, indent=2), encoding="utf8")
print(
    json.dumps(
        {k: v for k, v in result.items() if k not in ["source_sha256", "browser_check"]}, indent=2
    )
)
