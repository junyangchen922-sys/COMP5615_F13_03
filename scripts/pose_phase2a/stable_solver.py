"""Experimental fixed-shape C adapter. Does not alter Phase1B or production code."""
from dataclasses import dataclass,asdict
import time
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from threadpoolctl import threadpool_limits
from pose_phase1b.solver import HandProblem,SolverConfig
from pose_phase1.rig import CompletePose

@dataclass(frozen=True)
class Experiment:
 scale:float=1.0
 depth_confidence:float=1.0
 neutral_reference:bool=True
 neutral_start:bool=False
 prior_mode:str='motion'
 version:str='real-observation-experiment-v2a.1'

class Problem(HandProblem):
 def __init__(self,rig,points,weights,neutral,experiment):
  # Sigma is adjusted to keep the observation loss in original scene mm when
  # a uniform shape scale is applied. No per-bone length or width parameters.
  super().__init__(rig,points,weights,(),SolverConfig(observation_sigma_mm=2./experiment.scale))
  self.center=np.zeros(self.n)
  if experiment.neutral_reference:
   for k,((i,_,_),q) in enumerate(zip(self.specs,self.frames)):
    self.center[6+3*k:9+3*k]=Rotation.from_matrix(q.T@neutral.local_rotations[i]@q).as_euler('XYZ')
  if experiment.prior_mode not in ['twist','motion']:raise ValueError('Unknown neutral prior mode')
  for k,(i,_,_) in enumerate(self.specs):
   name=rig.names[i];offset=6+3*k
   if name.startswith(('thumb.','palm_thumb')):
    self.prior[offset+1]=1/np.radians(15)
    if experiment.prior_mode=='motion':self.prior[offset]=1/np.radians(45);self.prior[offset+2]=1/np.radians(35)
   elif experiment.prior_mode=='motion':
    if name.startswith('palm_'):self.prior[offset:offset+3]=1/np.radians([25,15,25])
    else:self.prior[offset]=1/np.radians(90)

 def residual(self,x):
  raw=super().residual(x)
  raw[len(self.ids)*3:len(self.ids)*3+self.n]=(x-self.center)*self.prior
  return raw

def solve(rig,points,experiment=Experiment(),neutral=None):
 if not np.isfinite(experiment.scale) or not .65<=experiment.scale<=1.4:raise ValueError('Uniform shape scale outside experiment contract')
 if not 0<=experiment.depth_confidence<=1:raise ValueError('Invalid depth confidence')
 points=np.asarray(points,float)
 if points.shape!=(21,3) or not np.isfinite(points).all():raise ValueError('Expected finite 21x3 points')
 start=time.perf_counter();origin=points[0].copy();canonical=(points-origin)/experiment.scale;weights=np.ones((21,3));weights[:,2]=experiment.depth_confidence
 problem=Problem(rig,canonical,weights,neutral,experiment);x=problem.initial_parameters()
 if experiment.neutral_start:
  x[:]=problem.center;x=np.clip(x,problem.lower+1e-9,problem.upper-1e-9)
 initial=x.copy()
 with threadpool_limits(limits=1):
  fit=least_squares(problem.residual,x,jac=problem.jacobian,bounds=(problem.lower,problem.upper),loss='soft_l1',f_scale=1,max_nfev=180,ftol=1e-8,xtol=1e-8,gtol=1e-7,x_scale='jac')
 pose,world,pred,*_=problem.evaluate(fit.x);pose.validate(rig)
 predicted=pred*experiment.scale+origin;res=(predicted-points)*1000;distance=np.linalg.norm(res,axis=1)
 shape=np.eye(4);shape[:3,:3]*=experiment.scale;shape[:3,3]=origin
 matrices=shape@rig.skinning(pose)
 # Keep the original 3D acceptance limits visible, even for a 2D-dominant fit.
 status='accepted_with_ambiguity' if fit.success and np.sqrt(np.mean(distance**2))<=5 and distance.max()<=15 else ('not_converged' if not fit.success else 'inconsistent_or_unreachable')
 active=[]
 for k,(i,_,_) in enumerate(problem.specs):
  for axis in range(3):
   j=6+3*k+axis
   if min(abs(fit.x[j]-problem.lower[j]),abs(fit.x[j]-problem.upper[j]))<1e-4:active.append(rig.names[i]+':'+['flex','roll','side'][axis])
 result={'experiment':asdict(experiment),'status_original_3d_limits':status,'converged':bool(fit.success),'nfev':int(fit.nfev),'message':str(fit.message),'optimality':float(fit.optimality),'cost':float(fit.cost),'solve_s':time.perf_counter()-start,'point_residual_xyz_mm':res.tolist(),'axis_rms_mm':np.sqrt(np.mean(res**2,axis=0)).tolist(),'rms_3d_mm':float(np.sqrt(np.mean(distance**2))),'max_3d_mm':float(distance.max()),'rms_xy_mm':float(np.sqrt(np.mean(np.sum(res[:,:2]**2,axis=1)))),'active_bounds':active,'initial_parameters':initial.tolist(),'final_parameters':fit.x.tolist(),'complete_canonical_pose':pose.to_dict(rig),'shape_to_scene':shape.tolist(),'predicted_points_m':predicted.tolist(),'uniform_scale':experiment.scale,'observation_depth_is_metric_truth':False,'distal_roll_observed':False,'neutral_reference_is_target_pose':False,'publication_ready':False,'contact_enforced':False}
 return matrices,result
