"""Bounded E/F/M depth experiment. Existing reports are inputs, never outputs."""

from depth import *
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from pose_phase1b.evaluate import render_real
from pose_phase0.metrics import contact_metrics
from pose_phase0.run import endpoints

P = OUTPUT
P.mkdir(exist_ok=True)
protected = {
    str(f.relative_to(ROOT)): sha(f)
    for folder in [
        "scripts/pose_phase1b",
        "scripts/pose_phase2a",
        "fingerspelling-asset-generator/src",
        "hand-assets/blendswap-hands-rigged-cc0-candidate-v1",
    ]
    for f in (ROOT / folder).rglob("*")
    if f.is_file() and "__pycache__" not in str(f)
}
lock = P / "baseline-lock.json"
if not lock.exists():
    lock.write_text(json.dumps(protected, indent=2), encoding="utf8")
a = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
rigs = {s: load_rig(a, s, ROOT / "output/pose-phase0/native/extraction.json") for s in SIDES}
summary = {}
for name in PRIMARY:
    dest = P / "real" / name
    dest.mkdir(parents=True, exist_ok=False)
    sk, cam, points, pixels, meta, photo, src = load_case(a, name)
    scale = read(ROOT / "output/pose-phase2a/ablation-audit.json")[name]["shared_scale"]
    audit = {
        "case": name,
        "image": str(photo),
        "image_sha256": sha(photo),
        "source": str(src),
        "source_sha256": {f.name: sha(f) for f in src.glob("*.json")},
        "image_transform": meta,
        "raw_observations_m": {s: p.tolist() for s, p in points.items()},
        "pixels": {s: p.tolist() for s, p in pixels.items()},
        "wrist_z_excluded_from_measurements": {s: float(points[s][0, 2]) for s in SIDES},
        "cross_hand_depth": "unknown; F local sourced ordinal hypothesis stored separately",
        "same_uniform_shape_scale": scale,
    }
    (dest / "input-audit.json").write_text(json.dumps(audit, indent=2), encoding="utf8")
    rows = {}
    for branch in ["observed", "reflected-seed"]:
        start = time.perf_counter()
        t = np.tile(np.eye(4), (len(a.rig.bones), 1, 1))
        solutions = {}
        for s, r in rigs.items():
            t[list(r.asset_indices)], solutions[s] = solve(r, points[s], scale, branch)
        np.savez_compressed(dest / (branch + ".npz"), matrices=t)
        meshes = [linear_blend_skin(getattr(a, s + "_mesh"), t) for s in SIDES]
        render_real(meshes, sk, cam, dest / (branch + ".png"))
        contacts = contact_metrics(meshes, a)
        rows[branch] = {
            "solutions": solutions,
            "surfaces": contacts,
            "xy_rms_px": {
                s: float(
                    np.sqrt(
                        np.mean(
                            np.sum((to_pixels(endpoints(a, t, s), meta) - pixels[s]) ** 2, axis=1)
                        )
                    )
                )
                for s in SIDES
            },
            "contact_truth": "unknown",
            "selected_as_unique_solution": False,
        }
        (dest / (branch + ".json")).write_text(json.dumps(rows[branch], indent=2), encoding="utf8")
        print(name, branch, rows[branch]["xy_rms_px"], flush=True)
        if name == "F_05" and branch == "observed":
            annotation = read(
                ROOT / "output/pose-phase2a/surface-order-probe/source-annotations.json"
            )
            rays = []
            for px in annotation["pixels"]:
                hits = {s: ray(m, px, meta) for s, m in zip(SIDES, meshes)}
                if all(v is not None for v in hits.values()):
                    rays.append(
                        {
                            "pixel": px,
                            "rays": hits,
                            "right_offset_upper_bound_m": hits["left"][0] - hits["right"][1],
                        }
                    )
            # Opaque, noninterpenetrating *local* ray intervals imply an upper
            # bound, not a measured contact depth. No attraction or gap target.
            bound = min(q["right_offset_upper_bound_m"] for q in rays)
            delta = min(0.0, bound - 0.0005)
            cand = t.copy()
            cand[list(rigs["right"].asset_indices), 2, 3] += delta
            np.savez_compressed(dest / "ordinal-depth-candidate.npz", matrices=cand)
            newmeshes = [linear_blend_skin(getattr(a, s + "_mesh"), cand) for s in SIDES]
            render_real(newmeshes, sk, cam, dest / "ordinal-depth-candidate.png")
            result = {
                "source_annotation": annotation,
                "samples": rays,
                "unknown_elsewhere": True,
                "relative_right_z_interval_m": [None, bound],
                "display_candidate_right_z_m": delta,
                "selection": "minimum translation satisfying three local solid-ray intervals; candidate ONLY",
                "not_a_contact_measurement": True,
                "xy_change_max_m": float(abs(cand[:, :2] - t[:, :2]).max()),
                "sample_gap_mm": [(q["right_offset_upper_bound_m"] - delta) * 1000 for q in rays],
                "cross_surface_diagnostics": contact_metrics(newmeshes, a),
                "adopted": False,
                "limitation": "A rigid relative depth can correct local ordering but may open implausible gaps elsewhere. Interval has no measured lower bound.",
            }
            (dest / "ordinal-depth.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    summary[name] = rows
(P / "real-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
