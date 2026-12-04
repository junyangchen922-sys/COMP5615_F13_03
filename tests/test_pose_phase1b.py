# ruff: noqa: E402
"""Phase 1B correctness checks independent of visual acceptance."""
import json,sys,hashlib
from pathlib import Path
import numpy as np
import pytest
from scipy.spatial.transform import Rotation
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'src'),str(ROOT/'fingerspelling-asset-generator/src')]
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from pose_phase1.rig import load_rig,CompletePose
from pose_phase1b.axes import load_profile
from pose_phase1b import solver
P=ROOT/'output/pose-phase1b'
@pytest.fixture(scope='module')
def rigs():
 a=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1')
 return {s:load_rig(a,s,ROOT/'output/pose-phase0/native/extraction.json') for s in ['left','right']}
@pytest.mark.parametrize('side',['left','right'])
def test_explicit_frames_preserve_binding_and_point_palmar(rigs,side):
 r=rigs[side];p=load_profile(r);normal=np.array(p['palmar_direction_bind_m'])
 assert len(p['bones'])==22
 for i,b in enumerate(p['bones']):
  q=np.array(b['anatomical_frame_in_native']);np.testing.assert_allclose(q.T@q,np.eye(3),atol=1e-7)
  if not b['name'].startswith('f_'):continue
  plus=r.bind_pose();rots=plus.local_rotations.copy();rots[i]=q@Rotation.from_rotvec([.01,0,0]).as_matrix()@q.T
  w=r.fk(CompletePose(plus.palm_world,rots));delta=w[i,:3,:3]@r.tails_local[i]-r.bind_world[i,:3,:3]@r.tails_local[i]
  assert delta@normal>0
  # Independent native Blender +X scan moved towards the opposite surface.
  assert b['native_small_angle_evidence']['X']['towards_palmar_m_per_rad']<0
@pytest.mark.parametrize('side',['left','right'])
def test_anatomical_frame_jacobian_matches_finite_difference(rigs,side):
 r=rigs[side];points=r.points(r.bind_world);problem=solver.HandProblem(r,points,np.ones((21,3)),(),solver.SolverConfig());x=problem.initial_parameters()
 x[6:]=np.minimum(problem.upper[6:]-.02,np.maximum(problem.lower[6:]+.02,.015));analytic=problem.jacobian(x)
 for j in range(problem.n):
  h=1e-6;a=x.copy();b=x.copy();a[j]+=h;b[j]-=h
  numeric=(problem.residual(a)-problem.residual(b))/(2*h)
  np.testing.assert_allclose(analytic[:,j],numeric,rtol=3e-5,atol=2e-5)
def test_profile_never_applies_negative_x_rule_to_fps():
 a=load_rigged_hand_asset(ROOT/'hand-assets/opengameart-fps-arms-cc0-v2');r=load_rig(a,'right')
 with pytest.raises(ValueError,match='different asset'):load_profile(r)
def test_configuration_frozen_before_heldouts():
 for name,h in json.loads((P/'config-lock.json').read_text(encoding='utf8')).items():
  assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==h
@pytest.mark.parametrize('side',['left','right'])
def test_full_native_pose_replay_and_terminal_roll_ambiguity(rigs,side):
 r=rigs[side];full=[];points=[]
 for name in ['bind-rest','terminal-roll30']:
  d=np.load(P/'comparison'/name/'A_native/pose.npz');p,diag=r.import_skinning(d['matrices'][list(r.asset_indices)]);p2=CompletePose.from_dict(r,p.to_dict(r))
  np.testing.assert_allclose(r.skinning(p),r.skinning(p2),atol=1e-12)
  assert not diag['observations_used'];points.append(r.points(r.fk(p)));full.append(d[side+'_vertices'])
 assert np.max(np.linalg.norm(points[0]-points[1],axis=1))*1000<.001
 assert np.max(np.linalg.norm(full[0]-full[1],axis=1))*1000>.5
