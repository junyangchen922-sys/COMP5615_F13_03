"""Phase 2A geometry contracts; numerical checks do not certify visual quality."""
import sys,json
from pathlib import Path
import numpy as np
import pytest
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from pose_phase2a.inputs import read,sha,load_case,to_pixels,shared_scale,SIDES
from pose_phase2a.solver import solve,Experiment,Problem
from pose_phase2a.stable_solver import Problem as NeutralProblem,Experiment as NeutralExperiment
from pose_phase1.rig import load_rig,CompletePose
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
P=ROOT/'output/pose-phase2a'
@pytest.fixture(scope='module')
def setup():
 a=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1');rs={s:load_rig(a,s,ROOT/'output/pose-phase0/native/extraction.json') for s in SIDES};return a,rs
@pytest.mark.parametrize('name',['E_05','F_05','M_05'])
def test_recorded_pixel_transform_is_exact(setup,name):
 a,_=setup;_,_,points,pix,meta,_,_=load_case(a,name)
 for s in SIDES:np.testing.assert_allclose(to_pixels(points[s],meta),pix[s],atol=1e-9)
@pytest.mark.parametrize('side',SIDES)
def test_saved_uniform_shape_and_complete_pose_are_separate(setup,side):
 _,rigs=setup;r=rigs[side];d=read(P/'ablations/E_05/scale_depth.json')[side];pose=CompletePose.from_dict(r,d['complete_canonical_pose']);shape=np.array(d['shape_to_scene']);m=shape@r.skinning(pose);saved=np.load(P/'ablations/E_05/scale_depth.npz')['matrices'][list(r.asset_indices)]
 np.testing.assert_allclose(m,saved,atol=1e-10);np.testing.assert_allclose(np.linalg.svd(m[:,:3,:3],compute_uv=False),d['uniform_scale'],atol=1e-10)
 world=r.fk(pose);lengths=np.linalg.norm(np.einsum('nij,nj->ni',world[:,:3,:3],r.tails_local),axis=1);np.testing.assert_allclose(lengths,r.lengths,atol=1e-12)
@pytest.mark.parametrize('neutral',[False,True])
def test_weighted_scaled_and_neutral_jacobian(setup,neutral):
 _,rigs=setup;r=rigs['right'];points=r.points(r.bind_world);p=CompletePose.from_dict(r,read(ROOT/'output/pose-phase1b/comparison/open/right-complete-pose.json'));exp=NeutralExperiment(scale=1.1,depth_confidence=.1) if neutral else Experiment(scale=1.1,depth_confidence=.1);cls=NeutralProblem if neutral else Problem;problem=cls(r,points,np.tile([1,1,.1],(21,1)),p,exp);x=problem.initial_parameters();analytic=problem.jacobian(x)
 for i in [0,2,4,6,12,30,problem.n-2]:
  h=1e-6;a=x.copy();b=x.copy();a[i]+=h;b[i]-=h;numeric=(problem.residual(a)-problem.residual(b))/(2*h);np.testing.assert_allclose(analytic[:,i],numeric,rtol=4e-5,atol=3e-5)
def test_invalid_shape_or_nonfinite_observation_rejected(setup):
 _,rigs=setup;r=rigs['right'];points=r.points(r.bind_world)
 for exp in [Experiment(scale=0),Experiment(scale=float('nan')),Experiment(depth_confidence=-.1)]:
  with pytest.raises(ValueError):solve(r,points,exp)
 bad=points.copy();bad[4,2]=float('nan')
 with pytest.raises(ValueError):solve(r,bad)
def test_frozen_baselines_and_both_candidate_versions_unchanged():
 for name,key in [('baseline-lock.json','protected_sha256'),('candidate-lock.json','code_sha256'),('candidate-stable-lock.json','code_sha256')]:
  for path,h in read(P/name)[key].items():assert sha(ROOT/path)==h,path
