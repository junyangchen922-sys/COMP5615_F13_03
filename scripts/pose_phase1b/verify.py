"""Verify protected history, output references and full-pose rigid roundtrips."""
import sys,json,hashlib,subprocess
from pathlib import Path
from html.parser import HTMLParser
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'fingerspelling-asset-generator/src')]
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from pose_phase1.rig import load_rig,CompletePose
from pose_phase1b.evaluate import check_lock
P=Path(sys.argv[1]).resolve();BASE=ROOT/'output/pose-phase1b';read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'));sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
start=read(BASE/'start-state.json');check_lock(P)
for name,h in start['protected_source_sha256'].items():assert sha(ROOT/name)==h and sha(BASE/'protected-source'/name)==h,name
for name,r in start['entry_corrections'].items():assert sha(ROOT/name)==r['after_sha256'] and sha(ROOT/r['preserved_copy'])==r['before_sha256'],name
if (P/'recalibration-check.json').exists():assert read(P/'recalibration-check.json')==read(ROOT/'scripts/pose_phase1b/asset_axes.json')
def semantic(v):
 if isinstance(v,dict):return {k:semantic(x) for k,x in v.items() if k not in ['minus_file','plus_file','native_scan_sha256']}
 if isinstance(v,list):return [semantic(x) for x in v]
 return v
if (P/'recalibrated-asset-axes.json').exists():assert semantic(read(P/'recalibrated-asset-axes.json'))==semantic(read(ROOT/'scripts/pose_phase1b/asset_axes.json'))

class Links(HTMLParser):
 def __init__(self):super().__init__();self.paths=[]
 def handle_starttag(self,tag,attrs):
  for k,v in attrs:
   if k in ['src','href'] and not v.startswith(('http','#')):self.paths.append(v)
a=Links();a.feed((P/'index.html').read_text(encoding='utf8'));missing=[v for v in a.paths if not (P/v).exists() and v!='verification.json'];assert not missing,missing[:20]
asset=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1');rigs={s:load_rig(asset,s,ROOT/'output/pose-phase0/native/extraction.json') for s in ['left','right']};count=0;scale=0.;matrix=0.
for f in (P/'comparison').glob('*/C_*-solutions.json'):
 route=f.stem.replace('-solutions','');d=read(f);saved=np.load(f.parent/route/'pose.npz')['matrices']
 for side,r in rigs.items():
  pose=CompletePose.from_dict(r,d[side]['pose']);m=r.skinning(pose);matrix=max(matrix,float(abs(m-saved[list(r.asset_indices)]).max()));scale=max(scale,float(abs(np.linalg.svd(m[:,:3,:3],compute_uv=False)-1).max()));count+=1
assert matrix<1e-10 and scale<1e-10
summary=read(P/'comparison/summary.json');assert len(summary)==54
report={'publication_ready':False,'default_changed':False,'visual_acceptance':'not passed; direction improvement only','protected_source_files':len(start['protected_source_sha256']),'historical_entry_corrections_preserved':3,'gallery_references_checked':len(a.paths),'complete_pose_roundtrips':count,'max_matrix_difference':matrix,'max_skinning_scale_deviation':scale,'new_config_lock_verified':True,'frozen_C_lock_verified':True,'cases':len(summary),'native_complete_pose_vs_blender_max_mm':max(v['max'] for r in summary.values() for v in r['native_equivalence_mm'].values()),'protected_older_checks':read(BASE/'protected-state-verification.json'),'source_sha256':{str(p.relative_to(ROOT)):sha(p) for p in (ROOT/'scripts/pose_phase1b').glob('*') if p.is_file()},'branch':subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip(),'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'tracked_diff':subprocess.check_output(['git','diff','--stat'],cwd=ROOT,text=True),'staged_diff':subprocess.check_output(['git','diff','--cached','--stat'],cwd=ROOT,text=True)}
assert report['head']==start['head'] and not report['tracked_diff'] and not report['staged_diff']
(P/'verification.json').write_text(json.dumps(report,indent=2),encoding='utf8');print(json.dumps({k:v for k,v in report.items() if k not in ['protected_older_checks','source_sha256']},indent=2))
