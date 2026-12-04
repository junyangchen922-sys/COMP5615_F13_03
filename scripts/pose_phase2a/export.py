"""Existing strict SVG exporter applied to saved poses; no fallback/style changes."""
import sys,json,time,shutil
from pathlib import Path
from dataclasses import replace,asdict
from xml.etree import ElementTree as ET
import numpy as np,cv2
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from pose_phase2a.inputs import *
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.illustration_fidelity import retarget_fidelity,render_fidelity_svg
from fingerspelling_asset_generator.contour_vectorizer import ContourVectorizationError
from fingerspelling_asset_generator.svg_asset import SvgRenderOptions
from fingerspelling_asset_generator.pose_retarget import RetargetedPose
from pose_phase1b.evaluate import render_real
from pose_phase1.render import raster
from pose_phase1.suite import changed
from pose_phase0.run import endpoints
from pose_phase0.projection import project_complete_pose

P=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/'output/pose-phase2a';a=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1')
def overlay(meshes,points,pixels,meta,photo,path):
 im=cv2.imdecode(np.fromfile(photo,dtype=np.uint8),cv2.IMREAD_COLOR);factor=3;im=cv2.resize(im,None,fx=factor,fy=factor)
 for mesh,side,color in zip(meshes,SIDES,[(230,120,15),(35,170,20)]):
  mask=np.zeros(im.shape[:2],np.uint8);xy=np.rint(to_pixels(mesh.vertices,meta)*factor).astype(np.int32)
  for tri in xy[mesh.faces]:cv2.fillConvexPoly(mask,tri,255)
  contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE);cv2.drawContours(im,contours,-1,color,2)
  pred=np.rint(to_pixels(points[side],meta)*factor).astype(int);obs=np.rint(pixels[side]*factor).astype(int)
  for i,j in [(0,k) for k in [1,5,9,13,17]]+EDGES:cv2.line(im,tuple(pred[i]),tuple(pred[j]),color,2,cv2.LINE_AA)
  for j,(q,o) in enumerate(zip(pred,obs)):
   cv2.circle(im,tuple(o),3,(20,20,230),-1);cv2.circle(im,tuple(q),3,color,-1);cv2.line(im,tuple(o),tuple(q),(15,220,240),1);cv2.putText(im,str(j),tuple(q+[3,-3]),cv2.FONT_HERSHEY_SIMPLEX,.3,color,1,cv2.LINE_AA)
 cv2.imwrite(str(path),im)

