"""Pose / surface diagnostics, explicit units and no production side effects."""

from __future__ import annotations

import numpy as np
import pyvista as pv
from scipy.spatial.transform import Rotation
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkCommonMath import vtkMatrix4x4
from vtkmodules.vtkFiltersCore import vtkImplicitPolyDataDistance
from vtkmodules.vtkFiltersModeling import vtkCollisionDetectionFilter


def stats(values):
    a = np.asarray(values, float)
    if not len(a):
        return {"count": 0, "rms": None, "p50": None, "p95": None, "p99": None, "max": None}
    return {
        "count": len(a),
        "rms": float(np.sqrt(np.mean(a * a))),
        **{f"p{p}": float(np.percentile(a, p)) for p in (50, 95, 99)},
        "max": float(a.max()),
    }


def rigid_part(matrix):
    u, s, vt = np.linalg.svd(np.asarray(matrix)[:3, :3])
    correction = np.eye(3)
    correction[2, 2] = np.linalg.det(u @ vt)
    return u @ correction @ vt, s


def bone_frame(head, tail):
    y = np.asarray(tail) - head
    y = y / np.linalg.norm(y)
    helper = np.array([0.0, 0.0, 1.0])
    if abs(helper @ y) > 0.95:
        helper = np.array([1.0, 0.0, 0.0])
    x = np.cross(y, helper)
    x /= np.linalg.norm(x)
    z = np.cross(x, y)
    return np.column_stack([x, y, z])


def apply(t, p):
    return t[:3, :3] @ np.asarray(p) + t[:3, 3]


def rotation_diagnostics(a, b, rest_axes):
    ra, sa = rigid_part(a)
    rb, sb = rigid_part(b)
    qa = ra @ rest_axes
    qb = rb @ rest_axes
    rel = qa.T @ qb
    q = Rotation.from_matrix(rel).as_quat()  # x,y,z,w; local bone axis is +Y.
    n = np.hypot(q[1], q[3])
    twist = (
        None
        if n < 1e-8
        else float((np.degrees(2 * np.arctan2(q[1] / n, q[3] / n)) + 180) % 360 - 180)
    )
    return {
        "global_rotation_deg": float(np.degrees(Rotation.from_matrix(rel).magnitude())),
        "axial_twist_signed_deg": twist,
        "twist_axis": "A posed local +Y",
        "A_principal_scales": sa.tolist(),
        "B_principal_scales": sb.tolist(),
    }


def pose_metrics(asset, a, b, rest_axes):
    rows = []
    lookup = {x.name: i for i, x in enumerate(asset.rig.bones)}
    for i, bone in enumerate(asset.rig.bones):
        ah, at = apply(a[i], bone.rest_head), apply(a[i], bone.rest_tail)
        bh, bt = apply(b[i], bone.rest_head), apply(b[i], bone.rest_tail)
        la = np.linalg.norm(at - ah)
        lb = np.linalg.norm(bt - bh)
        ax = rest_axes.get(bone.name, bone_frame(bone.rest_head, bone.rest_tail))
        row = {
            "bone": bone.name,
            **rotation_diagnostics(a[i], b[i], ax),
            "head_error_mm": float(np.linalg.norm(ah - bh) * 1000),
            "tail_error_mm": float(np.linalg.norm(at - bt) * 1000),
            "A_length_mm": float(la * 1000),
            "B_length_mm": float(lb * 1000),
            "length_change_percent": float((lb / la - 1) * 100),
            "A_head": ah.tolist(),
            "B_head": bh.tolist(),
        }
        if bone.parent in lookup:
            j = lookup[bone.parent]
            parent = asset.rig.bones[j]
            px = rest_axes.get(parent.name, bone_frame(parent.rest_head, parent.rest_tail))
            ar = rigid_part(a[j])[0] @ px
            br = rigid_part(b[j])[0] @ px
            al = ar.T @ rigid_part(a[i])[0] @ ax
            bl = br.T @ rigid_part(b[i])[0] @ ax
            row["local_rotation_deg"] = float(
                np.degrees(Rotation.from_matrix(al.T @ bl).magnitude())
            )
            row["A_parent_attachment_gap_mm"] = float(
                np.linalg.norm(ah - apply(a[j], bone.rest_head)) * 1000
            )
            row["B_parent_attachment_gap_mm"] = float(
                np.linalg.norm(bh - apply(b[j], bone.rest_head)) * 1000
            )
        rows.append(row)
    return {
        "bones": rows,
        "global_rotation_deg": stats([x["global_rotation_deg"] for x in rows]),
        "abs_twist_deg": stats(
            [
                abs(x["axial_twist_signed_deg"])
                for x in rows
                if x["axial_twist_signed_deg"] is not None
            ]
        ),
        "abs_length_change_percent": stats([abs(x["length_change_percent"]) for x in rows]),
        "note": (
            "Rotation uses polar decomposition to separate scale/shear; local "
            "rotations use authored rest axes when available. Twist is not a c"
            "omplete diagnosis."
        ),
    }


