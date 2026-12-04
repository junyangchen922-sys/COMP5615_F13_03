"""Independent boundary tests: full-pose replay, mirrors, conflicting targets and proxy limits."""

import argparse
import copy
import json
from pathlib import Path

import numpy as np
import torch
from core import DT, Solver, dump
from run import save_state
from stability import with_targets


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True)
    p.add_argument("--synthetic", required=True)
    p.add_argument("--models", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    run = Path(a.run)
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    cfg = json.loads((run / "protocol.json").read_text())
    solver = Solver(a.models, cfg)
    checks = {}
    maximum = 0
    maxbone = 0
    for row in json.loads((run / "results.json").read_text()):
        obs = json.loads((run / row["folder"] / "observation.json").read_text())
        for stage in ["initial", "solved"]:
            file = run / row["folder"] / row["route"] / stage
            state = json.loads(file.with_suffix(".json").read_text())
            saved = np.load(file.with_suffix(".npz"))
            with torch.no_grad():
                restored = solver.layer(
                    betas=torch.tensor([state["betas"]], dtype=DT),
                    global_orient=torch.tensor([state["global_orient"]], dtype=DT),
                    hand_pose=torch.tensor([state["hand_pose"]], dtype=DT),
                )
            err = float(abs(restored.vertices[0].numpy() - saved["raw_vertices"]).max())
            assert err < 1e-10
            maximum = max(maximum, err)
            arrays, metrics = solver.snapshot(np.array(state["x"]), obs, state["common"])
            np.testing.assert_allclose(
                arrays["projected_vertices"], saved["projected_vertices"], atol=1e-10
            )
            assert np.array_equal(saved["betas"], np.zeros(10))
            maxbone = max(maxbone, metrics["bone_length_max_change_native"])
    checks["full_matrix_replay_max_native"] = maximum
    checks["max_bone_length_change_native"] = maxbone
    assert maxbone < 1e-10
    sample = Path(a.synthetic) / "right_open"
    base = json.loads((sample / "observation.json").read_text())
    common = solver.common(base)
    P, _ = solver.seed_p(base, common)
    x0 = solver.pack(P, common)
    left = copy.deepcopy(base)
    left["side"] = "left"
    left["xy_original_pixels"] = (
        np.array(base["xy_original_pixels"]) * [-1, 1] + [base["width"] - 1, 0]
    ).tolist()
    # A handedness reflection changes presentation only after canonicalization.
    ar, mr = solver.snapshot(x0, base, common)
    al, ml = solver.snapshot(x0, left, common)
    np.testing.assert_allclose(al["raw_vertices"], ar["raw_vertices"], atol=1e-12)
    np.testing.assert_allclose(
        al["projected_vertices"][:, 0] + ar["projected_vertices"][:, 0],
        base["width"] - 1,
        atol=1e-10,
    )
    np.testing.assert_array_equal(al["faces"], ar["faces"][:, [0, 2, 1]])
    checks["left_single_reflection_and_winding"] = True
    xt = torch.tensor(x0, dtype=DT)
    r = solver.residual(xt, base, common).numpy()
    other = copy.deepcopy(base)
    other["initialization_source"] = "HaMeR unused metadata"
    np.testing.assert_array_equal(r, solver.residual(xt, other, common).numpy())
    checks["residual_independent_of_initialization_source"] = True
    seed = copy.deepcopy(base)
    seed["seed_xyz_width_units"] = np.tile([0.5, 0.5, 0.0], (21, 1)).tolist()
    seed["xy_canonical_pixels"] = np.full((21, 2), 256.0).tolist()
    seed["xy_original_pixels"] = seed["xy_canonical_pixels"]
    collapsed = solver.common(seed)
    bad, info = solver.solve(solver.pack(P, collapsed), seed, collapsed)
    assert info["status"] == -20
    checks["degenerate_palm_rejected"] = info
    xy = np.array(base["xy_original_pixels"])
    xy[8] += [250, 0]
    obs = with_targets(
        base, xy, {"kind": "contradictory far fingertip drag", "landmark": 8, "delta_px": [250, 0]}
    )
    x, info = solver.solve(x0, obs, common)
    folder = out / "unreachable_tip"
    folder.mkdir()
    save_state(solver, folder, "initial", x0, obs, common)
    after = save_state(solver, folder, "solved", x, obs, common)
    dump(folder / "observation.json", obs)
    dump(folder / "run.json", info)
    assert not after["fit_gate"]
    assert after["bone_length_max_change_native"] < 1e-10
    checks["unreachable_target"] = {
        "solve": info,
        "fit_gate": after["fit_gate"],
        "max_residual_pixels": after["max_pixels"],
        "no_stretch": True,
    }
    pts = torch.tensor(solver.rest21, dtype=DT)
    normal = solver.proxy(pts, torch.eye(3, dtype=DT))
    crossed = pts.clone()
    crossed[9:13] = crossed[5:9]
    overlap = solver.proxy(crossed, torch.eye(3, dtype=DT))
    assert overlap.max() > normal.max() + 0.002
    checks["proxy_negative_positive_control"] = {
        "neutral_max": float(normal.max()),
        "coincident_finger_centers_max": float(overlap.max()),
        "not_skin_collision_accuracy": True,
    }
    dump(out / "verification.json", checks)
    print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
