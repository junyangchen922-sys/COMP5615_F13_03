"""Render exported geometry in Blender with the exact SVG camera, anchor and scale."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

base = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
out = base / "blender-fixed-camera-v2"
out.mkdir(exist_ok=False)
records = json.loads(
    (base / "frozen-baseline/output/e05-visual-sample/sample-report.json").read_text(
        encoding="utf8"
    )
)["cases"]
jobs = []
for r in records:
    name = r["sample"] + "-" + r["view"]
    for model in ("fps", "candidate"):
        jobs.append(
            (
                name + "-" + model,
                base / "deformation-checks/letters" / name / model / "meshes.npz",
                r["camera"]["direction"],
            )
        )
for preset in ("open", "fist"):
    for model in ("fps", "candidate"):
        jobs.append(
            (
                preset + "-" + model,
                base / "deformation-checks" / preset / model / "meshes.npz",
                (0, 0, 1),
            )
        )
    jobs.append(
        (
            preset + "-native",
            base / "deformation-checks" / preset / "candidate/native-meshes.npz",
            (0, 0, 1),
        )
    )
scene = bpy.context.scene
for o in list(scene.objects):
    bpy.data.objects.remove(o, do_unlink=True)
scene.render.engine = "CYCLES"
scene.cycles.samples = 16
scene.cycles.use_denoising = True
scene.render.resolution_x = 1536
scene.render.resolution_y = 1536
scene.render.resolution_percentage = 100
scene.render.film_transparent = True
scene.view_settings.view_transform = "Standard"
scene.world = bpy.data.worlds.new("neutral-world")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.12
mat = bpy.data.materials.new("comparison-clay")
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get("Principled BSDF")
bsdf.inputs["Base Color"].default_value = (0.32, 0.36, 0.42, 1)
bsdf.inputs["Roughness"].default_value = 0.8
cd = bpy.data.cameras.new("fixed-camera")
cam = bpy.data.objects.new("fixed-camera", cd)
scene.collection.objects.link(cam)
scene.camera = cam
cd.type = "ORTHO"
cd.ortho_scale = 512 / 737.5
lights = []
for power in (2, 0.5):
    d = bpy.data.lights.new("softbox", "AREA")
    d.energy = power
    d.shape = "DISK"
    d.size = 0.6
    o = bpy.data.objects.new(d.name, d)
    scene.collection.objects.link(o)
    lights.append(o)
for name, path, direction in jobs:
    dr = Vector(direction).normalized()
    right = dr.cross(Vector((0, 1, 0))).normalized()
    up = right.cross(dr)
    center = Vector((0, 0.55, 0)) - up * (96 / 737.5)
    cam.location = center - dr * 3
    cam.rotation_euler = Matrix((right, up, -dr)).transposed().to_euler()
    for o, x, y in zip(lights, (-0.3, 0.4), (0.45, 0.05), strict=True):
        o.location = center - dr * 0.5 + right * x + up * y
        o.rotation_euler = (center - o.location).to_track_quat("-Z", "Y").to_euler()
    arrays = np.load(path)
    objs = []
    for side in ("left", "right"):
        mesh = bpy.data.meshes.new(side)
        mesh.from_pydata(arrays[side + "_vertices"].tolist(), [], arrays[side + "_faces"].tolist())
        mesh.update()
        obj = bpy.data.objects.new(side, mesh)
        scene.collection.objects.link(obj)
        mesh.materials.append(mat)
        for poly in mesh.polygons:
            poly.use_smooth = True
        objs.append(obj)
    scene.render.filepath = str(out / (name + ".png"))
    bpy.ops.render.render(write_still=True)
    for obj in objs:
        mesh = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.meshes.remove(mesh)
print("FIXED_CAMERA_RENDER_COMPLETE", flush=True)