def poly(vertices, faces):
    return pv.PolyData(vertices, np.column_stack([np.full(len(faces), 3), faces]).ravel())


def surface_metrics(a, b, faces):
    d = np.linalg.norm(a - b, axis=1)
    worst = int(np.argmax(d))
    tri = a[faces]
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1) / 2
    centroid_error = np.linalg.norm(a[faces].mean(axis=1) - b[faces].mean(axis=1), axis=1)
    nearest = []
    rng = np.random.default_rng(20260908)
    ids = rng.choice(len(faces), size=512, replace=True, p=area / area.sum())
    for source, target in ((a, b), (b, a)):
        distance = vtkImplicitPolyDataDistance()
        distance.SetInput(poly(target, faces))
        nearest.extend(abs(distance.EvaluateFunction(p)) for p in source[faces[ids]].mean(axis=1))
    return {
        "corresponding_vertices_mm": stats(d * 1000),
        "area_weighted_face_centroid_rms_mm": float(
            np.sqrt(np.sum(area * centroid_error**2) / area.sum()) * 1000
        ),
        "sampled_symmetric_nearest_surface_mm": stats(np.array(nearest) * 1000),
        "worst_vertex": worst,
        "worst_A_world_m": a[worst].tolist(),
        "worst_B_world_m": b[worst].tolist(),
        "sampling": (
            "512 area-weighted face centroids per direction, fixed seed; corre"
            "spondence uses ALL vertices; nearest-distance signs deliberately "
            "discarded for open cuff meshes."
        ),
    }


def intersections(a, fa, b, fb, same_mesh=False):
    if not len(fa) or not len(fb):
        return {"triangle_pairs": 0, "first_pair": None}
    filt = vtkCollisionDetectionFilter()
    filt.SetInputData(0, poly(a, fa))
    filt.SetInputData(1, poly(b, fb))
    for i in (0, 1):
        m = vtkMatrix4x4()
        m.Identity()
        filt.SetMatrix(i, m)
    filt.SetCollisionModeToAllContacts()
    filt.SetBoxTolerance(0.0)
    filt.SetCellTolerance(0.0)
    filt.SetNumberOfCellsPerNode(2)
    filt.Update()
    n = filt.GetNumberOfContacts()
    if not n:
        return {"triangle_pairs": 0, "first_pair": None}
    ia = vtk_to_numpy(filt.GetContactCells(0))
    ib = vtk_to_numpy(filt.GetContactCells(1))
    pairs = []
    for i, j in zip(ia, ib, strict=True):
        if same_mesh and np.intersect1d(fa[i], fb[j]).size:
            continue
        pairs.append((int(i), int(j)))
    return {"triangle_pairs": len(pairs), "first_pair": pairs[0] if pairs else None}


def contact_metrics(meshes, asset):
    inter = intersections(meshes[0].vertices, meshes[0].faces, meshes[1].vertices, meshes[1].faces)
    self_rows = {}
    for side, mesh, source in zip(
        ("left", "right"), meshes, (asset.left_mesh, asset.right_mesh), strict=True
    ):
        # Dominant skin bone labels group surface into anatomical digits.
        dominant = source.joint_indices[
            np.arange(len(source.vertices)), source.joint_weights.argmax(axis=1)
        ]
        names = np.array([asset.rig.bones[i].name for i in dominant])
        groups = {}
        for digit in ("thumb", "index", "middle", "ring", "pinky"):
            labels = np.array([digit in n and not n.startswith("palm_") for n in names])
            groups[digit] = mesh.faces[labels[mesh.faces].sum(axis=1) >= 2]
        checks = {}
        keys = list(groups)
        for i, k in enumerate(keys):
            for j in keys[i + 1 :]:
                hit = intersections(mesh.vertices, groups[k], mesh.vertices, groups[j], True)
                if hit["triangle_pairs"]:
                    checks[k + "/" + j] = hit
        self_rows[side] = checks
    return {
        "interhand": inter,
        "interdigit_self": self_rows,
        "limitations": (
            "Triangle boundary intersections, NOT penetration volume/depth or "
            "contact validity. Coplanar contacts may be missed. Shared-vertex "
            "neighbours excluded. Dominant-weight digit grouping omits same-di"
            "git folds, palm-digit collisions, and fine boundary regions. Open"
            " cuffs prevent reliable signed inside/outside tests."
        ),
    }
