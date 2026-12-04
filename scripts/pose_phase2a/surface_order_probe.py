"""Photo-supported local surface ordering probe; fixes palms and global placement."""
import sys,json,time
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from threadpoolctl import threadpool_limits
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from pose_phase2a.inputs import *
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from pose_phase1.rig import load_rig
from pose_phase2a.solver import Problem,Experiment
from pose_phase1b.evaluate import render_real
P=ROOT/'output/pose-phase2a';out=P/'surface-order-probe';out.mkdir(exist_ok=False)
a=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1');rigs={s:load_rig(a,s,ROOT/'output/pose-phase0/native/extraction.json') for s in SIDES};name='F_05';sk,cam,points,pixels,meta,photo,source=load_case(a,name);base=read(P/'ablations'/name/'scale_depth.json');t=np.load(P/'ablations'/name/'scale_depth.npz')['matrices'];meshes={s:linear_blend_skin(getattr(a,s+'_mesh'),t) for s in SIDES}
annotations={'source_image':str(photo),'source_sha256':sha(photo),'basis':'Manual inspection of visible upper right-hand finger/nail overlapping the other hand in the source photograph; ordinal visibility only, NOT measured 3D contact.','front_hand':'right','back_hand':'left','pixels':[[240,120],[260,123],[278,125]],'minimum_clearance_mm':.5,'scope':'local finger rotations only; both palms fixed; no global hand separation','adopted':False}

def ray(mesh,px):
 xy=to_pixels(mesh.vertices,meta)[mesh.faces];v0=xy[:,1]-xy[:,0];v1=xy[:,2]-xy[:,0];v2=np.array(px)-xy[:,0];den=v0[:,0]*v1[:,1]-v0[:,1]*v1[:,0];ok=abs(den)>1e-10;u=np.zeros(len(den));v=u.copy();u[ok]=(v2[ok,0]*v1[ok,1]-v2[ok,1]*v1[ok,0])/den[ok];v[ok]=(v0[ok,0]*v2[ok,1]-v0[ok,1]*v2[ok,0])/den[ok];ids=np.flatnonzero(ok&(u>=0)&(v>=0)&(u+v<=1))
 if not len(ids):return None
 bary=np.column_stack([1-u[ids]-v[ids],u[ids],v[ids]]);z=np.sum(mesh.vertices[mesh.faces[ids],2]*bary,axis=1)
 return [(int(ids[k]),bary[k],float(z[k])) for k in [int(z.argmin()),int(z.argmax())]]

samples=[]
for px in annotations['pixels']:
 hits={s:ray(meshes[s],px) for s in SIDES}
 if any(v is None for v in hits.values()):continue
 samples.append({'px':px,'front':hits['right'][1],'back':hits['left'][0]})
annotations['initial_ray_samples']=[{'pixel':r['px'],'front_exit_z':r['front'][2],'back_entry_z':r['back'][2],'overlap_mm':(r['front'][2]-r['back'][2])*1000} for r in samples]
(out/'source-annotations.json').write_text(json.dumps(annotations,indent=2),encoding='utf8');print('rays',annotations['initial_ray_samples'],flush=True)
if not samples:raise RuntimeError('No matched model surface at supplied photo regions; no contact target invented')
problems={};initial={};slots={};lo=[];hi=[];x0=[]
for s,r in rigs.items():
 e=Experiment(scale=base[s]['uniform_scale'],depth_confidence=.1);origin=points[s][0];problem=Problem(r,(points[s]-origin)/e.scale,np.tile([1,1,.1],(21,1)),None,e);initial[s]=np.array(base[s]['final_parameters']);problems[s]=problem
 ids=[]
 for k,(i,_,_) in enumerate(problem.specs):
  if r.names[i].startswith(('f_index.','f_middle.')):ids+=list(range(6+3*k,9+3*k))
 slots[s]=np.array(ids);x0.extend(initial[s][ids]);lo.extend(np.maximum(problem.lower[ids]+1e-8,initial[s][ids]-np.radians(8)));hi.extend(np.minimum(problem.upper[ids]-1e-8,initial[s][ids]+np.radians(8)))
