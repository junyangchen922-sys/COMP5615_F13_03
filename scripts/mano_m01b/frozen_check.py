"""Compare the current valid-input objective with the exact preregistered source."""

import argparse
import importlib.util
import json
from pathlib import Path

import numpy as np
import torch
from core import DT, Solver, dump, sha


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True)
    p.add_argument("--models", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    run = Path(a.run)
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    cfg = json.loads((run / "protocol.json").read_text())
    current = Solver(a.models, cfg)
    source = run / "code_snapshot/core.py"
    expected = json.loads((run / "preregister.json").read_text())["core_sha256"]
    assert sha(source) == expected
    spec = importlib.util.spec_from_file_location("frozen_m01b", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    frozen = module.Solver(a.models, cfg)
    maxima = []
    count = 0
    for row in json.loads((run / "results.json").read_text()):
        obs = json.loads((run / row["folder"] / "observation.json").read_text())
        common = json.loads((run / row["folder"] / "common.json").read_text())
        for stage in ["initial", "solved"]:
            state = json.loads((run / row["folder"] / row["route"] / f"{stage}.json").read_text())
            x = torch.tensor(state["x"], dtype=DT)
            aa = current.residual(x, obs, common).detach().numpy()
            bb = frozen.residual(x, obs, common).detach().numpy()
            np.testing.assert_array_equal(aa, bb)
            maxima.append(float(abs(aa - bb).max()))
            count += 1
    dump(
        out / "frozen-equivalence.json",
        {
            "states": count,
            "max_residual_difference": max(maxima),
            "exact_primary_source_sha256": sha(source),
            "current_core_sha256": sha(Path(__file__).with_name("core.py")),
            "valid_input_objective_unchanged": True,
            "new_edge_guard": "degenerate palm rejected before optimization",
        },
    )
    print("Frozen objective identical on", count, "saved states")


if __name__ == "__main__":
    main()
