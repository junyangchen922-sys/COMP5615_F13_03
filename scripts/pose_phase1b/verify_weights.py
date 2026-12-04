"""Verify bounded weight trial, unchanged complete poses/topology and runtime parity."""
import sys,json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'fingerspelling-asset-generator/src')]
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from pose_phase0.metrics import stats
P=Path(sys.argv[1]);asset=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1');report={'adopted':False,'cases':{},'policy':'same fixed bind mesh and pose; only bounded native weights differ'}
for folder in sorted((P/'weight-trial-v2').iterdir()):
 if not folder.is_dir() or not (folder/'right.npz').exists():continue
 rows={}
 for side in ['left','right']:
  a=np.load(P/'actions'/folder.name/(side+'.npz'));b=np.load(folder/(side+'.npz'));mesh=getattr(asset,side+'_mesh');w=b['native_weights'];t=b['transforms'];verts=np.zeros_like(mesh.vertices)
  for j in range(len(t)):verts+=(mesh.vertices@t[j,:3,:3].T+t[j,:3,3])*w[:,j,None]
  error=np.linalg.norm(verts-b['vertices'],axis=1)*1000;delta=np.linalg.norm(a['vertices']-b['vertices'],axis=1)*1000
  assert json.loads((P/'weight-native-topology.json').read_text())['exact_original_mesh_preserved']
  assert np.array_equal(a['faces'],b['faces'])
  changed_cage_triangles=int(np.count_nonzero(np.any(a['base_faces']!=b['base_faces'],axis=1)))
  matrix=float(np.max(abs(a['transforms']-t)));assert matrix<1e-6
  assert error.max()<.001 and np.max(abs(w.sum(1)-1))<1e-10
  rows[side]={'same_native_polygon_topology':True,'same_final_triangles':True,'changed_deformed_cage_tessellation_triangles':changed_cage_triangles,'max_matrix_difference':matrix,'runtime_lbs_vs_native_mm':stats(error),'original_vs_trial_surface_mm':stats(delta)}
 report['cases'][folder.name]=rows
print(json.dumps(report,indent=2));(P/'weight-trial-validation.json').write_text(json.dumps(report,indent=2),encoding='utf8')
