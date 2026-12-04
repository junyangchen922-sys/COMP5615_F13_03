import bpy,hashlib,json,sys
from pathlib import Path
p=Path(sys.argv[sys.argv.index('--')+1]) if '--' in sys.argv else Path('output/pose-phase1b');sources=[Path('output/pose-phase0/frozen/output/hand-model-candidates/blendswap-hands-rigged/extracted/Hands + armature.blend'),p/'weight-trial-v2/native-review.blend'];result={}
for src in sources:
 bpy.ops.wm.open_mainfile(filepath=str(src.resolve()))
 rows={}
 for side,name in [('left','Hand.L'),('right','Hand.R')]:
  m=bpy.data.objects[name].data
  vertices=[list(v.co) for v in m.vertices];polys=[list(f.vertices) for f in m.polygons]
  rows[side]={'vertices_sha256':hashlib.sha256(json.dumps(vertices).encode()).hexdigest(),'polygon_loops_sha256':hashlib.sha256(json.dumps(polys).encode()).hexdigest(),'vertices':len(vertices),'polygons':len(polys)}
 result[str(src)]=rows
values=list(result.values());assert values[0]==values[1]
(p/'weight-native-topology.json').write_text(json.dumps({'exact_original_mesh_preserved':True,'files':result},indent=2),encoding='utf8')
print('Original vertex positions and polygon loops match exactly')
