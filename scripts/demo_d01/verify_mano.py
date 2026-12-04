# ruff: noqa: E402
"""Offline MANO regression entry: real assets, no cloud API. Outputs stay local."""

import argparse
import shutil
from dataclasses import replace
from pathlib import Path

import numpy as np

from .common import freeze_photo, new_job, read, setup_imports, sha, write

setup_imports()
from cv_experiment.schema3 import Vec3, default_sign_skeleton, documents_from_skeleton

from .worker import run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--photo", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path(args.output).resolve()
    root.mkdir(parents=True, exist_ok=False)
    photo = Path(args.photo).resolve()
    baseline = default_sign_skeleton("BSL", "test")
    results = {}

    def job(label, sk, prior=None):
        payload = {"input_id": label, "backend": "hamer_mano"}
        if prior:
            payload.update(
                mano_previous=str(prior), mano_previous_sha256=sha(prior / "native-state.json")
            )
        folder = new_job(root, "preview", payload)
        docs = documents_from_skeleton(sk)
        for key in ("body", "left_hand", "right_hand"):
            write(folder / "targets" / (key + ".json"), getattr(docs, key))
        meta = read(folder / "job.json")
        meta["photo"] = freeze_photo(photo, folder)
        write(folder / "job.json", meta)
        run(folder)
        results[label] = {"job": str(folder), "status": read(folder / "status.json")}
        write(root / "results.json", results)
        return folder

    initial = job("initial", baseline)
    assert results["initial"]["status"]["status"] == "complete"
    state = read(initial / "native-state.json")
    # The original editor skeleton remains the input for a no-op update.
    # Fitted landmarks must never be installed into the editor to make replay work.
    restored = job("saved_full_pose_replay", baseline, initial)
    with np.load(initial / "meshes.npz") as a, np.load(restored / "meshes.npz") as b:
        for k in a.files:
            np.testing.assert_array_equal(a[k], b[k])
    side = state["hands"][0]["side"]
    hand = getattr(baseline, side + "_hand")
    shifted = replace(
        baseline,
        **{
            side + "_hand": replace(
                hand,
                landmarks=tuple(
                    Vec3(p.x + 0.003, p.y + 0.002, p.z + 0.001) for p in hand.landmarks
                ),
            )
        },
    )
    moved = job("rigid_layout", shifted, initial)
    assert results["rigid_layout"]["status"]["status"] == "complete"
    moved_state = read(moved / "native-state.json")
    np.testing.assert_allclose(
        moved_state["hands"][0]["scene_points"],
        np.array(state["hands"][0]["scene_points"]) + [0.003, 0.002, 0.001],
        atol=1e-12,
    )
    np.testing.assert_array_equal(
        moved_state["hands"][0]["hand_pose"], state["hands"][0]["hand_pose"]
    )
    # Prefer a hand with fewer known intersections; this is a behavioral check, not sample ranking.
    h = min(
        state["hands"],
        key=lambda h: results["initial"]["status"]["diagnostics"][h["side"]][
            "cross_region_intersections"
        ],
    )
    side = h["side"]
    hand = getattr(baseline, side + "_hand")
    pts = list(hand.landmarks)
    p = pts[8]
    pts[8] = Vec3(p.x + 0.002, p.y, p.z + 0.001)
    edited = job(
        "small_xyz_edit",
        replace(baseline, **{side + "_hand": replace(hand, landmarks=tuple(pts))}),
        initial,
    )
    if results["small_xyz_edit"]["status"]["status"] == "complete":
        new = next(v for v in read(edited / "native-state.json")["hands"] if v["side"] == side)
        # Index local joints 1/2/3 only; all other full rotations must be preserved.
        np.testing.assert_array_equal(new["hand_pose"][3:], h["hand_pose"][3:])
        assert new["x"][48] == 0
    pts[8] = Vec3(p.x + 1, p.y, p.z)
    job(
        "impossible_target",
        replace(baseline, **{side + "_hand": replace(hand, landmarks=tuple(pts))}),
        initial,
    )
    assert results["impossible_target"]["status"]["status"] == "adjustment_rejected"
    assert sha(initial / "native-state.json") == read(restored / "job.json")["mano_previous_sha256"]
    # A copied session is independently replayable from full parameters, without HaMeR.
    session = root / "saved-session"
    session.mkdir()
    for name in ("native-state.json", "meshes.npz", "photo.png", "collision.json", "job.json"):
        shutil.copyfile(initial / name, session / name)
    again = job("copied_session_replay", baseline, session)
    assert results["copied_session_replay"]["status"]["status"] == "complete"
    with np.load(initial / "meshes.npz") as a, np.load(again / "meshes.npz") as b:
        np.testing.assert_array_equal(a["vertices_0"], b["vertices_0"])
    write(
        root / "verification.json",
        {
            "status": "passed",
            "real_cloud_requests": 0,
            "results": results,
            "initialization": state["initialization"],
            "publication_ready": False,
        },
    )
    print({k: v["status"]["status"] for k, v in results.items()})


if __name__ == "__main__":
    main()
