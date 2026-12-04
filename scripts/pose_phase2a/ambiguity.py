"""Replay one counterexample; same display cameras for nominal/noisy results."""
import sys,json
from pathlib import Path
from dataclasses import replace
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from pose_phase2a.inputs import *
from pose_phase2a.solver import solve,Experiment
from pose_phase1.rig import load_rig
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from pose_phase1b.evaluate import render_real
P=ROOT/'output/pose-phase2a';out=P/'ambiguity';out.mkdir(exist_ok=False);asset=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1');sk,cam,points,pixels,meta,photo,_=load_case(asset,'M_05');rng=np.random.default_rng(104);noisy={s:points[s]+rng.normal(0,[.5*meta['layout']['scale_m_per_px']]*2+[.003],(21,3)) for s in SIDES};scale,_=shared_scale({s:load_rig(asset,s,ROOT/'output/pose-phase0/native/extraction.json') for s in SIDES},noisy);t=np.tile(np.eye(4),(len(asset.rig.bones),1,1));results={}
for s in SIDES:
 r=load_rig(asset,s,ROOT/'output/pose-phase0/native/extraction.json');t[list(r.asset_indices)],results[s]=solve(r,noisy[s],Experiment(scale=scale,depth_confidence=.1))
np.savez_compressed(out/'noisy-pose.npz',matrices=t);(out/'counterexample.json').write_text(json.dumps({'input_case':'M_05','photo':str(photo),'photo_sha256':sha(photo),'pixel_noise_sigma':.5,'pseudo_depth_noise_sigma_mm':3,'seed':104,'noisy_observations':{s:x.tolist() for s,x in noisy.items()},'results':results,'interpretation':'Demonstrates this solver instability under weak observations; not a proof that all possible solvers must fail'},indent=2),encoding='utf8')
for route,t in [('nominal',np.load(P/'ablations/M_05/scale_depth.npz')['matrices']),('noisy',t)]:
 meshes=[linear_blend_skin(getattr(asset,s+'_mesh'),t) for s in SIDES]
 render_real(meshes,sk,cam,out/(route+'-front.png'));render_real(meshes,sk,replace(cam,direction=(.8,0,.6)),out/(route+'-oblique.png'))
