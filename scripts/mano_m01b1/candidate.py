# ruff: noqa: E402
"""B1 extensions of frozen B. Default solver and old protocol remain untouched."""

import sys
import time
from pathlib import Path

import numpy as np
import torch
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(1, str(ROOT / "scripts/mano_m01b"))
from core import DT, Solver
from surface import SurfaceCrossings


class Candidate(Solver):
    def __init__(self, models, protocol, stability=False, collision=False):
        super().__init__(models, protocol)
        self.stability = stability
        self.collision = collision
        self.surface = SurfaceCrossings(self.layer.faces, self.layer.lbs_weights.numpy())
        self.reference = None
        self.active = (np.empty((0, 2), int), np.empty(0, int))

    def residual(self, x, obs, common):
        base = super().residual(x, obs, common)
        # Same reference-relative formula for both initializations; references differ.
        terms = [base]
        if self.stability:
            local = self.rotations(x[:45].reshape(15, 3))
            terms.append(
                (
                    (local - self.reference)
                    / np.sqrt(2)
                    * self.cfg["b1"]["reference_weight"]
                    / np.deg2rad(30)
                ).ravel()
            )
        if self.collision:
            out, _, _, _ = self.geometry(x)
            terms.append(
                self.surface.residual(out.vertices[0], *self.active)
                * self.cfg["b1"]["surface_weight"]
                / self.cfg["b1"]["surface_sigma_native"]
            )
        return torch.cat(terms)

    def solve(self, x0, obs, common):
        if common["degenerate_palm"]:
            return super().solve(x0, obs, common)
        with torch.no_grad():
            self.reference = self.rotations(torch.tensor(x0[:45].reshape(15, 3), dtype=DT))
        start = time.perf_counter()
        cache = {}
        broadphase_seconds = 0.0
        calls = 0

        def compute(x):
            nonlocal calls, broadphase_seconds
            if "x" not in cache or not np.array_equal(cache["x"], x):
                if self.collision:
                    t = time.perf_counter()
                    with torch.no_grad():
                        v = self.geometry(torch.tensor(x, dtype=DT))[0].vertices[0].numpy()
                    self.active = self.surface.select(v)
                    broadphase_seconds += time.perf_counter() - t
                xt = torch.tensor(x, dtype=DT, requires_grad=True)
                value = self.residual(xt, obs, common)
                # 51 columns; forward AD avoids one mesh batch for every residual row.
                jac = torch.autograd.functional.jacobian(
                    lambda z: self.residual(z, obs, common),
                    xt,
                    vectorize=True,
                    strategy="forward-mode",
                )
                cache.update(x=x.copy(), value=value.detach().numpy(), jac=jac.detach().numpy())
                calls += 1
            return cache

        lower = np.r_[np.full(48, -2 * np.pi), -np.log(2), -3, -3]
        res = least_squares(
            lambda x: compute(x)["value"],
            x0,
            jac=lambda x: compute(x)["jac"],
            bounds=(lower, -lower),
            max_nfev=self.cfg["max_nfev"],
            ftol=self.cfg["ftol"],
            xtol=self.cfg["xtol"],
            gtol=self.cfg["gtol"],
            x_scale="jac",
        )
        return res.x, {
            "numerical_converged": bool(res.success),
            "status": int(res.status),
            "message": res.message,
            "nfev": res.nfev,
            "njev": res.njev,
            "seconds": time.perf_counter() - start,
            "broadphase_seconds_in_solver": broadphase_seconds,
            "jacobian_evaluations": calls,
            "cost": float(res.cost),
            "optimality": float(res.optimality),
            "reference": "same local initial matrices for this solve; different BP/BH references",
            "active_surface_pairs_last": len(self.active[0]),
        }
