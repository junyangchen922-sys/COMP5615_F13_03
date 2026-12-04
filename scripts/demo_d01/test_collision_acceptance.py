from copy import deepcopy
from types import SimpleNamespace

from scripts.demo_d01.common import setup_imports
setup_imports()
from scripts.demo_d01.collision_acceptance import repair_is_better
from scripts.demo_d01.studio import Studio


def fixture():
    hand = {"metrics": {"rom_max_violation_degrees": .1},
            "collision_refinement": {"xy_drift_rms_m": .002, "xy_drift_max_m": .005}}
    return hand, deepcopy(hand), {"cross_region_count": 100, "strict_count": 110}, {"cross_region_count": 10, "strict_count": 20}


def test_repair_must_reduce_real_intersections_without_large_motion():
    old, new, a, b = fixture()
    assert repair_is_better(old, new, a, b)
    assert not repair_is_better(old, new, a, a)
    new["collision_refinement"]["xy_drift_rms_m"] = .02
    assert not repair_is_better(old, new, a, b)


def test_joint_range_regression_rejects_candidate():
    old, new, a, b = fixture()
    new["metrics"]["rom_max_violation_degrees"] = 25
    assert not repair_is_better(old, new, a, b)


def test_unresolved_preview_can_produce_current_output_identity(tmp_path):
    (tmp_path / "meshes.npz").write_bytes(b"frozen mesh")
    s = SimpleNamespace(preview_geometry_accepted=False, preview_directory=tmp_path,
                        preview_target="current", target=lambda: "current", output_camera={"view": 1},
                        camera=lambda: {"view": 1}, size=SimpleNamespace(currentData=lambda: "2048*2048"))
    assert Studio.current_id(s) is not None
    s.preview_target = "old"
    assert Studio.current_id(s) is None


def test_real_mesh_check_distinguishes_crossing_from_separated_hands():
    import numpy as np
    from scripts.demo_d01.mano_bridge import collision_report

    data = {}
    triangles = [np.array([[0,0,0],[1,0,0],[0,1,0.]], float),
                 np.array([[.2,.2,-1],[.2,.2,1],[.2,.5,.5]], float)]
    for i, v in enumerate(triangles):
        data[f"vertices_{i}"] = v
        data[f"raw_vertices_{i}"] = v
        data[f"faces_{i}"] = np.array([[0, 1, 2]])
        data[f"weights_{i}"] = np.ones((3, 1))
    assert collision_report(data)["interhand"]["strict_count"] == 1
    data["vertices_1"] = data["vertices_1"] + [0,0,3]
    assert collision_report(data)["interhand"]["strict_count"] == 0


def test_worker_allows_references_with_collision_review_metadata(tmp_path, monkeypatch):
    import numpy as np
    from scripts.demo_d01.common import write, read, sha
    from scripts.demo_d01.worker import run

    preview = tmp_path / "preview"
    write(preview / "status.json", {"geometry_accepted": False})
    write(preview / "pose.json", {})
    np.savez(preview / "meshes.npz", vertices_0=np.zeros((3, 3)), faces_0=np.array([[0, 1, 2]]))
    write(tmp_path / "job.json", {"kind": "references", "preview_directory": str(preview),
          "mesh_sha256": sha(preview / "meshes.npz"), "pose_sha256": sha(preview / "pose.json"), "camera": {}})
    def render(meshes, camera, dest, metadata):
        assert metadata["geometry_review_required"] is True
        return dest / "structure.svg"
    monkeypatch.setattr("scripts.demo_d01.rendering.render", render)
    run(tmp_path)
    assert read(tmp_path / "status.json")["status"] == "complete"
    assert read(tmp_path / "status.json")["geometry_review_required"] is True


def test_repair_cannot_break_close_editor_fingertip_layout():
    import numpy as np
    from scripts.demo_d01.collision_acceptance import contact_layout_preserved

    left = np.zeros((21, 3))
    right = left + [.002, 0, 0]
    before = {"editor_targets": {"left": left.tolist(), "right": right.tolist()},
              "hands": [{"side": "left", "scene_points": left.tolist()},
                        {"side": "right", "scene_points": right.tolist()}]}
    after = deepcopy(before)
    assert contact_layout_preserved(before, after)
    after["hands"][1]["scene_points"] = (right + [.01, 0, 0]).tolist()
    assert not contact_layout_preserved(before, after)


def test_depth_only_collision_motion_cannot_bypass_placement_guard():
    import numpy as np
    old, new, a, b = fixture()
    old["scene_points"] = np.zeros((21, 3)).tolist()
    new["scene_points"] = (np.zeros((21, 3)) + [0, 0, .02]).tolist()
    assert not repair_is_better(old, new, a, b)
