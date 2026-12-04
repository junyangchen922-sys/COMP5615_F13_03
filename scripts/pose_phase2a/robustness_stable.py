"""Locked-candidate heldout real images and independent measurement-noise tests."""
import sys,json,time
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from pose_phase2a.inputs import *
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.illustration_fidelity import retarget_fidelity
from pose_phase1.rig import load_rig,CompletePose
from pose_phase1b.solver import solve_hand,Observations
from pose_phase2a.stable_solver import solve,Experiment
from pose_phase1b.evaluate import render_real
P=ROOT/'output/pose-phase2a';lock=read(P/'candidate-stable-lock.json')
for f,h in lock['code_sha256'].items():assert sha(ROOT/f)==h
asset=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1');rigs={s:load_rig(asset,s,ROOT/'output/pose-phase0/native/extraction.json') for s in SIDES}
report={'heldout':{},'noise':{},'policy':'Locked before heldouts; cold-start solves, scale re-estimated each time; no pose labels or true rotations supplied; Gaussian errors are perturbations not visibility confidence'}
neutral={s:CompletePose.from_dict(r,read(ROOT/'output/pose-phase1b/comparison/open'/(s+'-complete-pose.json'))) for s,r in rigs.items()}
for name in ['B_07','E_09','F_09']:
 sk,cam,points,pixels,meta,photo,source=load_case(asset,name);scale,_=shared_scale(rigs,points);folder=P/'heldout-stable'/name;folder.mkdir(parents=True,exist_ok=False);routes={}
 for route in ['B_structure','C_1B','C_2A']:
  t=np.tile(np.eye(4),(len(asset.rig.bones),1,1));row={}
  if route=='B_structure':t=retarget_fidelity(asset,sk).bone_transforms
  else:
   for s,r in rigs.items():
    if route=='C_2A':m,d=solve(r,points[s],Experiment(scale=scale,depth_confidence=.1),neutral[s]);row[s]=d
    else:
     res=solve_hand(r,Observations(points[s]));m=r.skinning(res.pose);row[s]=res.to_dict(r)
    t[list(r.asset_indices)]=m
  meshes=[linear_blend_skin(getattr(asset,s+'_mesh'),t) for s in SIDES];render_real(meshes,sk,cam,folder/(route+'.png'));np.savez_compressed(folder/(route+'.npz'),matrices=t);routes[route]=row
 (folder/'results.json').write_text(json.dumps({'photo':str(photo),'sha256':sha(photo),'scale':scale,'routes':routes},indent=2),encoding='utf8');report['heldout'][name]={'photo':str(photo),'scale':scale,'C_2A':{s:{k:v for k,v in d.items() if k in ['rms_xy_mm','rms_3d_mm','converged','status_original_3d_limits','active_bounds','nfev']} for s,d in routes['C_2A'].items()}};print('heldout',name,flush=True)
for name in PRIMARY:
 sk,cam,points,pixels,meta,photo,source=load_case(asset,name);reference=read(P/'ablations'/name/'motion.json');rows=[]
 for sigma_px in [.5,1.5,3.]:
  for seed in [619,720,821,922,1023]:
   rng=np.random.default_rng(seed);noisy={s:points[s]+rng.normal(0,[sigma_px*meta['layout']['scale_m_per_px']]*2+[.003],(21,3)) for s in SIDES};scale,_=shared_scale(rigs,noisy);row={'pixel_sigma':sigma_px,'depth_sigma_mm':3,'seed':seed,'scale':scale,'hands':{}}
   for s,r in rigs.items():
    m,d=solve(r,noisy[s],Experiment(scale=scale,depth_confidence=.1),neutral[s]);new=np.array(d['predicted_points_m']);old=np.array(reference[s]['predicted_points_m']);q=CompletePose.from_dict(r,d['complete_canonical_pose']);ref=CompletePose.from_dict(r,reference[s]['complete_canonical_pose']);angles=Rotation.from_matrix(q.local_rotations@ref.local_rotations.transpose(0,2,1)).magnitude()*180/np.pi
    row['hands'][s]={'converged':d['converged'],'status':d['status_original_3d_limits'],'solve_s':d['solve_s'],'point_displacement_xyz_rms_mm':np.sqrt(np.mean(((new-old)*1000)**2,axis=0)).tolist(),'point_displacement_xy_rms_px':float(np.sqrt(np.mean(np.sum((to_pixels(new,meta)-to_pixels(old,meta))**2,axis=1)))),'max_local_rotation_difference_deg':float(angles.max()),'max_rotation_bone':r.names[int(angles.argmax())],'per_bone_rotation_deg':angles.tolist(),'all_matrices_finite':bool(np.isfinite(m).all()),'max_nonuniform_scale':float(abs(np.linalg.svd(m[:,:3,:3],compute_uv=False)-scale).max())}
   rows.append(row)
 report['noise'][name]=rows;print('noise',name,flush=True)
(P/'robustness-stable.json').write_text(json.dumps(report,indent=2),encoding='utf8')
for f,h in lock['code_sha256'].items():assert sha(ROOT/f)==h
