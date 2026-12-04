"""Full-pose display/camera/thumb comparisons; no refitting, no image generation."""

import time
from dataclasses import replace

import numpy as np
import pyvista as pv
from common import OUT, ROOT, save, sha
from fingerspelling_asset_generator import line_art_renderer as lr
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from line_readability.freeze import raster_faces
from PIL import Image, ImageDraw
from pose_phase0.metrics import poly
from pose_phase0.run import endpoints
from pose_phase1b.evaluate import render_real
from pose_phase2a.inputs import load_case
from scipy.spatial.transform import Rotation
from vtkmodules.vtkCommonMath import vtkMatrix4x4
from vtkmodules.vtkFiltersModeling import vtkCollisionDetectionFilter


def norm(v):
    return v / np.linalg.norm(v)


def project(v, data, cam):
    d = norm(np.array(cam.direction))
    right = norm(np.cross(d, cam.view_up))
    up = np.cross(right, d)
    return lr._project_vertices(v, data["origin"], right, up, float(data["scale"]), (256, 160))


def thumb_change(t, a, angle, axis, pivot):
    rotation = Rotation.from_rotvec(axis * np.deg2rad(angle)).as_matrix()
    rigid = np.eye(4)
    rigid[:3, :3] = rotation
    rigid[:3, 3] = pivot - rotation @ pivot
    changed = t.copy()
    for i, b in enumerate(a.rig.bones):
        if b.name in ["thumb.01.L", "thumb.02.L", "thumb.03.L"]:
            changed[i] = rigid @ t[i]
    return changed


def collisions(meshes):
    result = {}
    left, right = meshes
    ids = np.flatnonzero(np.array(left.source_mesh.face_regions) == "thumb")
    for name, mesh, faces in [
        (
            "left-other-digits",
            left,
            left.faces[
                np.isin(left.source_mesh.face_regions, ["index", "middle", "ring", "pinky"])
            ],
        ),
        ("right-entire-hand", right, right.faces),
    ]:
        flt = vtkCollisionDetectionFilter()
        for i, (v, f) in enumerate([(left.vertices, left.faces[ids]), (mesh.vertices, faces)]):
            flt.SetInputData(i, poly(v, f))
            m = vtkMatrix4x4()
            m.Identity()
            flt.SetMatrix(i, m)
        flt.SetCollisionModeToAllContacts()
        flt.SetBoxTolerance(0)
        flt.SetCellTolerance(0)
        flt.Update()
        result[name] = int(flt.GetNumberOfContacts())
    return result


def parts(meshes, camera_record, data, cam, dest):
    scene = pv.Plotter(off_screen=True, window_size=(1024, 1024))
    scene.set_background("white")
    for s, m in zip(["left", "right"], meshes, strict=True):
        labels = np.array(m.source_mesh.face_regions)
        mesh = poly(m.vertices, m.faces)
        colors = np.tile(
            [175, 180, 185] if s == "left" else [210, 200, 185], (len(m.faces), 1)
        ).astype("uint8")
        if s == "left":
            colors[labels == "thumb"] = [200, 45, 35]
        mesh.cell_data["part"] = colors
        scene.add_mesh(mesh, scalars="part", rgb=True, lighting=False, reset_camera=False)
    focus = np.array(camera_record["focus"])
    d = norm(np.array(cam.direction))
    right = norm(np.cross(d, cam.view_up))
    up = np.cross(right, d)
    scene.camera_position = [focus - d * 3, focus, up]
    scene.enable_parallel_projection()
    scene.camera.parallel_scale = camera_record["parallel_scale"]
    scene.screenshot(str(dest))
    scene.close()


def measure(a, t, data, cam, meshes):
    p = endpoints(a, t, "left")
    q = project(p, data, cam) * 2
    d = norm(np.array(cam.direction))
    segments = []
    for i in [1, 2, 3]:
        v = p[i + 1] - p[i]
        length = np.linalg.norm(v)
        plength = np.linalg.norm(v - d * np.dot(v, d))
        segments.append(
            {
                "joint_pair": [i, i + 1],
                "length_mm": float(length * 1000),
                "projected_mm": float(plength * 1000),
                "projection_ratio": float(plength / length),
                "angle_to_view_degrees": float(
                    np.rad2deg(np.arccos(np.clip(abs(v @ d) / length, 0, 1)))
                ),
            }
        )
    return {
        "thumb_segments": segments,
        "sum_length_mm": sum(x["length_mm"] for x in segments),
        "sum_projected_mm": sum(x["projected_mm"] for x in segments),
        "palm_MCP_width_mm": float(np.linalg.norm(p[5] - p[17]) * 1000),
        "thumb_MCP_to_tip_chord_mm": float(np.linalg.norm(p[4] - p[2]) * 1000),
        "thumb_MCP_to_tip_projected_px": float(np.linalg.norm(q[4] - q[2])),
        "joints_1024": q[:5].tolist(),
        "index_tip_pair_distance_mm": float(
            np.linalg.norm(p[8] - endpoints(a, t, "right")[8]) * 1000
        ),
        "surface_intersections": collisions(meshes),
    }


