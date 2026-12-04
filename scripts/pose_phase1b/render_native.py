"""Fixed-camera native evidence: surface labels and complete skeleton overlays."""
import sys,json,time
from pathlib import Path
import numpy as np,pyvista as pv
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from native_pose_audit.render_native import poly,VIEWS,FOCUS,SCALE,panel
SPEC=json.loads((ROOT/'output/pose-phase0/native/extraction.json').read_text(encoding='utf8'))
PROFILE=json.loads((ROOT/'scripts/pose_phase1b/asset_axes.json').read_text(encoding='utf8'))

def annotate_xray(path,t,side,view,focus_bone=None):
    # Explicit x-ray diagnostic overlay, not visibility classification.
    im=Image.open(path).convert('RGB');draw=ImageDraw.Draw(im)
    direction=np.array(VIEWS[view],float);direction/=np.linalg.norm(direction)
    right=np.cross(-direction,[0,1,0]);right/=np.linalg.norm(right);up=np.cross(right,-direction)
    def project(p):
        q=np.asarray(p)-FOCUS
        return tuple((np.array([q@right,-q@up])*800/(2*SCALE)+400).tolist())
    for i,b in enumerate(SPEC[side]['bones']):
        if b['source']=='Bone.020':continue
        pts=np.array([(t[i]@np.r_[b[k],1])[:3] for k in ['rest_head','rest_tail']])
        chosen=b['source']==focus_bone
        draw.line([project(v) for v in pts],fill='#c0263c' if chosen else '#28659b',width=4 if chosen else 2)
        if chosen:
            axes=t[i,:3,:3]@np.array(b['rest_axes'])*.018
            for k,c in enumerate(['#d32030','#167b26','#2430ba']):
                start=project(pts[0]);end=project(pts[0]+axes[:,k]);draw.line([start,end],fill=c,width=4)
                draw.ellipse((end[0]-3,end[1]-3,end[0]+3,end[1]+3),fill=c);draw.text((end[0]+4,end[1]-12),'XYZ'[k],fill=c)
    draw.rectangle((0,0,800,27),fill='white');draw.text((10,8),'X-RAY skeleton/axes overlay | native '+side+' | '+view+' | '+str(focus_bone or 'all bones'),fill='#18232d')
    im.save(path)

def overlay(v,f,t,side,path,view,focus_bone=None,labels=True):
    scene=pv.Plotter(off_screen=True,window_size=(800,800));scene.set_background('white')
    scene.add_mesh(poly(v,f),color='#c6b9a8',opacity=.52,smooth_shading=True,ambient=.3,diffuse=.7,specular=.06,reset_camera=False)
    for i,b in enumerate(SPEC[side]['bones']):
        if b['source']=='Bone.020':continue
        pts=np.array([(t[i]@np.r_[b[k],1])[:3] for k in ['rest_head','rest_tail']])
        scene.add_lines(pts,color='#bc2535' if b['source']==focus_bone else '#235f9d',width=4 if b['source']==focus_bone else 2,connected=True)
        if b['source']==focus_bone:
            axes=(t[i,:3,:3]@np.array(b['rest_axes']))*.015
            for k,c in enumerate(['#da2847','#268441','#274fcf']):scene.add_arrows(pts[:1],axes[:,k][None,:],mag=1,color=c)
    if labels:
        landmarks=PROFILE['hands'][side]['surface_annotations']
        p=[];names=[]
        for key,ann in landmarks.items():
            facing=float(np.dot(VIEWS[view],PROFILE['hands'][side]['palmar_direction_bind_m']))
            if abs(facing)>.2 and key.startswith('palmar') != (facing>0):continue
            p.append((t[1]@np.r_[ann['point_m'],1])[:3]);names.append('PALMAR surface' if key.startswith('palmar') else 'DORSAL surface')
        scene.add_point_labels(np.array(p),names,font_size=13,point_size=7,always_visible=True,shape_opacity=.75)
    scene.camera_position=[FOCUS+np.array(VIEWS[view])*3,FOCUS,(0,1,0)];scene.enable_parallel_projection();scene.camera.parallel_scale=SCALE
    scene.screenshot(str(path));scene.close();annotate_xray(path,t,side,view,focus_bone)

def main():
    root=Path(sys.argv[1]);start=time.perf_counter()
    recipes=json.loads((root/'manifest.json').read_text(encoding='utf8'))['recipes']
    for rec in recipes:
        name=rec['id']
        for side in ['left','right']:
            d=np.load(root/name/(side+'.npz'));reg=np.linalg.inv(d['transforms'][1]);v=d['vertices']@reg[:3,:3].T+reg[:3,3];t=reg@d['transforms'];dest=root/name/'overlay'/side;dest.mkdir(parents=True,exist_ok=True)
            for view in VIEWS:overlay(v,d['faces'],t,side,dest/(view+'.png'),view,rec.get('scan',{}).get('source_bone'))
        print(name,flush=True)
    (root/'overlay-timing.json').write_text(json.dumps({'seconds':time.perf_counter()-start,'camera':VIEWS,'parallel_scale':SCALE,'focus':FOCUS.tolist(),'surface_geometry_smoothing':False,'bones_use_full_native_transforms':True}),encoding='utf8')
if __name__=='__main__':main()
