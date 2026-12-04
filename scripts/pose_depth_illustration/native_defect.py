"""Reuse existing bounded native weight trial; no new scan or asset adoption."""

from render import *
from dataclasses import replace
from pose_phase0.metrics import apply

spec = read(ROOT / "output/pose-phase0/native/extraction.json")
source = ROOT / "output/pose-phase1b/actions/thumb-opposition-20"
t = np.load(ROOT / "output/pose-phase1b/comparison/thumb-opposition-20/A_native/pose.npz")[
    "matrices"
]
sk = make_skeleton(a, t)
manifest = {}
for kind, folder in [
    ("native", source),
    ("weight-candidate", ROOT / "output/pose-phase1b/weight-trial-v2/thumb-opposition-20"),
]:
    meshes = []
    for side in SIDES:
        original = np.load(source / (side + ".npz"))
        d = np.load(folder / (side + ".npz"))
        reg = np.linalg.inv(original["transforms"][1])
        g = np.eye(4)
        g[:3, :3] = np.diag([-1, 1, -1]) if side == "left" else np.eye(3)
        g[:3, 3] = [-0.11 if side == "left" else 0.11, 0.35, 0]
        v = d["vertices"] @ (g @ reg)[:3, :3].T + (g @ reg)[:3, 3]
        m = linear_blend_skin(getattr(a, side + "_mesh"), t)
        assert np.array_equal(d["faces"], original["faces"])
        meshes.append(
            replace(
                m,
                vertices=v,
                faces=d["faces"],
                source_mesh=replace(m.source_mesh, faces=d["faces"]),
            )
        )
    for label, direction in [("palm", (0, 0, -1)), ("oblique", (-0.45, 0, -0.893))]:
        cam = CameraSnapshot(tuple(-3 * np.array(direction)), (0, 0, 0), (0, 1, 0), direction)
        export(
            t,
            sk,
            cam,
            P / "native-defect" / kind / label,
            "native-defect/" + kind + "/" + label,
            meshes,
        )
    manifest[kind] = {
        "source": str(folder),
        "source_sha256": {s: sha(folder / (s + ".npz")) for s in SIDES},
        "complete_pose": str(folder / "full-pose.json"),
        "same_native_pose": True,
    }
manifest.update(
    policy=read(ROOT / "output/pose-phase1b/weight-trial-v2/weight-changes.json")["policy"],
    reused_existing_trial=True,
    adopted=False,
    publication_ready=False,
    scope="native full pose + bounded weight candidate, not C; no new skin texture; no corrected default asset",
    runtime="If adopted later, transfer the static base weights before native subdivision/export; this experiment uses already evaluated native meshes. Previous runtime equivalence verification remains separate.",
)
(P / "native-defect/manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
