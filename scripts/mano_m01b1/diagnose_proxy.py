# ruff: noqa: E402
"""Old sphere coverage audit using saved actual triangle crossings."""

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/mano_m01b1"))
from audit import MODELS, OLD, OUT, Solver, dump, read


def main():
    s = Solver(MODELS, read(OLD / "protocol.json"))
    rows = []
    old = read(ROOT / "output/mano-m01b/visuals-v01/mesh_diagnostics.json")
    tags = np.array([s.axis_records[str(i + 1)]["finger"] for i in range(15)])
    names = np.concatenate([["palm"], tags])
    vertex_regions = names[s.layer.lbs_weights.numpy().argmax(1)]
    for route in ["B-P", "B-H"]:
        d = np.load(OLD / "F_05/01_right" / route / "solved.npz")
        v = d["raw_vertices"]
        f = s.layer.faces
        fr = np.array(
            [max(sorted(set(vertex_regions[t])), key=list(vertex_regions[t]).count) for t in f]
        )
        rec = next(
            r
            for r in old
            if r["folder"] == "F_05/01_right" and r["route"] == route and r["stage"] == "solved"
        )
        c = np.array(
            [(1 - t) * d["points21"][a] + t * d["points21"][b] for a, b, t in s.sphere_specs]
        )
        r = s.radii.numpy()
        pairgap = (
            np.linalg.norm(c[s.pairs[:, 0]] - c[s.pairs[:, 1]], axis=1)
            - r[s.pairs[:, 0]]
            - r[s.pairs[:, 1]]
        )
        evidence = []
        for a, b in rec["face_pairs"]:
            if fr[a] == fr[b] or "palm" in [fr[a], fr[b]]:
                continue
            # closest surface face centroids, not claimed exact intersection point.
            mid = (v[f[a]].mean(0) + v[f[b]].mean(0)) / 2
            distances = np.linalg.norm(c - mid, axis=1) - r
            ia = [i for i in range(30) if list(__import__("core").FINGERS)[i // 6] == fr[a]]
            ib = [i for i in range(30) if list(__import__("core").FINGERS)[i // 6] == fr[b]]
            i = min(ia, key=lambda x: distances[x])
            j = min(ib, key=lambda x: distances[x])
            excluded = tuple(sorted((i, j))) not in {tuple(x) for x in s.pairs}
            evidence.append(
                {
                    "faces": [a, b],
                    "regions": [fr[a], fr[b]],
                    "nearest_spheres": [i, j],
                    "levels": [i % 6 // 2, j % 6 // 2],
                    "excluded": excluded,
                    "surface_centroid_outside_sphere_native": [
                        float(distances[i]),
                        float(distances[j]),
                    ],
                }
            )
        rows.append(
            {
                "route": route,
                "minimum_included_sphere_surface_gap_native": float(pairgap.min()),
                "crossings": evidence,
                "excluded_nearest_count": sum(x["excluded"] for x in evidence),
            }
        )
        np.savez_compressed(
            OUT / f"{route}_old_proxy.npz",
            centers=c,
            radii=r,
            points=d["points21"],
            vertices=v,
            faces=f,
        )
    dump(OUT / "proxy-diagnosis.json", rows)
    print(
        [
            (
                r["route"],
                len(r["crossings"]),
                r["excluded_nearest_count"],
                r["minimum_included_sphere_surface_gap_native"],
            )
            for r in rows
        ]
    )


if __name__ == "__main__":
    main()
