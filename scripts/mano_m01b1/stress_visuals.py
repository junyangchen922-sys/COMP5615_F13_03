# ruff: noqa: E402
"""Render selected original targets and supplemental cases at fixed base display frame."""

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from mano_m01a.diagnostics import proper_crossings, self_hits
from mano_m01a.render import render
from mano_m01b.evidence import board

OUT = Path(os.environ.get("MANO_B1_OUTPUT", ROOT / "output/mano-m01b1"))
OLD = ROOT / "output/mano-m01b/real-v01"


def read(p):
    return json.loads(Path(p).read_text())


def dump(p, v):
    p.write_text(json.dumps(v, indent=2))


def normalize(source, dest, case):
    # Keep geometry unchanged; all perturbations displayed in the UNPERTURBED frame.
    d = dict(np.load(source))
    c = read(OLD / case / "common.json")
    side = read(OLD / case / "observation.json")["side"]
    base = np.load(OLD / case / "B-P/initial.npz")
    mirror = np.array([-1, 1, 1]) if side == "left" else np.ones(3)
    origin = base["origin"] * mirror
    d["vertices"] = ((d["raw_vertices"] - origin) @ np.array(c["root_matrix"]) + origin) * mirror
    d["joints"] = ((d["raw_joints"] - origin) @ np.array(c["root_matrix"]) + origin) * mirror
    d["basis"] = base["basis"]
    d["origin"] = base["origin"]
    np.savez_compressed(dest, **d)
    return side


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--arm", required=True)
    a = p.parse_args()
    arm = a.arm
    source = OUT / f"stability-{arm}-v01"
    out = OUT / f"stress-visuals-{arm}-v01"
    out.mkdir(exist_ok=False)
    rows = read(source / "results.json")
    records = []
    weights = np.load(ROOT / "output/mano-m01a/audit-v01/right_neutral.npz")["weights"]
    regions = np.array([0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5])[weights.argmax(1)]
    # Independently check every saved result; no rendering-based success assumption.
    for r in rows:
        folder = OUT / r["folder"] / r["route"]
        d = np.load(folder / "solved.npz")
        hits = self_hits(d["vertices"], d["faces"])
        fr = np.array([np.bincount(regions[t], minlength=6).argmax() for t in d["faces"]])
        cross = [(i, j) for i, j in hits if fr[i] != fr[j] and fr[i] > 0 and fr[j] > 0]
        records.append(
            {
                "folder": r["folder"],
                "route": r["route"],
                "cross": len(cross),
                "all_pairs": len(hits),
                "face_pairs": hits,
                "strict_cross": sum(
                    bool(
                        proper_crossings(d["vertices"][d["faces"][i]], d["vertices"][d["faces"][j]])
                    )
                    for i, j in cross
                ),
            }
        )
    dump(out / "actual_mesh.json", records)
    for case in ["E_05/01_left", "E_05/00_right"]:
        dest = out / case
        dest.mkdir(parents=True)
        primary = (
            OUT / ("target-v01" if case.endswith("01_left") else "sidechecks-v01") / arm / case
        )
        for variant in ["noise_9110", "noise_9109", "drag_2", "noise_9212"]:
            paths = []
            labels = []
            for route in ["B-P", "B-H"]:
                for label, path in [
                    ("old_unperturbed", OLD / case / route / "solved.npz"),
                    (
                        "old_target",
                        ROOT
                        / "output/mano-m01b/stability-v01"
                        / case
                        / variant
                        / route
                        / "solved.npz",
                    ),
                    ("new_unperturbed", primary / route / "solved.npz"),
                    ("new_target", source / case / variant / route / "solved.npz"),
                ]:
                    if not path.exists() and label == "old_target":
                        path = OUT / "stability-frozen-v01" / case / variant / route / "solved.npz"
                    for view in ["palm", "side"]:
                        temp = dest / f"{variant}_{route}_{label}.npz"
                        side = normalize(path, temp, case)
                        png = dest / f"{variant}_{route}_{label}_{view}.png"
                        render(temp, png, side, view)
                    paths.append(dest / f"{variant}_{route}_{label}_palm.png")
                    labels.append(f"{route} {label} {variant}")
            board(paths, labels, dest / f"{variant}_palm.png")
            board(
                [p.with_name(p.name.replace("_palm.png", "_side.png")) for p in paths],
                labels,
                dest / f"{variant}_side.png",
            )
            board(paths, labels, dest / f"{variant}_fingers_2x.png", crop=(200, 170, 700, 570))
        print(arm, case, flush=True)
    # Held-out synthetic, initial, old solved, candidate solved, same native camera.
    dest = out / "synthetic"
    dest.mkdir()
    syn = ROOT / "output/mano-m01b/synthetic-v01/right_asymmetric"
    for route in ["P", "FullPosePerturbed"]:
        for label, path in [
            ("initial", syn / f"{route}_initial.npz"),
            ("old", syn / f"{route}_solved.npz"),
            ("new", source / "synthetic/right_asymmetric" / route / "solved.npz"),
        ]:
            for view in ["palm", "side", "oblique"]:
                render(path, dest / f"{route}_{label}_{view}.png", "right", view)
        board(
            [
                dest / f"{route}_{label}_{v}.png"
                for v in ["palm", "side", "oblique"]
                for label in ["initial", "old", "new"]
            ],
            [
                f"{route} {label} {v}"
                for v in ["palm", "side", "oblique"]
                for label in ["initial", "old", "new"]
            ],
            dest / f"{route}.png",
            columns=3,
        )


if __name__ == "__main__":
    main()
