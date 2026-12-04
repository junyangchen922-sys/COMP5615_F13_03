"""Fresh output only; no edits to default or frozen history."""

from depth import *
import subprocess
from curves import bind_curves
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset

out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=False)
env = dict(os.environ, POSE_DEPTH_OUTPUT=str(out))
a = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
(out / "standard-curves.json").write_text(json.dumps(bind_curves(a), indent=2), encoding="utf8")
for script, args in [
    ("real.py", []),
    ("joint_depth.py", []),
    ("render.py", ["fixed"]),
    ("render.py", ["real"]),
    ("render.py", ["joint"]),
    ("native_defect.py", []),
    ("nail_candidate.py", []),
    ("evidence.py", []),
    ("finalize.py", []),
    ("browser_check.py", []),
    ("gallery.py", []),
    ("verify.py", []),
]:
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/pose_depth_illustration" / script), *args],
        cwd=ROOT,
        env=env,
        check=True,
    )
