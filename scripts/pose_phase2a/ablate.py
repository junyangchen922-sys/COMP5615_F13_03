"""Single-factor ablations, original input audit; no image-specific tuning."""
import sys,json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from pose_phase2a.inputs import *
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from pose_phase1.rig import load_rig,CompletePose
from pose_phase2a.solver import solve,Experiment
from fingerspelling_asset_generator.illustration_fidelity import retarget_fidelity
P=ROOT/'output/pose-phase2a';OUT=P/'ablations';OUT.mkdir(exist_ok=False)
a=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1');rigs={s:load_rig(a,s,ROOT/'output/pose-phase0/native/extraction.json') for s in SIDES};neutral={s:CompletePose.from_dict(r,read(ROOT/'output/pose-phase1b/comparison/open'/(s+'-complete-pose.json'))) for s,r in rigs.items()};report={}
for name in PRIMARY:
 sk,cam,points,pixels,meta,photo,source=load_case(a,name);scale,scale_info=shared_scale(rigs,points);folder=OUT/name;folder.mkdir()
 record={'photo':str(photo),'photo_sha256':sha(photo),'source':str(source),'source_sha256':{f.name:sha(f) for f in source.glob('*.json')},'layout':meta['layout'],'shared_scale':scale,'scale_evidence':scale_info,'pixel_roundtrip_max':{s:float(abs(to_pixels(points[s],meta)-pixels[s]).max()) for s in SIDES},'routes':{}}
 variants={'C_1B':Experiment(),'scale_only':Experiment(scale=scale),'xy_only':Experiment(depth_confidence=0),'depth_only':Experiment(depth_confidence=.1),'neutral_only':Experiment(neutral_reference=True),'init_only':Experiment(neutral_start=True)}
 for route,config in variants.items():
  t=np.tile(np.eye(4),(len(a.rig.bones),1,1));rs={}
  for side,r in rigs.items():t[list(r.asset_indices)],rs[side]=solve(r,points[side],config,neutral[side])
  np.savez_compressed(folder/(route+'.npz'),matrices=t);(folder/(route+'.json')).write_text(json.dumps(rs,indent=2),encoding='utf8');record['routes'][route]={s:{k:v for k,v in d.items() if k in ['rms_3d_mm','axis_rms_mm','rms_xy_mm','active_bounds','nfev','converged','cost','optimality','status_original_3d_limits']} for s,d in rs.items()}
 print(name,'scale',scale,{k:{s:round(v['rms_xy_mm'],2) for s,v in row.items()} for k,row in record['routes'].items()},flush=True)
 report[name]=record
(P/'ablation-audit.json').write_text(json.dumps(report,indent=2),encoding='utf8')
