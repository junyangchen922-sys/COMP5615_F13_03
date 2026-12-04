"""Native loader contract checks, save/restore and matrix-pose equivalence."""

import argparse
import json
import os
from pathlib import Path

import numpy as np
import smplx
import torch
from native import evaluate, model_for, sha, write_json
from smplx.lbs import batch_rodrigues


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--models", default=os.environ.get("MANO_MODEL_DIR"))
    p.add_argument("--poses", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    root = Path(a.models or "MISSING_MODEL_DIR")
    out = Path(a.output)
    if out.exists():
        raise FileExistsError(out)
    torch.set_num_threads(1)
    models = {s: model_for(root, s) for s in ("left", "right")}
    rows = []
    max_restore = 0
    max_layer = 0
    for path in sorted(Path(a.poses).glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("schema") != "mano-m01a-full-pose-v1":
            continue
        model = models[data["side"]]
        assert data["asset_sha256"] == sha(root / f"MANO_{data['side'].upper()}.pkl")
        assert data["betas"] == [0.0] * 10 and data["flat_hand_mean"] and not data["use_pca"]
        v, j, full = evaluate(
            model,
            data["hand_pose_axis_angle_rad"],
            data["global_orient_axis_angle_rad"],
            data["translation_native"],
        )
        saved = np.load(path.with_suffix(".npz"), allow_pickle=False)
        err = float(np.max(np.abs(v - saved["vertices"])))
        max_restore = max(max_restore, err)
        assert err < 1e-7
        layer = smplx.MANOLayer(
            str(root),
            is_rhand=data["side"] == "right",
            use_pca=False,
            flat_hand_mean=True,
            num_betas=10,
        )
        rot = batch_rodrigues(torch.tensor(full).reshape(-1, 3)).reshape(1, 16, 3, 3)
        with torch.no_grad():
            r = layer(
                betas=torch.zeros(1, 10),
                global_orient=rot[:, :1],
                hand_pose=rot[:, 1:],
                transl=torch.zeros(1, 3),
            )
        e = float(np.max(np.abs(v - r.vertices[0].numpy())))
        max_layer = max(max_layer, e)
        assert e < 1e-7
        rows.append({"pose": data["name"], "restore_max_native": err, "matrix_layer_max_native": e})
    contracts = {}
    for side, model in models.items():
        v, j, _ = evaluate(model)
        mean = model_for(root, side, True)
        mv, _, _ = evaluate(mean)
        flat_from_mean, _, _ = evaluate(model, mean.hand_mean.numpy())
        assert np.max(np.abs(mv - flat_from_mean)) < 1e-7
        axis = np.array([0.12, -0.23, 0.08])
        trans = np.array([0.01, -0.02, 0.03])
        rv, _, _ = evaluate(model, orient=axis, trans=trans)
        R = batch_rodrigues(torch.tensor(axis, dtype=torch.float32).reshape(1, 3))[0].numpy()
        expect = (v - j[0]) @ R.T + j[0] + trans
        rigid_err = float(np.max(np.abs(rv - expect)))
        assert rigid_err < 1e-7
        pca = smplx.MANO(
            str(root), is_rhand=side == "right", use_pca=True, num_pca_comps=6, flat_hand_mean=False
        )
        coeff = torch.tensor([[0.1, -0.05, 0.02, 0.0, 0.03, -0.01]])
        with torch.no_grad():
            pr = pca(
                betas=torch.zeros(1, 10),
                hand_pose=coeff,
                global_orient=torch.zeros(1, 3),
                transl=torch.zeros(1, 3),
            )
        expanded = (coeff @ pca.hand_components + pca.hand_mean).numpy()
        ev, _, _ = evaluate(model, expanded)
        pca_err = float(np.max(np.abs(ev - pr.vertices[0].numpy())))
        assert pca_err < 1e-7
        # Component participation probes; never used in action pictures.
        with torch.no_grad():
            shape = (
                model(betas=torch.tensor([[1.0] + [0.0] * 9]), hand_pose=torch.zeros(1, 45))
                .vertices[0]
                .numpy()
            )
        shape_delta = float(np.sqrt(np.mean(np.sum((shape - v) ** 2, axis=1))))
        assert shape_delta > 0
        probe = np.zeros(45)
        probe[3:6] = [0, 0, 0.4]
        pv, _, _ = evaluate(model, probe)
        saved_pd = model.posedirs.clone()
        try:
            model.posedirs.zero_()
            no_pd, _, _ = evaluate(model, probe)
        finally:
            model.posedirs.copy_(saved_pd)
        corrective_delta = float(np.sqrt(np.mean(np.sum((pv - no_pd) ** 2, axis=1))))
        assert corrective_delta > 0
        contracts[side] = {
            "global_rotation_about_regressed_wrist_max_error": rigid_err,
            "pca_vs_explicit_full_axis_angle_error": pca_err,
            "mean_addition_max_error": float(np.max(np.abs(mv - flat_from_mean))),
            "beta0_component_probe_surface_rms": shape_delta,
            "posedirs_participation_probe_surface_rms": corrective_delta,
        }
    left, right = models["left"], models["right"]
    mirror = np.array([-1, 1, 1], dtype=np.float32)
    shape_same = float(torch.max(torch.abs(left.shapedirs - right.shapedirs)))
    shape_mirror = float(
        np.max(np.abs(left.shapedirs.numpy() - right.shapedirs.numpy() * mirror[None, :, None]))
    )
    paired = []
    for path in Path(a.poses).glob("right_*.npz"):
        other = path.with_name(path.name.replace("right_", "left_", 1))
        if other.exists():
            paired.append(
                float(
                    np.max(np.abs(np.load(other)["vertices"] - np.load(path)["vertices"] * mirror))
                )
            )
    report = {
        "passed": True,
        "pose_count": len(rows),
        "max_restore_error_native": max_restore,
        "max_axis_angle_vs_full_matrix_error_native": max_layer,
        "paired_pose_mirror_max_error_native": max(paired),
        "loader_contracts": contracts,
        "shape_space_audit": {
            "left_right_shapedirs_direct_max_difference": shape_same,
            "left_vs_mirrored_right_shapedirs_max_difference": shape_mirror,
            "known_issue_reference": "https://github.com/vchoutas/smplx/issues/48",
            "fixed_beta_zero_is_unaffected": True,
            "no_asset_fix_applied": True,
        },
        "poses": rows,
        "notes": [
            (
                "Probe betas and posedirs ablation are numerical checks only; action "
                "outputs always retain fixed beta=0 and full original correctives."
            ),
            "Full native rotations restored directly; no 21-point compression.",
            "No unit scaling applied; translation contract tested in raw native units.",
        ],
    }
    write_json(out, report)
    print(json.dumps({k: v for k, v in report.items() if k != "poses"}, indent=2))


if __name__ == "__main__":
    main()
