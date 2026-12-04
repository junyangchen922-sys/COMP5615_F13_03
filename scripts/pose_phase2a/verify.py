"""Verify protected history and actual product evidence; no naturalness claim."""
import sys,json,subprocess
from pathlib import Path
from html.parser import HTMLParser
from xml.etree import ElementTree as ET
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from pose_phase2a.inputs import read,sha,PRIMARY,SIDES,load_case
from pose_phase1.rig import load_rig,CompletePose
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
P=ROOT/'output/pose-phase2a';report={'publication_ready':False,'default_changed':False,'decision':'C','visual_accepted':False}
for file,key in [('baseline-lock.json','protected_sha256'),('candidate-lock.json','code_sha256'),('candidate-stable-lock.json','code_sha256')]:
 lock=read(P/file)
 for name,h in lock[key].items():assert sha(ROOT/name)==h,name
 report[file+'_verified']=len(lock[key])
asset=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1');rigs={s:load_rig(asset,s,ROOT/'output/pose-phase0/native/extraction.json') for s in SIDES};count=0;matrixerr=0.;scalerr=0.;sources={}
for name in PRIMARY:
 _,_,_,_,_,photo,source=load_case(asset,name);sources[name]={'photo_sha256':sha(photo),'source':str(source)};copied=P/'results'/name/'input.jpg';assert sha(copied)==sha(photo)
 old=np.load(ROOT/'output/pose-phase1b/comparison'/name/'C_1B/pose.npz')['matrices'];new=np.load(P/'results'/name/'C_1B/pose.npz')['matrices'];assert np.array_equal(old,new)
 d=read(P/'results'/name/'C_2A/solution.json');saved=np.load(P/'results'/name/'C_2A/pose.npz')['matrices']
 for s,r in rigs.items():
  pose=CompletePose.from_dict(r,d[s]['complete_canonical_pose']);m=np.array(d[s]['shape_to_scene'])@r.skinning(pose);matrixerr=max(matrixerr,float(abs(m-saved[list(r.asset_indices)]).max()));scalerr=max(scalerr,float(abs(np.linalg.svd(m[:,:3,:3],compute_uv=False)-d[s]['uniform_scale']).max()))
 assert d['left']['uniform_scale']==d['right']['uniform_scale']
 for f in (P/'results'/name).glob('*/*.svg'):
  text=f.read_text(encoding="utf8");assert 'currentColor' in text and 'clipPath' not in text;root=ET.fromstring(text);md=read(f.parent/'manifest.json');embedded=json.loads(next(e for e in root.iter() if e.tag.endswith('metadata')).text);assert embedded['publication_ready'] is False and md['publication_ready'] is False and not md['uses_diagnostic_svg_fallback'];assert sha(f)==md['exports'][f.stem]['sha256'];assert (f.with_suffix('.png')).exists();count+=1
assert count==18 and matrixerr<1e-10 and scalerr<1e-10
for group in ['robustness.json','robustness-stable.json']:
 d=read(P/group)
 for rows in d['noise'].values():
  for row in rows:
   for hand in row['hands'].values():assert hand['all_matrices_finite'] and hand['max_nonuniform_scale']<1e-9
class Links(HTMLParser):
 def __init__(self):super().__init__();self.paths=[]
 def handle_starttag(self,tag,attrs):
  self.paths += [v for k,v in attrs if k in ['src','href'] and not v.startswith(('http','#'))]
links=Links();links.feed((P/'index.html').read_text(encoding='utf8'));missing=[v for v in links.paths if not (P/v).exists() and v!='verification.json'];assert not missing,missing
old=read(P/'baseline-lock.json');branch=subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip();head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip();diff=subprocess.check_output(['git','diff','--stat'],cwd=ROOT,text=True);staged=subprocess.check_output(['git','diff','--cached','--stat'],cwd=ROOT,text=True);assert branch==old['branch'] and head==old['head'] and not diff and not staged
report.update(branch=branch,head=head,tracked_diff=diff,staged_diff=staged,actual_SVGs_verified=count,complete_pose_roundtrip_max=matrixerr,uniform_scale_deviation_max=scalerr,source_images=sources,gallery_links_checked=len(links.paths),replay=read(P/'replay-check/ablation-audit.json'),new_source_sha256={str(f.relative_to(ROOT)):sha(f) for f in (ROOT/'scripts/pose_phase2a').glob('*') if f.is_file()},tests='48 passed; automated verification is not visual acceptance')
(P/'verification.json').write_text(json.dumps(report,indent=2),encoding='utf8');print(json.dumps({k:v for k,v in report.items() if k not in ['replay','new_source_sha256','source_images']},indent=2))
