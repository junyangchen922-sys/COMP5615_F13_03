"""Re-export original complete-pose projections after a style-only code change.
Only this task's local cache is read; cache matrices must match saved full pose.
The public reproduction entry computes all projections afresh.
"""

from render import *
from fingerspelling_asset_generator.illustration_fidelity import _deduplicate_structure
import pickle
from dataclasses import replace

for cache in sorted(P.rglob("projection.pkl")):
    dest = cache.parent
    record = read(dest / "manifest.json")
    ill = pickle.loads(cache.read_bytes())
    t = np.load(dest / "pose.npz")["matrices"]
    assert np.array_equal(ill.pose.bone_transforms, t)
    identity = record["identity"]
    sk = ill.pose.render_skeleton
    cam = CameraSnapshot(**record["camera"]["camera"])
    direction = lr._unit(np.array(cam.direction), "direction")
    right = lr._unit(np.cross(direction, cam.view_up), "right")
    up = np.cross(right, direction)
    origin = np.array(
        [[v.x, v.y, v.z] for v in (sk.body.left_shoulder, sk.body.right_shoulder)]
    ).mean(0)
    start = time.perf_counter()
    projected = [
        lr._project_vertices(m.vertices, origin, right, up, ill.art.scale, ill.art.anchor)
        for m in ill.meshes
    ]
    z = [
        depth_buffer(p, m.vertices, m.faces, direction, ill.art.view_box)
        for p, m in zip(projected, ill.meshes)
    ]
    combined = np.minimum(*z)
    structures = {}
    sdiag = {}
    for s, p, m, b in zip(SIDES, projected, ill.meshes, z):
        lines, sdiag[s] = visible_structure(p, m, direction, combined, b, ill.art.view_box)
        structures[s] = _deduplicate_structure(lines)
    new = replace(ill, structures=structures)
    opts = SvgRenderOptions(
        identity, identity, "Experimental output; visual acceptance pending", "both"
    )
    structure_s = time.perf_counter() - start
    for style in ["structure", "final"]:
        start = time.perf_counter()
        try:
            if style == "final" and not identity.startswith("native-defect"):
                svg, diag = final_svg(new, opts, sk, cam, resource)
                record["details"] = diag
            else:
                svg = render_fidelity_svg(new, opts, textures=False)
            (dest / (style + ".svg")).write_text(svg, encoding="utf8")
            raster(svg, dest / (style + ".png"))
            record["exports"][style] = {
                "status": "strict-exported",
                "sha256": sha(dest / (style + ".svg")),
                "seconds": time.perf_counter() - start,
            }
        except ContourVectorizationError as e:
            raise  # never keep an old success on failed re-export
    record["structure"] = sdiag
    record["timing_s"]["revised_structure"] = structure_s
    record["resource_sha256"] = sha(P / "standard-curves.json")
    record["style_code_sha256"] = {
        n: sha(ROOT / "scripts/pose_depth_illustration" / n) for n in ["curves.py", "structure.py"]
    }
    record["projection_cache"] = (
        "original complete matrices checked equal; shaded pose unchanged; replay computes fresh"
    )
    (dest / "manifest.json").write_text(
        json.dumps(
            record,
            indent=2,
            default=lambda v: v.item() if isinstance(v, np.generic) else v.tolist(),
        ),
        encoding="utf8",
    )
    print(dest.relative_to(P), flush=True)
