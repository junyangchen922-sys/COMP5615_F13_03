# ruff: noqa: E402
"""Focused contracts: actual-surface coverage, contact zero-force, constraints, restore."""

import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
from audit import MODELS, OLD, OUT, dump, read
from candidate import DT, Candidate
from surface import SurfaceCrossings


def tube(center, radius=0.008, length=0.035, n=16):
    # closed two-ring phalanx proxy solely for contact tests, not used by solver.
    angle = np.arange(n) * 2 * np.pi / n
    v = (
        np.array(
            [
                [radius * np.cos(a), y, radius * np.sin(a)]
                for y in [-length / 2, length / 2]
                for a in angle
            ]
        )
        + center
    )
    v = np.vstack(
        [v, np.array(center) + [0, -length / 2, 0], np.array(center) + [0, length / 2, 0]]
    )
    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces.extend([[i, j, n + i], [j, n + j, n + i], [2 * n, j, i], [2 * n + 1, n + i, n + j]])
    return v, np.array(faces)


def main():
    out = OUT / "contract-v01"
    out.mkdir(exist_ok=False)
    cfg = read(OUT / "candidate-protocol.json")
    s = Candidate(MODELS, cfg, True, True)
    records = {}
    contact = {}
    for label, space in [
        ("separated", 0.003),
        ("near", 0.000001),
        ("touching", 0.0),
        ("crossing", -0.002),
    ]:
        a, fa = tube([0, 0, 0])
        b, fb = tube([0.016 + space, 0, 0.00000001])
        f = np.r_[fa, fb + len(a)]
        v = np.r_[a, b]
        w = np.zeros((len(v), 16))
        w[: len(a), 1] = 1
        w[len(a) :, 4] = 1
        surface = SurfaceCrossings(f, w)
        pairs, groups = surface.select(v)
        vt = torch.tensor(v, dtype=DT, requires_grad=True)
        res = surface.residual(vt, pairs, groups)
        loss = (res**2).sum()
        loss.backward()
        rec = surface.diagnose(v)
        rec["max_gradient"] = float(vt.grad.abs().max())
        contact[label] = rec
    assert contact["crossing"]["crossing_pairs"] > 0
    assert all(
        contact[k]["crossing_pairs"] == 0 and contact[k]["max_gradient"] == 0
        for k in ["separated", "near", "touching"]
    )
    records["phalanx_proxy_contact"] = contact
    # No route-conditioned objective. Reference held equal for this identity test.
    obs = read(OLD / "E_05/01_left/observation.json")
    c = read(OLD / "E_05/01_left/common.json")
    d = np.load(OLD / "E_05/01_left/B-P/initial.npz")
    x = d["x"]
    xt = torch.tensor(x, dtype=DT)
    s.reference = s.rotations(xt[:45].reshape(15, 3))
    s.active = s.surface.select(d["raw_vertices"])
    r = s.residual(xt, obs, c).detach().numpy()
    other = dict(obs, route="B-H", initialization_source="irrelevant metadata")
    records["route_objective_max_difference"] = float(
        abs(r - s.residual(xt, other, c).detach().numpy()).max()
    )
    assert records["route_objective_max_difference"] == 0
    # Same valid zero shape and local matrices, no illegal bone scale or double mirror.
    paths = list((OUT / "target-v01").glob("*/*/*/*/solved.npz")) + list(
        (OUT / "sidechecks-v01").glob("*/*/*/*/solved.npz")
    )
    restore = []
    for p in paths:
        st = read(p.with_suffix(".json"))
        parent = p.parent.parent
        o = read(parent / "observation.json")
        common = read(parent / "common.json")
        saved = np.load(p)
        xx = np.array(st["x"])
        arr, m = s.snapshot(xx, o, common)
        err = float(abs(arr["raw_vertices"] - saved["raw_vertices"]).max())
        assert err < 1e-12 and np.isfinite(arr["raw_vertices"]).all()
        assert m["bone_length_max_change_native"] < 1e-10
        if o["side"] == "left":
            assert np.array_equal(arr["faces"], s.layer.faces[:, [0, 2, 1]])
        assert np.all(saved["betas"] == 0)
        restore.append(
            {
                "file": str(p.relative_to(ROOT)),
                "max_error": err,
                "max_bone_change": m["bone_length_max_change_native"],
            }
        )
    records["restore"] = restore
    # Explicit zero-data/degenerate conflicts never accepted.
    bad = dict(c, degenerate_palm=True)
    _, info = s.solve(x, obs, bad)
    assert not info["numerical_converged"]
    records["degenerate"] = info
    # Forward vs reverse optimization valid-input equivalence in a no-repair arm.

    fresh = Candidate(MODELS, cfg, False, False)
    z, inf = fresh.solve(x, obs, c)
    target = np.load(OLD / "E_05/01_left/B-P/solved.npz")["x"]
    records["forward_ad_no_repair_vs_frozen"] = {
        "max_x_error": float(abs(z - target).max()),
        "rms": fresh.snapshot(z, obs, c)[1]["rms_pixels"],
        "info": inf,
    }
    # Precise old source is separately frozen; this number documents numerical path changes.
    dump(out / "checks.json", records)
    print(
        {
            "contact": {k: v["crossing_pairs"] for k, v in contact.items()},
            "restores": len(restore),
            "forward_x_difference": records["forward_ad_no_repair_vs_frozen"]["max_x_error"],
        }
    )


if __name__ == "__main__":
    main()
