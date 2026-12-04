"""Verify saved Blender review actions reproduce the full native evaluation."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

folder = Path(sys.argv[sys.argv.index("--") + 1])
spec = json.loads(Path("output/pose-phase0/native/extraction.json").read_text(encoding="utf8"))
manifest = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
result = {}
for frame, rec in enumerate(manifest["recipes"], 1):
    bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    row = {}
    for side, mn in [("left", "Hand.L"), ("right", "Hand.R")]:
        obj = bpy.data.objects[mn]
        ev = obj.evaluated_get(dg)
        m = ev.to_mesh()
        c = Matrix(spec[side]["canonical_from_world"])
        v = np.array([list(c @ obj.matrix_world @ x.co) for x in m.vertices])
        ev.to_mesh_clear()
        expected = np.load(folder / rec["id"] / (side + ".npz"))["vertices"]
        delta = np.linalg.norm(v - expected, axis=1) * 1000
        row[side] = {"rms_mm": float(np.sqrt(np.mean(delta**2))), "max_mm": float(delta.max())}
    result[rec["id"]] = row
(folder / "blender-replay-verification.json").write_text(
    json.dumps(result, indent=2), encoding="utf8"
)
maximum = max(r["max_mm"] for c in result.values() for r in c.values())
print("MAX_REPLAY_ERROR_MM", maximum)
if maximum > 0.01:
    raise RuntimeError("Saved Blender review poses differ from native extracted data")
