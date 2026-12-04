"""Asset-specific surface annotations and native finite-difference calibration.
Never imports the solver. Native scans are its independent input.
"""
import sys,json,hashlib
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'fingerspelling-asset-generator/src')]
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from native_pose_audit.render_native import poly

def unit(v):return v/np.linalg.norm(v)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def point(t,p):return (t@np.r_[p,1])[:3]
P=Path(sys.argv[1]);asset=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1')
spec=json.loads((ROOT/'output/pose-phase0/native/extraction.json').read_text(encoding='utf8'))
config={'schema':'hand-anatomical-axes/1.0','version':'hands-rigged-surface-calibrated-v1','asset_version':asset.asset_version,'shape_policy':'existing bind mesh; explicitly remove authored Bone.018 pose scale 1.097131; no dynamic scale','annotation_policy':'Palmar/dorsal surfaces identified in native audit crease/pad and dorsal views; paired surface landmarks define orientation. NOT a universal world-Z rule.','native_scan_sha256':sha(P/'scans/manifest.json'),'hands':{}}
for side in ['left','right']:
 mesh=getattr(asset,side+'_mesh');surface=poly(mesh.vertices,mesh.faces)
 # These side labels come from reviewed native surface images, not joint names.
 # Rays identify exact mesh cells for those visible surfaces; saved annotations
 # must be checked on the accompanying palm/dorsal labelled views.
 camera_palm=np.array([0,0,-1 if side=='left' else 1.])
 center=np.array([0,.045,0.]);landmarks={}
 for label,ray in [('palmar_pad_surface',camera_palm),('dorsal_surface',-camera_palm)]:
  pts,cells=surface.ray_trace(center+ray*.15,center-ray*.15,first_point=True)
  if not len(pts):raise ValueError('No annotation surface hit')
  landmarks[label]={'point_m':np.asarray(pts).reshape(-1,3)[0].tolist(),'triangle_index':int(np.asarray(cells).ravel()[0]),'evidence':'native-audit labelled palmar/dorsal view; explicit surface annotation'}
 palm=unit(np.array(landmarks['palmar_pad_surface']['point_m'])-landmarks['dorsal_surface']['point_m'])
 bdata=spec[side]['bones'];byname={b['name'].split('.')[0]+('.'+b['name'].split('.')[1] if b['name'].startswith(('f_','thumb.')) else ''):b for b in bdata}
 radial=unit(np.array(bdata[3]['rest_head'])-np.array(bdata[15]['rest_head']))
 hand={'surface_annotations':landmarks,'palmar_direction_bind_m':palm.tolist(),'radial_direction_bind_m':radial.tolist(),'bones':[]}
 for idx,b in enumerate(bdata):
  R=np.array(b['rest_axes']);R=np.linalg.svd(R)[0]@np.linalg.svd(R)[2]
  y=unit(np.array(b['rest_tail'])-b['rest_head']);samples={};stem=b['name'][:-2]
  for ax in range(3):
   minus=P/'scans'/f"scan-{stem}-{'XYZ'[ax]}--8"/(side+'.npz');plus=P/'scans'/f"scan-{stem}-{'XYZ'[ax]}-+8"/(side+'.npz')
   if not minus.exists():continue
   vectors=[]
   for f in [minus,plus]:
    t=np.load(f)['transforms'];reg=np.linalg.inv(t[1]);vectors.append(point(reg@t[idx],b['rest_tail']))
   velocity=(vectors[1]-vectors[0])/(2*np.radians(8))
   samples['XYZ'[ax]]={'native_degrees':[-8,8],'endpoint_derivative_m_per_rad':velocity.tolist(),'towards_palmar_m_per_rad':float(velocity@palm),'towards_radial_m_per_rad':float(velocity@radial),'minus_file':str(minus),'plus_file':str(plus)}
  if stem in ['forearm','hand']:
   Q=np.eye(3);bounds=None;prior=None;kind='whole-palm/forearm rigid placement; not a digit hinge'
  elif stem.startswith(('thumb','palm_thumb')):
   # Native thumb motion is defined separately: root transport / CMC opposition /
   # MCP flex / IP flex. Do not impose the four-finger palm-plane hinge.
   sign=1 if samples['X']['towards_palmar_m_per_rad']>0 else -1
   Q=np.diag([sign,1,sign]);bounds=[[-85,100],[-70,70],[-75,75]] if stem=='palm_thumb' else [[-75,105],[-60,60],[-55,55]]
   prior=[1e6]*3;kind={'palm_thumb':'thenar root transport; not an anatomical extra thumb joint','thumb.01':'CMC/metacarpal segment: opposition is coupled X/Z, roll ambiguous','thumb.02':'MCP/proximal segment flex, independent of CMC opposition','thumb.03':'IP/distal segment flex; terminal roll unobservable'}[stem]
  else:
   x=unit(np.cross(y,palm));z=unit(np.cross(x,y));Q=R.T@np.column_stack([x,y,z])
   if stem.startswith('palm_'):bounds=[[-15,15],[-10,10],[-12,12]];prior=[80,30,30];kind='metacarpal cupping/spread; preserve authored root offset'
   elif '.01' in stem:bounds=[[-20,105],[-12,12],[-30,30]];prior=[1500,30,180];kind='MCP flex / longitudinal roll / side swing'
   elif '.02' in stem:bounds=[[-10,120],[-6,6],[-6,6]];prior=[1500,15,20];kind='PIP flex; side/roll remain conservative engineering priors'
   else:bounds=[[-15,95],[-6,6],[-6,6]];prior=[1500,15,20];kind='DIP flex; terminal roll unobservable'
  world=R@Q
  parent=next((p for p in bdata if p['name']==b['parent']),None)
  bind=np.eye(4);bind[:3,:3]=R;bind[:3,3]=b['rest_head']
  parent_bind=np.eye(4)
  if parent:parent_bind[:3,:3]=parent['rest_axes'];parent_bind[:3,3]=parent['rest_head']
  hand['bones'].append({'name':b['name'],'source_bone':b['source'],'parent':b['parent'],'native_bind_world':bind.tolist(),'native_bind_local':(np.linalg.inv(parent_bind)@bind if parent else bind).tolist(),'native_bind_axes':R.tolist(),'anatomical_frame_in_native':Q.tolist(),'parameters':['flex_or_thumb_palmar_motion','longitudinal_right_hand_roll','side_swing_or_thumb_across_palm'],'motion_definition':kind,'positive_parameter_tip_direction':{'flex_palmar_dot':float(np.cross(world[:,0],y)@palm),'side_radial_dot':float(np.cross(world[:,2],y)@radial)},'native_small_angle_evidence':samples,'bounds_deg':bounds,'prior_sigma_deg':prior,'limits_evidence':'unchanged Phase1 engineering magnitudes in calibrated frames; NOT certified anatomical limits','axis_identity':'native binding retained; anatomical frame explicitly separate; rotations Q @ R_XYZ @ Q.T'})
 config['hands'][side]=hand
out=Path(sys.argv[2]) if len(sys.argv)>2 else P/'recalibrated-asset-axes.json'
if out.exists():raise FileExistsError(f'Refusing to overwrite calibration: {out}')
out.write_text(json.dumps(config,indent=2),encoding='utf8');print(out)
