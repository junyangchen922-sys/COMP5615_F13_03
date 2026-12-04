"""Same limited intersection diagnostic on A/B/frozen C/new C; no contact acceptance."""
import sys,json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'fingerspelling-asset-generator/src')]
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from pose_phase0.metrics import intersections
P=Path(sys.argv[1]);asset=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1');groups={}
for side in ['left','right']:
 mesh=getattr(asset,side+'_mesh');dominant=mesh.joint_indices[np.arange(len(mesh.vertices)),mesh.joint_weights.argmax(1)];names=np.array([asset.rig.bones[i].name for i in dominant]);groups[side]={}
 for digit in ['thumb','index','middle','ring','pinky','palm']:
  mask=np.array([n.startswith(('hand.','palm_')) if digit=='palm' else digit in n and not n.startswith('palm_') for n in names]);groups[side][digit]=mesh.faces[mask[mesh.faces].sum(1)>=2]
report={'method':'VTK triangle boundary intersection; majority-weight regions; shared vertices excluded','limitations':'No penetration depth, validity or volume. Misses same-digit folds, mixed region boundaries, coplanar contact; cuff is open. Not a naturalness score.','cases':{}}
for name in ['open','index-coordinated-40','thumb-opposition-20','multi-fist-candidate-50','heldout-asymmetric','heldout-thumb','E_05','F_05','M_05']:
 rows={}
 for folder in sorted((P/'comparison'/name).iterdir()):
  if not (folder/'pose.npz').exists():continue
  d=np.load(folder/'pose.npz');row={}
  for side in groups:
   v=d[side+'_vertices'];g=groups[side];keys=list(g);row[side]={}
   for i,k in enumerate(keys):
    for other in keys[i+1:]:row[side][k+'/'+other]=intersections(v,g[k],v,g[other],True)
  row['inter_hand']=intersections(d['left_vertices'],asset.left_mesh.faces,d['right_vertices'],asset.right_mesh.faces,False) if name.endswith('_05') else {'note':'Synthetic hands are separated for individual deformation diagnosis; not a contact test'}
  rows[folder.name]=row
 report['cases'][name]=rows
 print(name,flush=True)
(P/'route-intersections.json').write_text(json.dumps(report,indent=2),encoding='utf8')
