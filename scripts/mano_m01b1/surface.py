"""Experimental surface crossing coverage; not an inside test or skin-depth metric."""

import numpy as np
import torch


def escape_depth(a, b):
    """Triangle SAT minimum translational escape, native units; zero at mere contact.

    Normals and edge cross axes suffice for noncoplanar triangles. Near-parallel
    axes are ignored. This is NOT signed skin penetration depth, containment,
    or an open-wrist inside/outside test. Region adjacency is handled separately.
    """
    ea = torch.roll(a, -1, 1) - a
    eb = torch.roll(b, -1, 1) - b
    axes = torch.cat(
        [
            torch.linalg.cross(ea[:, 0], ea[:, 1])[:, None],
            torch.linalg.cross(eb[:, 0], eb[:, 1])[:, None],
            torch.linalg.cross(ea[:, :, None, :], eb[:, None, :, :], dim=-1).reshape(-1, 9, 3),
        ],
        1,
    )
    norm = torch.linalg.vector_norm(axes, dim=-1)
    axes = axes / norm.clamp_min(1e-14)[..., None]
    pa = torch.einsum("nvc,nac->nav", a, axes)
    pb = torch.einsum("nvc,nac->nav", b, axes)
    overlap = torch.minimum(pa.amax(-1) - pb.amin(-1), pb.amax(-1) - pa.amin(-1))
    overlap = torch.where(norm > 1e-12, overlap, torch.full_like(overlap, 1.0))
    return overlap.amin(-1).clamp_min(0)


class SurfaceCrossings:
    def __init__(self, faces, weights):
        self.faces = np.asarray(faces)
        names = np.array([0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5])
        vr = names[np.asarray(weights).argmax(1)]
        self.regions = np.array([np.bincount(vr[t], minlength=6).argmax() for t in faces])
        i, j = np.triu_indices(len(faces), 1)
        use = (self.regions[i] != self.regions[j]) & (self.regions[i] > 0) & (self.regions[j] > 0)
        i, j = i[use], j[use]
        adjacent = (faces[i, :, None] == faces[j, None, :]).any((1, 2))
        self.pairs = np.c_[i[~adjacent], j[~adjacent]]
        self.group_names = [(a, b) for a in range(1, 6) for b in range(a + 1, 6)]
        self.groups = np.array(
            [
                self.group_names.index(tuple(sorted((self.regions[a], self.regions[b]))))
                for a, b in self.pairs
            ]
        )

    def select(self, v):
        tri = v[self.faces]
        lo = tri.min(1)
        hi = tri.max(1)
        i, j = self.pairs.T
        mask = (np.minimum(hi[i], hi[j]) - np.maximum(lo[i], lo[j]) >= -1e-9).all(1)
        return self.pairs[mask], self.groups[mask]

    def residual(self, v, pairs, groups, tolerance=1e-7):
        # Broadphase is discrete but contributes only zero terms at its boundary.
        if len(pairs) == 0:
            return v.sum() * torch.zeros(10, dtype=v.dtype)
        tri = v[self.faces]
        depth = torch.relu(escape_depth(tri[pairs[:, 0]], tri[pairs[:, 1]]) - tolerance)
        return torch.stack(
            [torch.sqrt((depth[groups == k] ** 2).sum() + 1e-20) - 1e-10 for k in range(10)]
        )

    def diagnose(self, v):
        pairs, groups = self.select(v)
        with torch.no_grad():
            tri = torch.tensor(v[self.faces], dtype=torch.float64)
            depths = (
                escape_depth(tri[pairs[:, 0]], tri[pairs[:, 1]]).numpy()
                if len(pairs)
                else np.array([])
            )
        active = depths > 1e-7
        return {
            "crossing_pairs": int(active.sum()),
            "face_pairs": pairs[active].tolist(),
            "groups": groups[active].tolist(),
            "escape_native": depths[active].tolist(),
            "max_escape_native": float(depths.max()) if len(depths) else 0.0,
            "not_skin_penetration_depth": True,
        }
