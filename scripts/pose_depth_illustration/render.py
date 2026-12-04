"""Actual strict exports for separate real and full-pose rendering tracks."""

from depth import *
from curves import final_svg
from dataclasses import replace, asdict
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.illustration_fidelity import (
    render_fidelity_svg,
    _deduplicate_structure,
)
from fingerspelling_asset_generator.pose_retarget import RetargetedPose
from fingerspelling_asset_generator.svg_asset import SvgRenderOptions, CameraSnapshot
from fingerspelling_asset_generator.contour_vectorizer import ContourVectorizationError
from fingerspelling_asset_generator import line_art_renderer as lr
from fingerspelling_asset_generator.surface_structure import depth_buffer
from pose_phase0.projection import project_complete_pose
from pose_phase0.run import make_skeleton, endpoints
from pose_phase1b.evaluate import render_real
from pose_phase1.render import raster
from structure import visible_structure

P = OUTPUT
a = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
resource = read(P / "standard-curves.json")


def export(t, sk, cam, dest, identity, meshes_override=None):
    dest.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    meshes = (
        meshes_override
        if meshes_override is not None
        else [linear_blend_skin(getattr(a, s + "_mesh"), t) for s in SIDES]
    )
    shade_start = time.perf_counter()
    camera = render_real(meshes, sk, cam, dest / "shaded.png")
    shade_s = time.perf_counter() - shade_start
    pose = RetargetedPose(
        t,
        {"left": 1.0, "right": 1.0},
        {},
        method="independent-depth-illustration",
        render_skeleton=sk,
    )
    from native_projection import project_complete_pose as supplied_projection

    art_start = time.perf_counter()
    ill = supplied_projection(a, sk, cam, pose, meshes_override)
    project_s = time.perf_counter() - art_start
    # Recompute structures with the same matrices, camera, scale and z buffers.
    direction = lr._unit(np.array(cam.direction), "direction")
    right = lr._unit(np.cross(direction, cam.view_up), "right")
    up = np.cross(right, direction)
    origin = np.array(
        [[v.x, v.y, v.z] for v in (sk.body.left_shoulder, sk.body.right_shoulder)]
    ).mean(0)
    projected = [
        lr._project_vertices(m.vertices, origin, right, up, ill.art.scale, ill.art.anchor)
        for m in meshes
    ]
    z = [
        depth_buffer(p, m.vertices, m.faces, direction, ill.art.view_box)
        for p, m in zip(projected, meshes)
    ]
    combined = np.minimum(*z)
    structures = {}
    sdiag = {}
    for s, p, m, b in zip(SIDES, projected, meshes, z):
        lines, sdiag[s] = visible_structure(p, m, direction, combined, b, ill.art.view_box)
        structures[s] = _deduplicate_structure(lines)
    new = replace(ill, structures=structures)
    options = SvgRenderOptions(
        identity, identity, "Experimental output; visual acceptance pending", "both"
    )
    exports = {}
    diag = {}
    for label, fn in [
        ("old-final", lambda: (render_fidelity_svg(ill, options, textures=True), {})),
        ("old-structure", lambda: (render_fidelity_svg(ill, options, textures=False), {})),
        ("structure", lambda: (render_fidelity_svg(new, options, textures=False), {})),
        (
            "final",
            lambda: (
                final_svg(new, options, sk, cam, resource)
                if meshes_override is None
                else (render_fidelity_svg(new, options, textures=False), {})
            ),
        ),
    ]:
        t0 = time.perf_counter()
        try:
            svg, details = fn()
            assert "currentColor" in svg and "clipPath" not in svg
            (dest / (label + ".svg")).write_text(svg, encoding="utf8")
            raster(svg, dest / (label + ".png"))
            exports[label] = {
                "status": "strict-exported",
                "sha256": sha(dest / (label + ".svg")),
                "seconds": time.perf_counter() - t0,
            }
            if details:
                diag = details
        except ContourVectorizationError as e:
            exports[label] = {"status": "strict-rejected", "error": str(e)}
    np.savez_compressed(dest / "pose.npz", matrices=t)
    rec = {
        "identity": identity,
        "photo_solution": identity.startswith("real/"),
        "camera": camera,
        "pose_sha256": sha(dest / "pose.npz"),
        "publication_ready": False,
        "default_changed": False,
        "exports": exports,
        "structure": sdiag,
        "details": diag,
        "native_thenar_groove": "preserved, not a new solver error",
        "timing_s": {
            "shade": shade_s,
            "original_projection": project_s,
            "total": time.perf_counter() - start,
        },
        "resource_sha256": sha(P / "standard-curves.json"),
        "detail_policy": "bind triangle+barycentric; local normal+combined depth; no global palm gate",
        "fallback": False,
    }
    (dest / "manifest.json").write_text(
        json.dumps(
            rec, indent=2, default=lambda v: v.item() if isinstance(v, np.generic) else v.tolist()
        ),
        encoding="utf8",
    )
    print(identity, exports, flush=True)


if __name__ == "__main__":
    track = sys.argv[1] if len(sys.argv) > 1 else "fixed"
    if track == "fixed":
        src = ROOT / "output/pose-phase1b/comparison/index-coordinated-40/A_native/pose.npz"
        t = np.load(src)["matrices"]
        sk = make_skeleton(a, t)
        for label, direction in [
            ("palm", (0, 0, -1)),
            ("oblique", (-0.45, 0, -0.893)),
            ("back", (0, 0, 1)),
        ]:
            cam = CameraSnapshot(tuple(-3 * np.array(direction)), (0, 0, 0), (0, 1, 0), direction)
            export(t, sk, cam, P / "fixed" / label, "fixed/native-index-coordinated-40/" + label)
    elif track == "joint":
        sk, cam, *_ = load_case(a, "F_05")
        export(
            np.load(P / "real/F_05/joint-depth-candidate.npz")["matrices"],
            sk,
            cam,
            P / "real/F_05/joint-depth-export",
            "real/F_05/joint-depth-candidate-not-accepted",
        )
    else:
        for name in PRIMARY:
            sk, cam, *_ = load_case(a, name)
            base = np.load(ROOT / "output/pose-phase2a/results" / name / "C_2A/pose.npz")[
                "matrices"
            ]
            # Rendering-only treatment of the frozen true-input result: isolate
            # illustration change from the new, not yet accepted depth solver.
            export(
                base,
                sk,
                cam,
                P / "real" / name / "render-only",
                "real/" + name + "/frozen-2A-pose-new-illustration",
            )
            path = (
                P
                / "real"
                / name
                / ("ordinal-depth-candidate.npz" if name == "F_05" else "observed.npz")
            )
            export(
                np.load(path)["matrices"],
                sk,
                cam,
                P / "real" / name / "depth-candidate",
                "real/" + name + "/depth-candidate-not-accepted",
            )
