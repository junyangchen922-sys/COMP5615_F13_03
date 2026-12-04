"""Optional nail-centre ablation, fixed complete native pose; never adopted."""

from depth import *
from curves import bind_curves, final_svg
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.pose_retarget import RetargetedPose
from fingerspelling_asset_generator.svg_asset import CameraSnapshot, SvgRenderOptions
from pose_phase0.projection import project_complete_pose
from pose_phase0.run import make_skeleton
from pose_phase1.render import raster
from xml.etree import ElementTree as ET

P = OUTPUT
out = P / "nail-candidate"
out.mkdir(exist_ok=True)
a = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
source = ROOT / "output/pose-phase1b/comparison/index-coordinated-40/A_native/pose.npz"
t = np.load(source)["matrices"]
sk = make_skeleton(a, t)
resource = bind_curves(a, True)
(out / "resource.json").write_text(json.dumps(resource, indent=2), encoding="utf8")
rows = {}
for view, direction in [("palm", (0, 0, -1)), ("back", (0, 0, 1))]:
    cam = CameraSnapshot(tuple(-3 * np.array(direction)), (0, 0, 0), (0, 1, 0), direction)
    pose = RetargetedPose(
        t, {"left": 1.0, "right": 1.0}, {}, method="native-complete-pose", render_skeleton=sk
    )
    ill = project_complete_pose(a, sk, cam, pose)
    svg, diag = final_svg(
        ill,
        SvgRenderOptions(
            "nail-candidate",
            "Nail candidate",
            "Bind geometric centre candidate, full native pose unchanged",
            "both",
        ),
        sk,
        cam,
        resource,
    )
    root = ET.fromstring(svg)
    md = next(e for e in root.iter() if e.tag.endswith("metadata"))
    rec = json.loads(md.text)
    rec.update(
        curve_resource="resource.json",
        manifest="manifest.json",
        publication_ready=False,
        adopted=False,
        pose_source_sha256=sha(source),
        conclusion="Geometric centring did not resolve folded-nail/edge ambiguity; no rollout.",
    )
    md.text = json.dumps(rec, sort_keys=True)
    svg = ET.tostring(root, encoding="unicode")
    (out / (view + ".svg")).write_text(svg, encoding="utf8")
    raster(svg, out / (view + ".png"))
    rows[view] = {"svg_sha256": sha(out / (view + ".svg")), "details": diag}
(out / "manifest.json").write_text(
    json.dumps(
        {
            "identity": "nail-centre-only-ablation",
            "publication_ready": False,
            "adopted": False,
            "pose_source": str(source),
            "pose_source_sha256": sha(source),
            "structure": "frozen structure extraction for isolation; not an improvement claim",
            "resource_sha256": sha(out / "resource.json"),
            "results": rows,
            "conclusion": "Folded nail remains hard to read. Candidate not promoted.",
        },
        indent=2,
    ),
    encoding="utf8",
)