x0=np.array(x0);lo=np.array(lo);hi=np.array(hi);x0=np.clip(x0,lo+1e-10,hi-1e-10)
# Each fixed material surface point is a barycentric combination of native skin
# vertices, not a landmark centre. Recheck moving-ray ordering after fitting.
material={s:[] for s in SIDES}
for r in samples:
 for s,key in [('right','front'),('left','back')]:
  face,bary,_=r[key];mesh=getattr(a,s+'_mesh');vid=mesh.faces[face];weights={}
  for j,b in zip(vid,bary):
   for bone,w in zip(mesh.joint_indices[j],mesh.joint_weights[j]):
    if w==0:continue
    local=list(rigs[s].asset_indices).index(int(bone));vec=np.linalg.inv(rigs[s].bind_world[local])@np.r_[mesh.vertices[j],1]
    weights.setdefault(local,np.zeros(4));weights[local]+=float(b*w)*vec
  material[s].append(weights)
def evaluate(x,with_contact=True,return_data=False):
 residual=[];values={};matrices={};offset=0;xs={}
 for s,r in rigs.items():
  pr=problems[s];v=initial[s].copy();v[slots[s]]=x[offset:offset+len(slots[s])];offset+=len(slots[s]);xs[s]=v;residual.extend(pr.residual(v));pose,world,pred=pr.evaluate(v,False);shape=np.array(base[s]['shape_to_scene']);matrices[s]=shape@r.skinning(pose);values[s]=np.array([(shape@sum((world[i]@p for i,p in weights.items()),np.zeros(4)))[:3] for weights in material[s]])
 if with_contact:
  gap=(values['right'][:,2]-values['left'][:,2])*1000+.5;residual.extend(np.maximum(0,gap)/.5)
  for s in SIDES:residual.extend(((to_pixels(values[s],meta)-np.array([r['px'] for r in samples]))/2).ravel())
 if return_data:return matrices,values,xs
 return np.array(residual)
report={}
for label,enabled in [('same_budget_control',False),('surface_order',True)]:
 start=time.perf_counter()
 with threadpool_limits(limits=1):fit=least_squares(lambda x:evaluate(x,enabled),x0,bounds=(lo,hi),jac='2-point',max_nfev=60,loss='soft_l1',ftol=1e-8,xtol=1e-8,gtol=1e-7)
 mat,values,xs=evaluate(fit.x,enabled,True);new=t.copy()
 for s,r in rigs.items():new[list(r.asset_indices)]=mat[s]
 ms={s:linear_blend_skin(getattr(a,s+'_mesh'),new) for s in SIDES};render_real(list(ms.values()),sk,cam,out/(label+'.png'));np.savez_compressed(out/(label+'.npz'),matrices=new)
 updated=[]
 for px in annotations['pixels']:
  f=ray(ms['right'],px);b=ray(ms['left'],px);updated.append({'px':px,'overlap_mm':None if f is None or b is None else (f[1][2]-b[0][2])*1000})
 report[label]={'solve_s':time.perf_counter()-start,'nfev':int(fit.nfev),'converged':bool(fit.success),'rechecked_ray_overlaps':updated,'fixed_palms':True,'max_parameter_change_deg':float(abs(fit.x-x0).max()*180/np.pi),'xy_rms_pixels':{s:float(np.sqrt(np.mean(np.sum((to_pixels(problems[s].evaluate(xs[s],False)[2]*base[s]['uniform_scale']+points[s][0],meta)-pixels[s])**2,axis=1)))) for s in SIDES}}
 print(label,report[label],flush=True)
(out/'result.json').write_text(json.dumps(report,indent=2),encoding='utf8')
