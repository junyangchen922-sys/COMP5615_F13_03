"""Read-only geometric diagnostics; no contact solver or repair."""

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pyvista as pv
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkCommonMath import vtkMatrix4x4
from vtkmodules.vtkFiltersModeling import vtkCollisionDetectionFilter


def self_hits(v, f):
    """Same VTK boundary test, all faces; exclude shared vertices and deduplicate."""
    mesh = pv.PolyData(v, np.column_stack([np.full(len(f), 3), f]).ravel())
    filt = vtkCollisionDetectionFilter()
    for k in (0, 1):
        filt.SetInputData(k, mesh)
        m = vtkMatrix4x4()
        m.Identity()
        filt.SetMatrix(k, m)
    filt.SetCollisionModeToAllContacts()
    filt.SetBoxTolerance(0.0)
    filt.SetCellTolerance(0.0)
    filt.SetNumberOfCellsPerNode(2)
    filt.Update()
    if not filt.GetNumberOfContacts():
        return []
    a = vtk_to_numpy(filt.GetContactCells(0))
    b = vtk_to_numpy(filt.GetContactCells(1))
    return sorted(
        {
            tuple(sorted((int(i), int(j))))
            for i, j in zip(a, b, strict=True)
            if i != j and not np.intersect1d(f[i], f[j]).size
        }
    )


def proper_crossings(a, b, eps=1e-7):
    """Independent strict edge/triangle crossings, native-length plane tolerance."""
    points = []
    for tri, target in ((a, b), (b, a)):
        normal = np.cross(target[1] - target[0], target[2] - target[0])
        normal /= np.linalg.norm(normal)
        for k in range(3):
            start = tri[k]
            end = tri[(k + 1) % 3]
            ds = np.dot(start - target[0], normal)
            de = np.dot(end - target[0], normal)
            if not (ds * de < 0 and abs(ds) > eps and abs(de) > eps):
                continue
            point = start + (end - start) * ds / (ds - de)
            mat = np.column_stack([target[1] - target[0], target[2] - target[0]])
            uv = np.linalg.lstsq(mat, point - target[0], rcond=None)[0]
            if uv.min() > 1e-6 and uv.sum() < 1 - 1e-6:
                points.append(point.tolist())
    return points


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True)
    p.add_argument("--audit", required=True)
    p.add_argument("--output", required=True)
    args = p.parse_args()
    dest = Path(args.output)
    if dest.exists():
        raise FileExistsError(dest)
    rows = {}
    t = time.perf_counter()
    for path in sorted(Path(args.input).glob("*.npz")):
        d = np.load(path, allow_pickle=False)
        side = path.stem.split("_")[0]
        v = d["vertices"]
        f = d["faces"]
        base = np.load(Path(args.audit) / f"{side}_neutral.npz")
        dominant = base["weights"].argmax(1)
        names = np.array(
            [
                "palm",
                "index",
                "index",
                "index",
                "middle",
                "middle",
                "middle",
                "pinky",
                "pinky",
                "pinky",
                "ring",
                "ring",
                "ring",
                "thumb",
                "thumb",
                "thumb",
            ]
        )
        labels = names[dominant]
        face_names = np.array(
            [
                max(set(labels[ids]), key=list(labels[ids]).count)
                if len(set(labels[ids])) < 3
                else "mixed"
                for ids in f
            ]
        )
        hits = self_hits(v, f)
        regions = {}
        strict = [
            {"faces": [aa, bb], "crossing_points_native": points}
            for aa, bb in hits
            if (points := proper_crossings(v[f[aa]], v[f[bb]]))
        ]
        for a, b in hits:
            key = "/".join(sorted([face_names[a], face_names[b]]))
            regions[key] = regions.get(key, 0) + 1
        cross = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
        areas = np.linalg.norm(cross, axis=1) / 2
        edges = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
        _, counts = np.unique(edges, axis=0, return_counts=True)
        rows[path.stem] = {
            "independently_confirmed_strict_crossing_pairs": len(strict),
            "strict_crossings": strict,
            "nonadjacent_intersecting_triangle_pairs": len(hits),
            "regions": regions,
            "all_pairs_face_indices": hits,
            "first_pair_centres_native": [
                (v[f[a]].mean(0).tolist(), v[f[b]].mean(0).tolist()) for a, b in hits[:5]
            ],
            "degenerate_faces_below_1e-12_native_area": int((areas < 1e-12).sum()),
            "boundary_edges": int((counts == 1).sum()),
            "nonmanifold_edges": int((counts > 2).sum()),
            "thumb_index_tip_vertex_gap_native": float(np.linalg.norm(v[744] - v[320])),
        }
    dest.write_text(
        json.dumps(
            {
                "method": (
                    "VTK triangle-boundary intersection, all faces, shared-vertex "
                    "neighbours excluded, symmetric pairs deduplicated"
                ),
                "box_tolerance": 0.0,
                "cell_tolerance": 0.0,
                "independent_plane_crossing_tolerance_native": 1e-7,
                "independent_barycentric_edge_exclusion": 1e-6,
                "units": "native MANO units; no metric depth claimed",
                "limitations": (
                    "Open wrist; no enclosed-volume or penetration-depth inference. "
                    "Coplanar/grazing contacts and fully contained disjoint surfaces can be "
                    "missed. Shared-vertex exclusion omits adjacent folds. Region labels "
                    "are approximate dominant weights, not authored anatomical boundaries. "
                    "Tip-vertex distance is not minimum skin clearance. Counts are not "
                    "naturalness scores."
                ),
                "seconds": time.perf_counter() - t,
                "cases": rows,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(json.dumps({k: v["regions"] for k, v in rows.items()}, indent=2))


if __name__ == "__main__":
    main()
