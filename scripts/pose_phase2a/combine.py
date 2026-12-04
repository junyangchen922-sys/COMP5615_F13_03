"""Combine only independently tested factors, then inspect shaded surfaces."""
import sys,json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from pose_phase2a.inputs import *
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.illustration_fidelity import retarget_fidelity
from pose_phase1.rig import load_rig,CompletePose
from pose_phase2a.solver import solve,Experiment
from pose_phase1b.evaluate import render_real
P=ROOT/'output/pose-phase2a';a=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1');rigs={s:load_rig(a,s,ROOT/'output/pose-phase0/native/extraction.json') for s in SIDES};neutral={s:CompletePose.from_dict(r,read(ROOT/'output/pose-phase1b/comparison/open'/(s+'-complete-pose.json'))) for s,r in rigs.items()}
for name in PRIMARY:
 sk,cam,points,pixels,meta,photo,source=load_case(a,name);scale,_=shared_scale(rigs,points);folder=P/'ablations'/name
 for route,config in {'scale_depth':Experiment(scale=scale,depth_confidence=.1),'scale_depth_neutral':Experiment(scale=scale,depth_confidence=.1,neutral_reference=True)}.items():
  t=np.tile(np.eye(4),(len(a.rig.bones),1,1));rs={}
  for side,r in rigs.items():t[list(r.asset_indices)],rs[side]=solve(r,points[side],config,neutral[side])
  np.savez_compressed(folder/(route+'.npz'),matrices=t);(folder/(route+'.json')).write_text(json.dumps(rs,indent=2),encoding='utf8')
  print(name,route,[(s,round(v['rms_xy_mm'],2),v['converged']) for s,v in rs.items()],flush=True)
 for route in ['B_structure','C_1B_frozen','scale_only','xy_only','depth_only','scale_depth','scale_depth_neutral']:
  if route=='B_structure':t=retarget_fidelity(a,sk).bone_transforms
  elif route=='C_1B_frozen':t=np.load(ROOT/'output/pose-phase1b/comparison'/name/'C_1B/pose.npz')['matrices']
  else:t=np.load(folder/(route+'.npz'))['matrices']
  meshes=[linear_blend_skin(getattr(a,s+'_mesh'),t) for s in SIDES];render_real(meshes,sk,cam,folder/(route+'-shaded.png'))