summary={}
for name in PRIMARY:
 sk,cam,points,pixels,meta,photo,source=load_case(a,name);dest=P/'results'/name;dest.mkdir(parents=True,exist_ok=False);shutil.copyfile(photo,dest/'input.jpg');(dest/'input-provenance.json').write_text(json.dumps({'image':str(photo),'sha256':sha(photo),'skeleton_source':str(source),'metadata':meta},indent=2),encoding='utf8');rows={}
 for route in ['B_structure','C_1B','C_2A']:
  folder=dest/route;folder.mkdir()
  if route=='B_structure':pose=retarget_fidelity(a,sk);t=pose.bone_transforms;config={'source':'existing structure-first retarget'}
  elif route=='C_1B':t=np.load(ROOT/'output/pose-phase1b/comparison'/name/'C_1B/pose.npz')['matrices'];config={'source':'frozen Phase1B matrices unchanged'}
  else:t=np.load(P/'ablations'/name/'scale_depth.npz')['matrices'];config=read(P/'ablations'/name/'scale_depth.json');shutil.copyfile(P/'ablations'/name/'scale_depth.json',folder/'solution.json')
  np.savez_compressed(folder/'pose.npz',matrices=t);render_sk=sk
  predicted={s:endpoints(a,t,s) for s in SIDES}
  for s in SIDES:render_sk=changed(render_sk,s,predicted[s])
  start=time.perf_counter();meshes=[linear_blend_skin(getattr(a,s+'_mesh'),t) for s in SIDES];skin_s=time.perf_counter()-start
  start=time.perf_counter();camera=render_real(meshes,sk,cam,folder/'shaded.png');shading_s=time.perf_counter()-start;overlay(meshes,predicted,pixels,meta,photo,folder/'image-overlay.png')
  np.savez_compressed(folder/'surface.npz',**{s+'_vertices':m.vertices for s,m in zip(SIDES,meshes)})
  start=time.perf_counter();scale=read(P/'ablation-audit.json')[name]['shared_scale'] if route=='C_2A' else 1
  pose=RetargetedPose(t,{s:scale for s in SIDES},{},method='phase2a-explicit-matrices',render_skeleton=render_sk)
  illustration=project_complete_pose(a,render_sk,cam,pose);projection_s=time.perf_counter()-start
  context={'route':route,'case':name,'input_image_sha256':sha(photo),'input_metadata':'../input-provenance.json','pose':'pose.npz','config':config,'publication_ready':False,'default_changed':False,'shape_policy':'one shared fixed uniform scale; no segment stretch' if route=='C_2A' else 'unchanged baseline','depth_policy':'weak pseudo-depth prior' if route=='C_2A' else 'baseline','contact_enforced':False,'visual_accepted':False}
  diagnostics=dict(illustration.art.diagnostics);diagnostics['phase2a']=context
  if route=='C_2A':diagnostics['fidelity']={**diagnostics['fidelity'],'finger_width':'uniform-whole-shape-scale-only','palm_roots':'authored-parent-FK-offsets','hand_landmarks_changed':True}
  illustration=replace(illustration,art=replace(illustration.art,diagnostics=diagnostics));exports={};svg_s=0
  for style,texture in [('structure',False),('final',True)]:
   start=time.perf_counter()
   try:
    svg=render_fidelity_svg(illustration,SvgRenderOptions(name+' '+route,name+' '+route,'Experimental real-input diagnosis; not visually approved','both'),textures=texture)
    assert 'currentColor' in svg and 'clipPath' not in svg
    root=ET.fromstring(svg);md=next(e for e in root.iter() if e.tag.endswith('metadata'));data=json.loads(md.text);data.update(phase2a=context,publication_ready=False,manifest='manifest.json');md.text=json.dumps(data,sort_keys=True);ET.register_namespace('','http://www.w3.org/2000/svg');svg=ET.tostring(root,encoding='unicode');(folder/(style+'.svg')).write_text(svg,encoding='utf8');raster(svg,folder/(style+'.png'));exports[style]={'status':'strict-exported','file':style+'.svg','sha256':sha(folder/(style+'.svg'))}
   except ContourVectorizationError as e:
    exports[style]={'status':'strict-rejected','error':str(e),'file':None};im=np.full((1024,1024,3),255,np.uint8);cv2.putText(im,'STRICT SVG EXPORT REJECTED',(50,430),cv2.FONT_HERSHEY_SIMPLEX,1,(20,20,180),2);cv2.imwrite(str(folder/(style+'.png')),im)
   svg_s+=time.perf_counter()-start
  row={'context':context,'camera':camera,'exports':exports,'timing_s':{'skin':skin_s,'shade':shading_s,'projection_structure':projection_s,'svg_and_qt':svg_s},'per_hand':{s:{'residual_pixels':(to_pixels(predicted[s],meta)-pixels[s]).tolist(),'rms_pixels':float(np.sqrt(np.mean(np.sum((to_pixels(predicted[s],meta)-pixels[s])**2,axis=1)))),'residual_xyz_mm':((predicted[s]-points[s])*1000).tolist()} for s in SIDES},'known_asset_issue':'native thenar groove; not attributed to C','uses_diagnostic_svg_fallback':False,'publication_ready':False}
  (folder/'manifest.json').write_text(json.dumps(row,indent=2),encoding='utf8');rows[route]=row;print(name,route,exports,flush=True)
 summary[name]=rows
(P/'results-summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
