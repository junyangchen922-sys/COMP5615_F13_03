"""Asset-specific standard curves, authored in bind space and stored as anchors.
No screen-space drawing, no learned texture, no global palm visibility gate.
"""

from depth import *
from dataclasses import replace
import cv2
from xml.etree import ElementTree as ET
from fingerspelling_asset_generator import line_art_renderer as lr
from fingerspelling_asset_generator.surface_structure import depth_buffer
from fingerspelling_asset_generator.illustration_fidelity import (
    render_fidelity_svg,
    _rounded_command,
)


def bind_curves(asset, geometric_nails=False):
    axes = read(ROOT / "scripts/pose_phase1b/asset_axes.json")
    result = {}
    for side in SIDES:
        mesh = getattr(asset, side + "_mesh")
        p = mesh.rest_landmarks
        n = np.array(axes["hands"][side]["palmar_direction_bind_m"])
        n /= np.linalg.norm(n)
        triangles = mesh.vertices[mesh.faces]
        normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
        normal /= np.maximum(np.linalg.norm(normal, axis=1)[:, None], 1e-12)
        across = p[5] - p[17]
        across -= n * (across @ n)
        across /= np.linalg.norm(across)
        along = np.cross(n, across)
        xy = np.stack([triangles @ across, triangles @ along], axis=-1)
        rows = []
        rejected = []

        def attach(cid, kind, region, surface, points, cast_normal=None):
            # Strict semantic region + bind surface hemisphere. No fall-through
            # to an adjacent finger when a source curve cannot be attached.
            mask = np.array(mesh.face_regions) == region
            cn = n if cast_normal is None else cast_normal
            ca = across - cn * (across @ cn)
            ca /= np.linalg.norm(ca)
            cb = np.cross(cn, ca)
            mask &= (normal @ cn) * (1 if surface == "palm" else -1) > 0.15
            local_xy = np.stack([triangles @ ca, triangles @ cb], axis=-1)
            ids = np.flatnonzero(mask)
            tri = local_xy[ids]
            aa = tri[:, 1] - tri[:, 0]
            bb = tri[:, 2] - tri[:, 0]
            den = aa[:, 0] * bb[:, 1] - aa[:, 1] * bb[:, 0]
            anchors = []
            for point in points:
                q = np.array([point @ ca, point @ cb])
                v = q - tri[:, 0]
                ok = abs(den) > 1e-12
                u = np.divide(
                    v[:, 0] * bb[:, 1] - v[:, 1] * bb[:, 0], den, out=np.zeros(len(den)), where=ok
                )
                w = np.divide(
                    aa[:, 0] * v[:, 1] - aa[:, 1] * v[:, 0], den, out=np.zeros(len(den)), where=ok
                )
                valid = np.flatnonzero(ok & (u >= 0) & (w >= 0) & (u + w <= 1))
                if not len(valid):
                    rejected.append(
                        {
                            "id": side + "-" + cid,
                            "reason": "no ray hit in required anatomical region/surface",
                        }
                    )
                    return
                bary = np.column_stack([1 - u[valid] - w[valid], u[valid], w[valid]])
                depth = np.sum((triangles[ids[valid]] @ cn) * bary, axis=1)
                k = int(np.argmax(depth) if surface == "palm" else np.argmin(depth))
                j = valid[k]
                anchors.append({"triangle": int(ids[j]), "barycentric": bary[k].tolist()})
            pts = np.array([np.array(v["barycentric"]) @ triangles[v["triangle"]] for v in anchors])
            jump = np.linalg.norm(np.diff(pts, axis=0), axis=1)
            if len(jump) and jump.max() > 0.009:
                rejected.append({"id": side + "-" + cid, "reason": "bind continuity exceeds 9 mm"})
                return
            rows.append(
                {
                    "id": side + "-" + cid,
                    "kind": kind,
                    "region": region,
                    "surface": surface,
                    "anchors": anchors,
                    "max_bind_step_m": float(jump.max()),
                }
            )

        for finger, start in [
            ("thumb", 1),
            ("index", 5),
            ("middle", 9),
            ("ring", 13),
            ("pinky", 17),
        ]:
            dip, tip = p[start + 2 : start + 4]
            axis = tip - dip
            length = np.linalg.norm(axis)
            axis /= length
            wide = np.cross(n, axis)
            wide /= np.linalg.norm(wide)
            # Rounded nail plate outline; all five digits use same proportions.
            angle = np.linspace(0, 2 * np.pi, 49)
            center = dip * 0.43 + tip * 0.57
            width = min(0.0045, length * 0.16)
            height = length * 0.20
            if geometric_nails:
                cn = n - axis * (n @ axis)
                cn /= np.linalg.norm(cn)
                centers = triangles.mean(axis=1)
                u = (centers - dip) @ axis
                ids = np.flatnonzero(
                    (np.array(mesh.face_regions) == finger)
                    & (normal @ cn < -0.25)
                    & (u > 0.25 * length)
                    & (u < 0.85 * length)
                )
                if len(ids) > 10:
                    q0, q1 = np.quantile(centers[ids] @ wide, [0.05, 0.95])
                    center += wide * ((q0 + q1) * 0.5 - center @ wide)
                    width = min(0.0075, (q1 - q0) * 0.32)
                    height = length * 0.27
            curve = (
                center
                + np.cos(angle)[:, None] * wide * width
                + np.sin(angle)[:, None] * axis * height
            )
            cn = n - axis * (n @ axis)
            cn /= np.linalg.norm(cn)
            attach(finger + "-nail", "nail", finger, "dorsal", curve, cn)
            for offset in [1, 2]:
                center = p[start + offset]
                axis = p[start + offset + 1] - p[start + offset - 1]
                axis /= np.linalg.norm(axis)
                wide = np.cross(n, axis)
                wide /= np.linalg.norm(wide)
                t = np.linspace(-1, 1, 25)
                width = min(0.0026, np.linalg.norm(p[start + offset + 1] - center) * 0.14)
                curve = center + t[:, None] * wide * width + (t * t - 1)[:, None] * axis * 0.0009
                attach(finger + "-joint-" + str(offset), "joint-crease", finger, "palm", curve)

        def bez(a, b, c):
            t = np.linspace(0, 1, 49)[:, None]
            return (1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * c

        center = p[0] * 0.43 + p[9] * 0.57
        width = np.linalg.norm(p[5] - p[17]) * 0.28
        attach(
            "central-palm",
            "palm-crease",
            "palm",
            "palm",
            bez(center - across * width, center - along * 0.005, center + across * width),
        )
        center = p[0] * 0.22 + p[9] * 0.78
        attach(
            "distal-palm",
            "palm-crease",
            "palm",
            "palm",
            bez(
                center - across * width * 0.8, center - along * 0.003, center + across * width * 0.8
            ),
        )
        # Thenar line intentionally omitted: known native groove must remain
        # visible as an asset defect, not be cosmetically covered by a new line.
        result[side] = rows
        result[side + "_rejected"] = rejected
    return {
        "schema": "standard-bound-curves/1",
        "asset": "blendswap-hands-rigged-cc0-candidate-v1",
        "scope": "This exact mesh topology and bind pose; not FPS compatible",
        "surface_basis": "Phase1B explicit asset-level palmar annotation",
        "fallback": "none; missing rays reject whole curve",
        "thenar_crease": "omitted to avoid masking known defect",
        "hands": result,
    }


def project_curves(illustration, sk, cam, resource):
    art = illustration.art
    direction = lr._unit(np.array(cam.direction), "direction")
    right = lr._unit(np.cross(direction, cam.view_up), "right")
    up = np.cross(right, direction)
    origin = np.array(
        [[v.x, v.y, v.z] for v in (sk.body.left_shoulder, sk.body.right_shoulder)]
    ).mean(0)
    proj = [
        lr._project_vertices(m.vertices, origin, right, up, art.scale, art.anchor)
        for m in illustration.meshes
    ]
    buffers = [
        depth_buffer(p, m.vertices, m.faces, direction, art.view_box)
        for p, m in zip(proj, illustration.meshes)
    ]
    zbuf = np.minimum(*buffers)
    paths = {}
    diag = {}
    for side, mesh, xy in zip(SIDES, illustration.meshes, proj):
        paths[side] = []
        diag[side] = []
        tri = mesh.vertices[mesh.faces]
        for c in resource["hands"][side]:
            ids = np.array([v["triangle"] for v in c["anchors"]])
            bary = np.array([v["barycentric"] for v in c["anchors"]])
            p = np.sum(tri[ids] * bary[:, :, None], axis=1)
            q = lr._project_vertices(p, origin, right, up, art.scale, art.anchor)
            # Interpolate normals from adjacent geometric samples and evaluate
            # visibility on the actual deformed local patch, even a folded nail.
            norm = np.cross(tri[ids, 1] - tri[ids, 0], tri[ids, 2] - tri[ids, 0])
            norm /= np.maximum(np.linalg.norm(norm, axis=1)[:, None], 1e-12)
            px = np.rint((q - np.array(art.view_box[:2])) * 3).astype(int)
            valid = (
                (px[:, 0] >= 0)
                & (px[:, 1] >= 0)
                & (px[:, 0] < zbuf.shape[1])
                & (px[:, 1] < zbuf.shape[0])
            )
            xx = np.clip(px[:, 0], 0, zbuf.shape[1] - 1)
            yy = np.clip(px[:, 1], 0, zbuf.shape[0] - 1)
            facing = norm @ direction < -0.08
            depth = p @ direction
            visible = (
                valid & facing & (depth - zbuf[yy, xx] < 0.0008) & (depth - zbuf[yy, xx] > -0.003)
            )
            # No closing across hidden runs. No global palm/dorsal culling.
            if c["kind"] == "nail" and visible.all():
                parts = [q]
            else:
                if c["kind"] == "nail" and (~visible).any():
                    start = np.flatnonzero(~visible)[0]
                    q = np.roll(q, -start, axis=0)
                    visible = np.roll(visible, -start)
                cuts = np.flatnonzero(np.diff(np.r_[False, visible, False]))
                parts = [q[a:b] for a, b in zip(cuts[::2], cuts[1::2])]
            kept = []
            for part in parts:
                if len(part) < 3:
                    continue
                length = np.linalg.norm(np.diff(part, axis=0), axis=1).sum()
                if length < 2.5:
                    continue
                # A curve near an occlusion edge cannot obscure that edge.
                bounds = illustration.structures[side]
                if bounds:
                    bp = np.array([v for line in bounds for v in line])
                    near = np.linalg.norm(part[:, None] - bp[None], axis=2).min(axis=1)
                    if np.mean(near < 1.4) > 0.4:
                        continue
                kept.append(part)
                paths[side].append((c, part))
            diag[side].append(
                {
                    "id": c["id"],
                    "kind": c["kind"],
                    "candidate_samples": len(ids),
                    "front_facing_samples": int(facing.sum()),
                    "visible_samples": int(visible.sum()),
                    "retained_fragments": len(kept),
                }
            )
    return paths, diag


def final_svg(illustration, options, sk, cam, resource):
    root = ET.fromstring(render_fidelity_svg(illustration, options, textures=False))
    ns = "{http://www.w3.org/2000/svg}"
    paths, diag = project_curves(illustration, sk, cam, resource)
    for side in SIDES:
        group = next(e for e in root.iter() if e.get("id") == "hand-" + side)
        details = ET.SubElement(
            group,
            ns + "g",
            {
                "id": side + "-bound-standard-details",
                "fill": "none",
                "stroke": "currentColor",
                "stroke-width": "1.35",
                "stroke-linecap": "round",
                "stroke-linejoin": "round",
            },
        )
        for i, (c, p) in enumerate(paths[side]):
            ET.SubElement(
                details,
                ns + "path",
                {
                    "id": c["id"] + "-" + str(i),
                    "class": c["kind"],
                    "d": _rounded_command(tuple(map(tuple, p))),
                },
            )
    md = next(e for e in root.iter() if e.tag.endswith("metadata"))
    record = json.loads(md.text)
    record.update(
        publication_ready=False,
        experimental_style="standard-bound-curves-v1",
        curve_resource="../../standard-curves.json",
        detail_diagnostics=diag,
        default_changed=False,
    )
    md.text = json.dumps(record, sort_keys=True)
    return ET.tostring(root, encoding="unicode"), diag