def main():
    out = OUT / "controlled"
    out.mkdir(exist_ok=False)
    a = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
    data = dict(np.load(ROOT / "output/line-readability/input.npz"))
    t = data["matrices"]
    sk, cam, *_ = load_case(a, "E_05")
    p = endpoints(a, t, "left")
    axis = norm(np.cross(p[5] - p[0], p[17] - p[0]))
    pivot = p[1]
    variants = [("baseline", t, cam)]
    for angle in [-10, 10]:
        r = Rotation.from_euler("y", angle, degrees=True).as_matrix()
        variants.append(
            (
                f"camera{angle:+}",
                t,
                replace(
                    cam,
                    direction=tuple(r @ np.array(cam.direction)),
                    view_up=tuple(r @ np.array(cam.view_up)),
                ),
            )
        )
    for angle in [-8, 8]:
        variants.append((f"thumb{angle:+}", thumb_change(t, a, angle, axis, pivot), cam))
    summary = {}
    for name, trans, c in variants:
        start = time.perf_counter()
        folder = out / name
        folder.mkdir()
        meshes = [linear_blend_skin(getattr(a, s + "_mesh"), trans) for s in ["left", "right"]]
        camera_record = render_real(meshes, sk, c, folder / "shaded.png")
        parts(meshes, camera_record, data, c, folder / "parts.png")
        result = measure(a, trans, data, c, meshes)
        result["camera"] = camera_record
        result["thumb_axis_world"] = axis.tolist()
        result["thumb_pivot_world_m"] = pivot.tolist()
        np.savez_compressed(folder / "full-pose.npz", matrices=trans)
        result["full_pose_sha256"] = sha(folder / "full-pose.npz")
        result["publication_ready"] = False
        result["seconds"] = time.perf_counter() - start
        result["other_bone_matrices_equal"] = all(
            np.array_equal(x, y)
            for i, (x, y) in enumerate(zip(t, trans, strict=True))
            if a.rig.bones[i].name not in ["thumb.01.L", "thumb.02.L", "thumb.03.L"]
        )
        result["lengths_equal_to_baseline"] = name == "baseline" or bool(
            np.allclose(
                [z["length_mm"] for z in result["thumb_segments"]],
                [z["length_mm"] for z in summary["baseline"]["thumb_segments"]],
                atol=1e-8,
            )
        )
        assert result["other_bone_matrices_equal"] and result["lengths_equal_to_baseline"]
        im = Image.open(folder / "shaded.png").convert("RGB")
        draw = ImageDraw.Draw(im)
        q = np.array(result["joints_1024"])
        draw.line(list(map(tuple, q[1:])), fill="red", width=2)
        for j, point in enumerate(q[1:], 1):
            x, y = point
            draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill="red")
            draw.text((x + 4, y), str(j), fill="red")
        im.save(folder / "thumb-joints.png")
        save(folder / "metrics.json", result)
        summary[name] = result
        print(
            name,
            result["thumb_MCP_to_tip_projected_px"],
            result["surface_intersections"],
            round(result["seconds"], 2),
            flush=True,
        )
    save(out / "summary.json", summary)
    # Baseline visibility separates depth self-occlusion from other-hand occlusion.
    folder = out / "baseline"
    m = linear_blend_skin(a.left_mesh, t)
    labels = np.array(m.source_mesh.face_regions)
    thumbfaces = m.faces[labels == "thumb"]
    q = data["left_projected"]
    zd, oid = raster_faces(q, m.vertices, m.faces, data["direction"], size=1024)
    zt, it = raster_faces(q, m.vertices, thumbfaces, data["direction"], size=1024)
    mr = linear_blend_skin(a.right_mesh, t)
    zr, ir = raster_faces(
        data["right_projected"], mr.vertices, mr.faces, data["direction"], size=1024
    )
    area = np.isfinite(zt)
    tol = 1e-6
    selfvisible = area & (zt <= zd + tol)
    visible = selfvisible & (zt <= zr + tol)
    color = np.full((1024, 1024, 3), 255, np.uint8)
    color[area] = [200, 55, 160]
    color[selfvisible] = [255, 170, 30]
    color[visible] = [40, 155, 75]
    Image.fromarray(color).save(folder / "thumb-visibility.png")
    save(
        folder / "visibility.json",
        {
            "thumb_projected_pixels": int(area.sum()),
            "self_occluded_pixels": int((area & ~selfvisible).sum()),
            "other_hand_occluded_pixels": int((selfvisible & ~visible).sum()),
            "visible_pixels": int(visible.sum()),
            "depth_tolerance_m": tol,
            "raster": 1024,
            "limitation": "Projected footprint samples, not physical surface area; region labels and raster may miss subpixel cover. Green visible, magenta self-hidden, orange hidden by other hand.",
        },
    )
    print("visibility saved", flush=True)


if __name__ == "__main__":
    main()
