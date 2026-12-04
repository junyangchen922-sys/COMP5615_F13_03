"""Independent Phase 1B comparisons; frozen and new C receive only observations."""
import sys,json,time,hashlib
from pathlib import Path
from dataclasses import asdict
import numpy as np,pyvista as pv
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'src'),str(ROOT/'fingerspelling-asset-generator/src')]
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.illustration_fidelity import retarget_fidelity
from pose_phase0.run import make_skeleton,endpoints
from pose_phase0.metrics import stats,pose_metrics
from pose_phase1.rig import load_rig
from pose_phase1.suite import case_input,verify_lock
from pose_phase1 import solver as frozen
from pose_phase1b import solver as revised
from native_pose_audit.render_native import render,poly,VIEWS

def read(p):return json.loads(p.read_text(encoding='utf8'))
def check_lock(p):
 for name,sha in read(p/'config-lock.json').items():
  assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==sha,name
 verify_lock()
def render_real(meshes,sk,cam,path):
 d=np.array(cam.direction);d=d/np.linalg.norm(d);right=np.cross(d,cam.view_up);right/=np.linalg.norm(right);up=np.cross(right,d)
 shoulders=np.array([[v.x,v.y,v.z] for v in (sk.body.left_shoulder,sk.body.right_shoulder)]);scale=295/np.linalg.norm(shoulders[0]-shoulders[1]);focus=shoulders.mean(0)-up*96/scale
 scene=pv.Plotter(off_screen=True,window_size=(1024,1024));scene.set_background('white')
 for m,c in zip(meshes,['#b2bbc7','#cbc0b1'],strict=True):scene.add_mesh(poly(m.vertices,m.faces),color=c,smooth_shading=True,ambient=.25,diffuse=.75,specular=.08,reset_camera=False)
 scene.camera_position=[focus-d*3,focus,up];scene.enable_parallel_projection();scene.camera.parallel_scale=256/scale;scene.screenshot(str(path));scene.close()
 return {'camera':asdict(cam),'focus':focus.tolist(),'parallel_scale':256/scale,'matched_to':'Phase0/1 shoulder anchor 256,160 and shoulder width 295'}
