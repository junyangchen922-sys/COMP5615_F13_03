"""Optional second-stage MANO pose refinement; source skeleton is read-only."""

import numpy as np
import torch

from .capsules import segment_distance


class CapsuleMixin:
    def initialize_capsules(self):
        from scripts.mano_m01b.core import DT, FINGERS

        segments, radii, tags, levels = [], [], [], []
        dominant = self.layer.lbs_weights.numpy().argmax(1)
        for finger, (joint_ids, ids, _) in FINGERS.items():
            vertices = self.v0[np.isin(dominant, joint_ids)]
            for k in range(3):
                a, b = self.rest21[ids[k]], self.rest21[ids[k + 1]]
                direction = b - a
                t = (vertices - a) @ direction / (direction @ direction)
                mask = (t >= .15) & (t <= .85)
                distances = np.linalg.norm(vertices - (a + t[:, None] * direction), axis=1)
                radius = float(np.percentile(distances[mask], 90)) if mask.any() else .006
                radii.append(np.clip(radius, .003, .014))
                segments.append([ids[k], ids[k + 1]])
                tags.append(finger)
                levels.append(k)
        self.capsule_segments = np.asarray(segments)
        self.capsule_radii = torch.tensor(radii, dtype=DT)
        self.capsule_pairs = np.array([(i, j) for i in range(15) for j in range(i + 1, 15)
                                      if tags[i] != tags[j] and not (levels[i] == levels[j] == 0)])

    def proxy(self, points, root):
        # Retain the existing finger/palm check as well as continuous finger capsules.
        old = super().proxy(points, root)
        i, j = self.capsule_pairs.T
        ends = points[self.capsule_segments]
        distance = segment_distance(ends[i, 0], ends[i, 1], ends[j, 0], ends[j, 1])
        penetration = torch.relu(self.capsule_radii[i] + self.capsule_radii[j] - distance - .0005)
        return torch.cat([old, penetration])
