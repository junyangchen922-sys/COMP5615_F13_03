"""Read-only real-input provenance and reversible image-plane transform."""
import sys,json,hashlib
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'src'),str(ROOT/'fingerspelling-asset-generator/src')]
from cv_experiment.schema3 import load_sign_skeleton
from pose_phase1.suite import case_input,hand_points
from fingerspelling_asset_generator.svg_asset import CameraSnapshot
PRIMARY=['E_05','F_05','M_05'];HELDOUT=['E_08','F_08','M_06'];SIDES=['left','right'];EDGES=[(i,i+1) for start in [1,5,9,13,17] for i in range(start,start+3)]
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def load_case(asset,name):
 folder=ROOT/'output/pose-phase0/frozen/fingerspelling-asset-generator/tests/fixtures/illustration_golden/v2'/name/'source' if name in PRIMARY else ROOT/'output/bsl-planar-real-tests'/name/'after'
 sk=load_sign_skeleton(folder);meta=read(folder/'body.json')['metadata']['image_observations'];layout=meta['layout']
 if not layout.get('applied') or layout['method']!='shared_image_xy_v1':raise ValueError('This experiment requires a recorded fallback image transform')
 scan=next(r for r in read(ROOT/'output/bsl-planar-real-tests/scan.json') if r['case']==name);photo=Path(scan['source']);assert photo.exists()
 camera=case_input(asset,name)[2] if name in PRIMARY else CameraSnapshot((0,0,-3),(0,0,0),(0,1,0),(0,0,1))
 points={s:hand_points(sk,s) for s in SIDES};pixels={s:np.array([[q['x_px'],q['y_px']] for q in meta['hands'][s]['landmarks']]) for s in SIDES}
 return sk,camera,points,pixels,meta,photo,folder

def to_pixels(points,meta):
 l=meta['layout'];anchor=np.array([l['world_anchor_m'][k] for k in ['x','y']]);px=np.array([l['image_anchor_px'][k] for k in ['x','y']]);sign=np.array([l['x_sign'],l['y_sign']])
 return (np.asarray(points)[...,:2]-anchor)/l['scale_m_per_px']*sign+px

def shared_scale(rigs,points):
 values=[]
 for side,r in rigs.items():
  bind=r.points(r.bind_world)
  values += [float(np.linalg.norm(points[side][j]-points[side][i])/np.linalg.norm(bind[j]-bind[i])) for i,j in EDGES]
 raw=float(np.median(values));return float(np.clip(raw,.65,1.4)),{'ratios':values,'median':raw,'range':[.65,1.4],'method':'both hands pooled median 3D segment ratio; one isotropic shape scale, not metric calibration'}