def main():
 p=Path(sys.argv[1]);out=p/'comparison';out.mkdir(exist_ok=False);check_lock(p)
 asset=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1');spec=read(ROOT/'output/pose-phase0/native/extraction.json');rigs={s:load_rig(asset,s,ROOT/'output/pose-phase0/native/extraction.json') for s in ['left','right']};lookup={b.name:i for i,b in enumerate(asset.rig.bones)}
 axes={n:r.bind_world[i,:3,:3] for r in rigs.values() for i,n in enumerate(r.names)}
 cases=[(r['id'],p/'actions'/r['id'],r) for r in read(p/'actions/manifest.json')['recipes']]
 cases += [(r['id'],p/'scans'/r['id'],r) for r in read(p/'scans/manifest.json')['recipes'] if r.get('scan',{}).get('runtime_bone_stem','').startswith('f_') and r['scan']['native_axis']==0]
 cases += [(n,None,{'kind':'real-image-derived-no-A'}) for n in ['E_05','F_05','M_05']]
 summary={}
 for name,src,recipe in cases:
  dest=out/name;dest.mkdir();ref=None;native={};gs={};rec={'case':name,'kind':recipe['kind'],'source':str(src),'publication_ready':False,'default_changed':False,'routes':{},'native_equivalence_mm':{},'full_pose_replay':{}}
  if src:
   ref=np.tile(np.eye(4),(len(lookup),1,1))
   for side in rigs:
    d=np.load(src/(side+'.npz'));reg=np.linalg.inv(d['transforms'][1]);g=np.eye(4);g[:3,:3]=np.diag([-1,1,-1]) if side=='left' else np.eye(3);g[:3,3]=[-.11 if side=='left' else .11,.35,0];gs[side]=g;t=g@reg@d['transforms']
    for i,b in enumerate(spec[side]['bones']):ref[lookup[b['name']]]=t[i]
    native[side]=d['vertices']@(g@reg)[:3,:3].T+(g@reg)[:3,3]
   sk=make_skeleton(asset,ref);cam=None
  else:sk,_,cam,_,_,_=case_input(asset,name)
  observations={s:np.array([[v.x,v.y,v.z] for v in getattr(sk,s+'_hand').landmarks]) for s in rigs}
  (dest/'observations.json').write_text(json.dumps({s:v.tolist() for s,v in observations.items()},indent=2),encoding='utf8')
  poses={}
  if ref is not None:poses['A_native']=ref
  start=time.perf_counter();poses['B_structure']=retarget_fidelity(asset,sk).bone_transforms;rec['routes']['B_structure']={'reconstruction_s':time.perf_counter()-start}
  for route,module in [('C_frozen',frozen),('C_1B',revised)]:
   matrices=np.tile(np.eye(4),(len(lookup),1,1));solutions={}
   for side,r in rigs.items():
    res=module.solve_hand(r,module.Observations(observations[side],provenance='native-scans-or-photo; no label supplied'))
    solutions[side]=res.to_dict(r)
    if res.pose is None:raise ValueError(f'No finite pose {name}/{route}/{side}')
    matrices[list(r.asset_indices)]=r.skinning(res.pose)
   poses[route]=matrices
   (dest/(route+'-solutions.json')).write_text(json.dumps(solutions,indent=2),encoding='utf8')
   rec['routes'][route]={'status':{s:r['status'] for s,r in solutions.items()},'solve_s':{s:r['diagnostics']['solve_seconds'] for s,r in solutions.items()}}
  for route,t in poses.items():
   folder=dest/route;folder.mkdir();row=rec['routes'].setdefault(route,{});row.update(points_mm={},surface_mm={},skin_s={},render_s={});saved={'matrices':t};meshes=[]
   if ref is not None:row['rotations']=pose_metrics(asset,ref,t,axes)
   for side,r in rigs.items():
    start=time.perf_counter();m=linear_blend_skin(getattr(asset,side+'_mesh'),t);row['skin_s'][side]=time.perf_counter()-start;meshes.append(m);saved[side+'_vertices']=m.vertices
    row['points_mm'][side]=stats(np.linalg.norm(endpoints(asset,t,side)-observations[side],axis=1)*1000)
    if ref is not None:
     delta=np.linalg.norm(m.vertices-native[side],axis=1)*1000;row['surface_mm'][side]={**stats(delta),'worst_vertex':int(delta.argmax()),'worst_native_m':native[side][delta.argmax()].tolist()}
     if route=='A_native':
      rec['native_equivalence_mm'][side]=row['surface_mm'][side];full,diag=r.import_skinning(ref[list(r.asset_indices)]);rec['full_pose_replay'][side]=diag
      (dest/(side+'-complete-pose.json')).write_text(json.dumps(full.to_dict(r),indent=2),encoding='utf8')
     image_dir=folder/side;image_dir.mkdir();g=gs[side];v=(m.vertices-g[:3,3])@g[:3,:3];start=time.perf_counter()
     for view in VIEWS:render(v,m.faces,image_dir/(view+'.png'),view)
     row['render_s'][side]=time.perf_counter()-start
   if ref is None:
    start=time.perf_counter();row['camera']=render_real(meshes,sk,cam,folder/'shaded.png');row['render_s']['combined']=time.perf_counter()-start
   np.savez_compressed(folder/'pose.npz',**saved)
  (dest/'manifest.json').write_text(json.dumps(rec,indent=2),encoding='utf8');summary[name]=rec
  print(name,{r:rec['routes'][r]['status'] for r in ['C_frozen','C_1B']},flush=True)
 (out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8');check_lock(p)
if __name__=='__main__':main()
