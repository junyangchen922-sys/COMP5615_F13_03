"""One bounded native weight ablation; same topology, axes, poses and LBS."""
import bpy,json,sys,runpy,hashlib
from pathlib import Path
from mathutils import Matrix
import numpy as np
out=Path(sys.argv[sys.argv.index('--')+1]);spec=json.loads(Path('output/pose-phase0/native/extraction.json').read_text(encoding='utf8'));profile=json.loads(Path('scripts/pose_phase1b/asset_axes.json').read_text(encoding='utf8'))
record={'hypothesis':'Non-contact thenar groove remains at 10/20/30 opposition. Test reduced root pull on palmar root/palm mixed vertices only.','policy':'at most 25% of existing Bone.021 weight transferred to Bone.016; static spatial taper; original bind vertices/faces and total weights unchanged','accepted':False,'hands':{}}
for side,mn in [('left','Hand.L'),('right','Hand.R')]:
 obj=bpy.data.objects[mn];c=Matrix(spec[side]['canonical_from_world']);normal=np.array(profile['hands'][side]['palmar_direction_bind_m']);changes=[]
 for vertex in obj.data.vertices:
  before={obj.vertex_groups[g.group].name:float(g.weight) for g in vertex.groups};a=before.get('Bone.016',0);b=before.get('Bone.021',0)
  v=np.array(c@obj.matrix_world@vertex.co);rad=((v[0]-.018)/.03)**2+((v[1]-.024)/.03)**2
  palmar=max(0,min(1,float(v@normal)/.016));falloff=max(0,1-rad/2)**2
  fraction=.25*min(1,a/.15)*palmar*falloff;amount=b*fraction
  if amount<1e-6:continue
  if a+amount>1.000001:raise ValueError('Would clamp a skin weight')
  obj.vertex_groups['Bone.016'].add([vertex.index],a+amount,'REPLACE');obj.vertex_groups['Bone.021'].add([vertex.index],b-amount,'REPLACE')
  changes.append({'vertex':vertex.index,'bind_canonical_m':v.tolist(),'before':before,'transfer_to_palm':float(amount),'root_transfer_fraction':float(fraction)})
 obj['phase1b_weight_trial']=True
 record['hands'][side]={'base_vertices':len(obj.data.vertices),'base_polygons':len(obj.data.polygons),'changed_vertices':changes}
 print(side,'changed',len(changes),flush=True)
runpy.run_path('scripts/pose_phase1b/native.py',run_name='__main__')
(out/'weight-changes.json').write_text(json.dumps(record,indent=2),encoding='utf8')
