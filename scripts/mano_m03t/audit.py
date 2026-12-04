"""Hash provenance, exact full-pose replay and hand identity, before variants."""

import subprocess

import numpy as np
from common import OUT, ROOT, read, save, sha
from fingerspelling_asset_generator import line_art_renderer as lr
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from pose_phase0.run import endpoints
from pose_phase2a.inputs import load_case


def main():
    protect = read(ROOT / "output/mano-m02rv1/protection.json")["files"].copy()
    for folder in ["scripts/mano_m02rv1", "output/mano-m02rv1"]:
        for f in (ROOT / folder).rglob("*"):
            if f.is_file() and "profile" not in f.parts and "__pycache__" not in f.parts:
                protect[f.relative_to(ROOT).as_posix()] = sha(f)
    for f in (ROOT / "docs/demo").glob("*M02*.md"):
        protect[f.relative_to(ROOT).as_posix()] = sha(f)
    save(
        OUT / "protection.json",
        {
            "files": protect,
            "HEAD": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        },
    )
    old = read(ROOT / "output/g01b/prepared/E_05/prepared.json")
    protocol = read(ROOT / "scripts/mano_m02r/protocol.json")
    lock = read(ROOT / "output/line-readability/input-lock.json")
    records = {}
    mismatches = []
    for mapping in [
        protocol["locked_files"],
        lock["sha256"],
        {"output/line-readability/input.npz": lock["arrays_sha256"]},
    ]:
        for n, h in mapping.items():
            f = ROOT / n
            actual = sha(f)
            records[n.replace("\\", "/")] = {
                "expected": h,
                "actual": actual,
                "bytes": f.stat().st_size,
            }
            if actual != h:
                mismatches.append(n)
    assert not mismatches, mismatches
    a = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
    t = np.load(ROOT / "output/pose-depth-illustration/real/E_05/render-only/pose.npz")["matrices"]
    frozen = dict(np.load(ROOT / "output/line-readability/input.npz"))
    sk, cam, pts, pixels, meta, photo, folder = load_case(a, "E_05")
    assert sha(photo) == old["sources"][0]["sha256"]
    rec = {
        "hashes": records,
        "asset": "Hands Rigged candidate v1, NOT MANO",
        "photo": str(photo),
        "photo_sha256": sha(photo),
        "hand_identity": {
            "left": "anatomical left / image-right open hand / runtime .L",
            "right": "anatomical right / image-left pointing hand / runtime .R",
        },
        "camera": lock["camera"],
        "photo_letterbox": old["transforms"],
        "replay": {},
        "observed_pixels": {s: p.tolist() for s, p in pixels.items()},
        "model_joints": {},
        "request_order": old["reference_order"],
        "request_fingerprint": "a14fe48f94d4508dfd39673a842f413319c1ea710601070ddd50e338344b484f",
        "publication_ready": False,
    }
    for s in ["left", "right"]:
        mesh = linear_blend_skin(getattr(a, s + "_mesh"), t)
        delta = np.abs(mesh.vertices - frozen[s + "_vertices"]).max()
        assert delta < 1e-12
        p = lr._project_vertices(
            mesh.vertices,
            frozen["origin"],
            frozen["right"],
            frozen["up"],
            float(frozen["scale"]),
            (256, 160),
        )
        assert np.max(np.abs(p - frozen[s + "_projected"])) < 1e-10
        rec["replay"][s] = {
            "mesh_max_abs_m": float(delta),
            "faces_equal": bool(np.array_equal(mesh.faces, frozen[s + "_faces"])),
        }
        rec["model_joints"][s] = endpoints(a, t, s).tolist()
    rec["PNG2048"] = {
        "path": "output/mano-m02r/comparison/actual-original-2048.png",
        "sha256": sha(ROOT / "output/mano-m02r/comparison/actual-original-2048.png"),
    }
    rec["source_note"] = (
        "Photo handedness agrees with saved detector identities and palm/thumb layout; source mirroring before acquisition unknown."
    )
    save(OUT / "provenance.json", rec)
    print("Exact restored meshes/projections", rec["replay"])
    print("original photo", photo)


if __name__ == "__main__":
    main()
