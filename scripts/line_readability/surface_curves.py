"""Experimental bind-surface standard cues. No pose or letter-specific drawing.

Attachment derives from frozen surface-resource implementation; changes are
explicit here so the previous resource and renderer remain reproducible.
"""

from freeze import *


def bind_curves(asset, geometric_nails=True):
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
            angle = np.linspace(np.pi * 0.80, np.pi * 2.20, 97)
            center = dip * 0.43 + tip * 0.57
            width = min(0.006, length * 0.24)
            height = length * 0.27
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
                t = np.linspace(-1, 1, 97)
                width = min(0.0026, np.linalg.norm(p[start + offset + 1] - center) * 0.14)
                curve = center + t[:, None] * wide * width + (t * t - 1)[:, None] * axis * 0.0009
                cn = n - axis * (n @ axis)
                cn /= np.linalg.norm(cn)
                attach(finger + "-joint-" + str(offset), "joint-crease", finger, "palm", curve, cn)
                # A short dorsal knuckle arc, not a full-width crease or a
                # geometric finger boundary. Same resource rule for all digits.
                width = min(0.0035, np.linalg.norm(p[start + offset + 1] - center) * 0.16)
                curve = center + t[:, None] * wide * width + (1 - t * t)[:, None] * axis * 0.0015
                attach(
                    finger + "-dorsal-joint-" + str(offset),
                    "dorsal-joint",
                    finger,
                    "dorsal",
                    curve,
                    cn,
                )

        def bez(a, b, c):
            t = np.linspace(0, 1, 129)[:, None]
            return (1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * c

        longitudinal = p[9] - p[0]
        longitudinal -= n * (longitudinal @ n)
        longitudinal -= across * (longitudinal @ across)
        longitudinal /= np.linalg.norm(longitudinal)
        palm_length = np.linalg.norm(p[9] - p[0])
        palm_width = np.linalg.norm(p[5] - p[17])

        def palm(u, v):
            return p[0] + across * (u * palm_width) + longitudinal * (v * palm_length)

        # Standardized, modest skin cues in normalized bind-palm coordinates.
        # They describe palm/back orientation, never repair a contact boundary.
        attach(
            "central-palm",
            "palm-crease",
            "palm",
            "palm",
            bez(palm(-0.32, 0.43), palm(-0.10, 0.45), palm(0.05, 0.57)),
        )
        attach(
            "distal-palm",
            "palm-crease",
            "palm",
            "palm",
            bez(palm(-0.30, 0.77), palm(0, 0.72), palm(0.35, 0.82)),
        )
        attach(
            "thenar-arc",
            "thenar-crease",
            "palm",
            "palm",
            bez(palm(0.45, 0.75), palm(-0.08, 0.55), palm(0.16, 0.20)),
        )
        result[side] = rows
        result[side + "_rejected"] = rejected
    return {
        "schema": "standard-bound-curves/2-line-readability",
        "asset": "blendswap-hands-rigged-cc0-candidate-v1",
        "scope": "This exact mesh topology and bind pose; not FPS compatible",
        "surface_basis": "Phase1B explicit asset-level palmar annotation",
        "fallback": "none; missing rays reject whole curve",
        "thenar_crease": "standard semantic cue; native groove separately diagnosed",
        "hands": result,
    }
