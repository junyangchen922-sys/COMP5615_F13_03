"""Differentiable segment distances for a conservative finger collision proxy."""

import torch


def point_segment_distance(point, start, end):
    direction = end - start
    t = ((point - start) * direction).sum(-1) / (direction.square().sum(-1).clamp_min(1e-16))
    nearest = start + t.clamp(0, 1)[..., None] * direction
    return (point - nearest).square().sum(-1).clamp_min(1e-20).sqrt()


def segment_distance(a, b, c, d):
    """Interior closest points plus all four endpoint/segment candidates."""
    u, v, w = b - a, d - c, a - c
    aa, bb, cc = u.square().sum(-1), (u * v).sum(-1), v.square().sum(-1)
    dd, ee = (u * w).sum(-1), (v * w).sum(-1)
    denom = aa * cc - bb.square()
    safe = denom.clamp_min(1e-20)
    s, t = (bb * ee - cc * dd) / safe, (aa * ee - bb * dd) / safe
    valid = (denom > 1e-16) & (s >= 0) & (s <= 1) & (t >= 0) & (t <= 1)
    interior = ((a + s[..., None] * u) - (c + t[..., None] * v)).square().sum(-1).clamp_min(1e-20).sqrt()
    interior = torch.where(valid, interior, torch.full_like(interior, 1e6))
    return torch.stack([interior, point_segment_distance(a, c, d),
                        point_segment_distance(b, c, d), point_segment_distance(c, a, b),
                        point_segment_distance(d, a, b)]).min(0).values
