import sys,json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from pose_phase2a.inputs import *
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from pose_phase1.rig import load_rig,CompletePose
from pose_phase2a.stable_solver import solve,Experiment
from pose_phase1b.evaluate import render_real
P=ROOT/'output/pose-phase2a';a=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1');rigs={s:load_rig(a,s,ROOT/'output/pose-phase0/native/extraction.json') for s in SIDES};neutral={s:CompletePose.from_dict(r,read(ROOT/'output/pose-phase1b/comparison/open'/(s+'-complete-pose.json'))) for s,r in rigs.items()}
report={}
for name in PRIMARY:
 sk,cam,points,pixels,meta,photo,source=load_case(a,name);scale,_=shared_scale(rigs,points);folder=P/'ablations'/name;rows={}
 for mode in ['twist','motion']:
  rs={};t=np.tile(np.eye(4),(len(a.rig.bones),1,1))
  for s,r in rigs.items():t[list(r.asset_indices)],rs[s]=solve(r,points[s],Experiment(scale=scale,depth_confidence=.1,prior_mode=mode),neutral[s])
  np.savez_compressed(folder/(mode+'.npz'),matrices=t);(folder/(mode+'.json')).write_text(json.dumps(rs,indent=2),encoding='utf8');render_real([linear_blend_skin(getattr(a,s+'_mesh'),t) for s in SIDES],sk,cam,folder/(mode+'-shaded.png'));rows[mode]=rs
  print(name,mode,[(s,round(d['rms_xy_mm'],2),d['converged']) for s,d in rs.items()],flush=True)
 report[name]=rows
(P/'prior-ablation.json').write_text(json.dumps(report,indent=2),encoding='utf8')
