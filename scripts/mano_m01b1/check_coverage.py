# ruff: noqa: E402
import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
from audit import MODELS, OLD, OUT, dump, read
from candidate import DT, Candidate
from surface import escape_depth


def main():
    cfg = read(OLD / "protocol.json")
    cfg["b1"] = {
        "reference_weight": 0.8,
        "surface_weight": 2.0,
        "surface_sigma_native": 0.001,
        "surface_tolerance_native": 1e-7,
    }
    out = OUT / "coverage-v01"
    out.mkdir(exist_ok=False)
    s = Candidate(MODELS, cfg, True, True)
    records = []
    for name in ["F_05/01_right", "E_05/01_left", "open_A0/00_left"]:
        for r in ["B-P", "B-H"]:
            d = np.load(OLD / name / r / "solved.npz")
            t = time.perf_counter()
            rec = s.surface.diagnose(d["raw_vertices"])
            rec.update(case=name, route=r, seconds=time.perf_counter() - t)
            records.append(rec)
    dump(out / "real_detection.json", records)
    # Noncoplanar two triangles: crossing, tangent and separated. Independent from fingers.
    a = torch.tensor([[[-1.0, 0, 0], [1, 0, 0], [0, 1, 0]]], dtype=DT) * 0.01
    b = torch.tensor([[[0, 0.2, -1], [0, 0.2, 1], [0, -1, 0]]], dtype=DT) * 0.01
    vals = {}
    for label, offset in [
        ("crossing", 0.0),
        ("tangent", 0.01),
        ("separated", 0.01001),
        ("near", 0.010000001),
    ]:
        moved = b + torch.tensor([0, 0, offset], dtype=DT)
        vals[label] = float(escape_depth(a, moved))
    assert (
        vals["crossing"] > 0
        and vals["tangent"] == 0
        and vals["separated"] == 0
        and vals["near"] == 0
    )
    obs = read(OLD / "F_05/01_right/observation.json")
    common = read(OLD / "F_05/01_right/common.json")
    x = np.load(OLD / "F_05/01_right/B-P/solved.npz")["x"]
    xt = torch.tensor(x, dtype=DT, requires_grad=True)
    s.reference = s.rotations(xt[:45].reshape(15, 3)).detach()
    s.active = s.surface.select(s.geometry(xt)[0].vertices[0].detach().numpy())

    def f(z):
        return s.residual(z, obs, common)

    jr = torch.autograd.functional.jacobian(f, xt, vectorize=True).detach().numpy()
    jf = (
        torch.autograd.functional.jacobian(f, xt, vectorize=True, strategy="forward-mode")
        .detach()
        .numpy()
    )
    eps = 1e-6
    numeric = np.column_stack(
        [
            (
                f(torch.tensor(x + np.eye(51)[i] * eps, dtype=DT)).detach().numpy()
                - f(torch.tensor(x - np.eye(51)[i] * eps, dtype=DT)).detach().numpy()
            )
            / (2 * eps)
            for i in range(51)
        ]
    )
    errors = {
        "forward_reverse_max": float(abs(jr - jf).max()),
        "central_difference_max": float(abs(jr - numeric).max()),
        "central_surface_max": float(abs(jr[-10:] - numeric[-10:]).max()),
    }
    assert errors["forward_reverse_max"] < 1e-7 and errors["central_difference_max"] < 1e-3
    dump(out / "checks.json", {"triangles": vals, "gradients": errors, "cfg": cfg})
    print([(r["case"], r["route"], r["crossing_pairs"], round(r["seconds"], 3)) for r in records])
    print(errors)
    dump(OUT / "candidate-protocol.json", cfg)


if __name__ == "__main__":
    main()
