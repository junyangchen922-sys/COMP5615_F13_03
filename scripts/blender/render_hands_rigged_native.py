"""Render exact evaluated native meshes with neutral, nonsaturating Blender lighting."""

import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

root = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
scene = bpy.context.scene
for obj in list(scene.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
scene.render.engine = "CYCLES"
scene.cycles.samples = 16
scene.cycles.use_denoising = True
scene.render.resolution_x = 1200
scene.render.resolution_y = 900
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = "Standard"
scene.world = bpy.data.worlds.new("neutral-world")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.7, 0.7, 0.7, 1)
scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.3
mat = bpy.data.materials.new("neutral-clay")
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get("Principled BSDF")
bsdf.inputs["Base Color"].default_value = (0.3, 0.34, 0.4, 1)
bsdf.inputs["Roughness"].default_value = 0.75
camdata = bpy.data.cameras.new("camera")
cam = bpy.data.objects.new("camera", camdata)
scene.collection.objects.link(cam)
scene.camera = cam
camdata.type = "ORTHO"
camdata.ortho_scale = 0.46
for xyz, power, size in [((-0.2, 0.32, 0.45), 8, 0.3), ((0.3, 0.1, 0.5), 2, 0.4)]:
    d = bpy.data.lights.new("softbox", "AREA")
    d.energy = power
    d.shape = "DISK"
    d.size = size
    o = bpy.data.objects.new(d.name, d)
    scene.collection.objects.link(o)
    o.location = xyz
    o.rotation_euler = (Vector((0, 0.035, 0)) - o.location).to_track_quat("-Z", "Y").to_euler()
for pose in ("original", "open", "fist"):
    objs = []
    for side in ("left", "right"):
        a = np.load(root / f"{side}-{pose}.npz")
        v = a["vertices"].copy()
        if side == "right":
            v[:, [0, 2]] *= -1
        v[:, 0] += -0.11 if side == "left" else 0.11
        m = bpy.data.meshes.new(side)
        m.from_pydata(v.tolist(), [], a["faces"].tolist())
        m.update()
        o = bpy.data.objects.new(side, m)
        scene.collection.objects.link(o)
        o.data.materials.append(mat)
        for p in m.polygons:
            p.use_smooth = True
        objs.append(o)
    for view, xyz in [("front", (0, 0.035, 0.8)), ("oblique", (0.28, 0.18, 0.8))]:
        cam.location = xyz
        direction = (Vector((0, 0.035, 0)) - cam.location).normalized()
        right = direction.cross(Vector((0, 1, 0))).normalized()
        up = right.cross(direction)
        cam.rotation_euler = Matrix((right, up, -direction)).transposed().to_euler()
        scene.render.filepath = str(root / f"clay-{pose}-{view}.png")
        bpy.ops.render.render(write_still=True)
    for o in objs:
        o.hide_render = True
