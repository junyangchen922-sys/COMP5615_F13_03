# ruff: noqa: E402
"""Check complete-matrix restoration and equivalence to actual pre-format code."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
from audit import MODELS, OUT, dump, read, sha
from candidate import DT, Candidate


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    out = OUT / "final-native-v01"
    out.mkdir(exist_ok=False)
    cfg = read(OUT / "candidate-protocol.json")
    s = Candidate(MODELS, cfg, True, True)
    old = load("actual_running_candidate", OUT / "preformat-code/candidate.py").Candidate(
        MODELS, cfg, True, True
    )
    previous_surface = load(
        "actual_running_surface", OUT / "preformat-code/surface.py"
    ).SurfaceCrossings(s.layer.faces, s.layer.lbs_weights.numpy())
    errs = []
    residual_errors = []
    surface_errors = []
    weights = []
    for path in sorted(OUT.glob("**/solved.json")):
        st = read(path)
        if "hand_pose" not in st:
            continue
        d = np.load(path.with_suffix(".npz"))
        with torch.no_grad():
            o = s.layer(
                betas=torch.tensor(st["betas"], dtype=DT)[None],
                global_orient=torch.tensor(st["global_orient"], dtype=DT)[None],
                hand_pose=torch.tensor(st["hand_pose"], dtype=DT)[None],
            )
        err = float(abs(o.vertices[0].numpy() - d["raw_vertices"]).max())
        errs.append(err)
        assert err < 1e-12 and np.isfinite(d["raw_vertices"]).all()
        assert np.array_equal(d["betas"], np.zeros(10))
        lengths = [
            np.linalg.norm(o.joints[0, i].numpy() - o.joints[0, int(p)].numpy())
            for i, p in enumerate(s.layer.parents)
            if p >= 0
        ]
        base = [
            np.linalg.norm(s.j0[i] - s.j0[int(p)]) for i, p in enumerate(s.layer.parents) if p >= 0
        ]
        weights.append(float(abs(np.array(lengths) - base).max()))
        if "target-v01" not in str(path):
            continue
        obs = read(path.parent.parent / "observation.json")
        c = read(path.parent.parent / "common.json")
        x = torch.tensor(st["x"], dtype=DT)
        x0 = torch.tensor(np.load(path.parent / "initial.npz")["x"], dtype=DT)
        for obj in [s, old]:
            obj.reference = obj.rotations(x0[:45].reshape(15, 3))
            obj.active = obj.surface.select(d["raw_vertices"])
        residual_errors.append(float(abs(s.residual(x, obs, c) - old.residual(x, obs, c)).max()))
        v = torch.tensor(d["raw_vertices"], dtype=DT)
        pairs, groups = s.surface.select(d["raw_vertices"])
        surface_errors.append(
            float(
                abs(
                    s.surface.residual(v, pairs, groups)
                    - previous_surface.residual(v, pairs, groups)
                ).max()
            )
        )
    assert max(residual_errors) == 0 and max(surface_errors) == 0 and max(weights) < 1e-10
    differences = []
    checked = 0
    for arm in ["stability", "collision", "combined"]:
        for r in read(OUT / f"stress-visuals-{arm}-v01/actual_mesh.json"):
            state = read(OUT / r["folder"] / r["route"] / "run.json")
            sat = state["surface_solved"]["crossing_pairs"]
            checked += 1
            if sat != r["cross"]:
                differences.append(
                    {
                        "folder": r["folder"],
                        "route": r["route"],
                        "sat": sat,
                        "vtk": r["cross"],
                        "vtk_strict": r["strict_cross"],
                    }
                )
    dump(
        out / "verification.json",
        {
            "full_matrix_states_restored": len(errs),
            "max_vertex_error": max(errs),
            "max_bone_change": max(weights),
            "current_vs_actual_running_residual_max": max(residual_errors),
            "surface_before_after_format_max": max(surface_errors),
            "stress_mesh_comparisons": checked,
            "surface_method_differences": differences,
            "publication_ready": False,
            "preformat_candidate_sha": sha(OUT / "preformat-code/candidate.py"),
            "current_candidate_sha": sha(Path(__file__).with_name("candidate.py")),
        },
    )
    print(
        {
            "states": len(errs),
            "matrix_error": max(errs),
            "bone_error": max(weights),
            "method_differences": differences,
        }
    )


if __name__ == "__main__":
    main()
