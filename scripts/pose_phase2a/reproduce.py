"""Reproduce the retained C_2A candidate into a NEW directory only."""
import sys,json,argparse,subprocess
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from pose_phase2a.inputs import *
from pose_phase2a.solver import solve,Experiment
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from pose_phase1.rig import load_rig
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--export',action='store_true');args=p.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
lock=read(ROOT/'output/pose-phase2a/candidate-lock.json')
for path,h in lock['code_sha256'].items():assert sha(ROOT/path)==h
asset=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1');rigs={s:load_rig(asset,s,ROOT/'output/pose-phase0/native/extraction.json') for s in SIDES};audit={}
for name in PRIMARY:
 _,_,points,_,_,_,_=load_case(asset,name);scale,info=shared_scale(rigs,points);folder=out/'ablations'/name;folder.mkdir(parents=True);rs={};t=np.tile(np.eye(4),(len(asset.rig.bones),1,1))
 for s,r in rigs.items():t[list(r.asset_indices)],rs[s]=solve(r,points[s],Experiment(scale=scale,depth_confidence=.1))
 np.savez_compressed(folder/'scale_depth.npz',matrices=t);(folder/'scale_depth.json').write_text(json.dumps(rs,indent=2),encoding='utf8');original=np.load(ROOT/'output/pose-phase2a/ablations'/name/'scale_depth.npz')['matrices'];audit[name]={'shared_scale':scale,'scale_evidence':info,'matrix_max_difference_from_recorded':float(abs(t-original).max())};print(name,audit[name]['matrix_max_difference_from_recorded'],flush=True)
(out/'ablation-audit.json').write_text(json.dumps(audit,indent=2),encoding='utf8');(out/'candidate-lock.json').write_text(json.dumps(lock,indent=2),encoding='utf8')
if args.export:subprocess.run([sys.executable,str(ROOT/'scripts/pose_phase2a/export.py'),str(out)],cwd=ROOT,check=True)
