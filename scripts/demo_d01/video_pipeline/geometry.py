"""Orthographic material rasterization and visibility tested ink transport."""

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import map_coordinates

from ..rendering import camera_basis


@dataclass
class Buffer:
    vertices: dict
    q: dict
    z: dict
    depth: np.ndarray
    gid: np.ndarray
    bary: np.ndarray


class Projector:
    def __init__(self, scene, camera, hands, size):
        self.scene, self.hands, self.size = scene, hands, size
        self.direction, self.right, self.up = camera_basis(camera)
        self.focus = np.asarray(camera["focal_point"])
        self.scale = 256 / camera["parallel_scale"]
        self.resolution = size / 512
        self.faces = [h.hand.mesh.faces for h in scene.hands]
        self.offsets = [0, len(self.faces[0])]

    def project(self, vertices):
        return np.c_[
            256 + (vertices - self.focus) @ self.right * self.scale,
            256 - (vertices - self.focus) @ self.up * self.scale,
        ]

    def raster(self):
        n = self.size
        depth = np.full((n, n), np.inf, np.float32)
        ids = np.full((n, n), -1, np.int32)
        bary = np.zeros((n, n, 3), np.float32)
        vertices = {h: self.scene.vertices(h) for h in self.hands}
        q = {h: self.project(v) * self.resolution for h, v in vertices.items()}
        z = {h: v @ self.direction for h, v in vertices.items()}
        for h in self.hands:
            for i, face in enumerate(self.faces[h]):
                p = q[h][face]
                lo = np.maximum(np.floor(p.min(0)).astype(int), 0)
                hi = np.minimum(np.ceil(p.max(0)).astype(int), n - 1)
                if np.any(hi < lo):
                    continue
                den = (p[1, 1] - p[2, 1]) * (p[0, 0] - p[2, 0]) + (p[2, 0] - p[1, 0]) * (
                    p[0, 1] - p[2, 1]
                )
                if abs(den) < 1e-10:
                    continue
                yy, xx = np.mgrid[lo[1] : hi[1] + 1, lo[0] : hi[0] + 1] + 0.5
                a = (
                    (p[1, 1] - p[2, 1]) * (xx - p[2, 0]) + (p[2, 0] - p[1, 0]) * (yy - p[2, 1])
                ) / den
                b = (
                    (p[2, 1] - p[0, 1]) * (xx - p[2, 0]) + (p[0, 0] - p[2, 0]) * (yy - p[2, 1])
                ) / den
                weights = np.stack([a, b, 1 - a - b], axis=-1)
                zz = weights @ z[h][face]
                sl = np.s_[lo[1] : hi[1] + 1, lo[0] : hi[0] + 1]
                use = (weights.min(-1) >= -1e-6) & (zz < depth[sl])
                depth[sl][use] = zz[use]
                ids[sl][use] = i + self.offsets[h]
                bary[sl][use] = weights[use]
        return Buffer(vertices, q, z, depth, ids, bary)

    def sample(self, source, ink, target):
        out = np.full((self.size, self.size), 255, np.uint8)
        known = np.zeros(out.shape, bool)
        for h in self.hands:
            lo = self.offsets[h]
            yy, xx = np.nonzero((target.gid >= lo) & (target.gid < lo + len(self.faces[h])))
            if not len(xx):
                continue
            ids = target.gid[yy, xx]
            faces = self.faces[h][ids - lo]
            weights = target.bary[yy, xx]
            uv = np.einsum("ni,nij->nj", weights, source.q[h][faces]) - 0.5
            zz = np.einsum("ni,ni->n", weights, source.z[h][faces])
            sx, sy = np.rint(uv).astype(int).T
            valid = np.zeros(len(xx), bool)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    px, py = sx + dx, sy + dy
                    inside = (px >= 0) & (px < self.size) & (py >= 0) & (py < self.size)
                    cx, cy = np.clip(px, 0, self.size - 1), np.clip(py, 0, self.size - 1)
                    valid |= inside & (
                        (source.gid[cy, cx] == ids) | (abs(source.depth[cy, cx] - zz) < 0.0008)
                    )
            color = map_coordinates(ink, [uv[:, 1], uv[:, 0]], order=1, mode="constant", cval=255)
            out[yy[valid], xx[valid]] = color[valid]
            known[yy[valid], xx[valid]] = True
        return out, known

    def palm_faces(self):
        result = []
        for hand in self.scene.hands:
            # Fixed material labels, not changing image-space palm segmentation.
            regions = hand.guard.face_regions
            result.extend(np.asarray(regions) == "palm")
        return np.asarray(result, bool)


def camera_checked(camera):
    for name in ("position", "focal_point", "view_up"):
        value = np.asarray(camera[name], float)
        if value.shape != (3,) or not np.isfinite(value).all():
            raise ValueError("Camera needs finite 3D vectors")
    scale = float(camera["parallel_scale"])
    if not np.isfinite(scale) or not 0.01 <= scale <= 2:
        raise ValueError("Invalid orthographic camera scale")
    basis = camera_basis(camera)
    if not all(np.isfinite(v).all() for v in basis):
        raise ValueError("Camera direction and up vector are degenerate")
    return camera
