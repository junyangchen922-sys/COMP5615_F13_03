"""Limited surface overlap diagnostics; no claim of penetration volume."""
import sys,json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from pose_phase2a.inputs import *
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from pose_phase0.metrics import contact_metrics
asset=load_rigged_hand_asset(ROOT/'hand-assets/blendswap-hands-rigged-cc0-candidate-v1');p=ROOT/'output/pose-phase2a';rows={}
for name in PRIMARY:
 rows[name]={}
 for route in ['B_structure','C_1B','C_2A','C_2A_stable']:
  path=p/'ablations'/name/'motion.npz' if route=='C_2A_stable' else p/'results'/name/route/'pose.npz';t=np.load(path)['matrices'];meshes=[linear_blend_skin(getattr(asset,s+'_mesh'),t) for s in SIDES];rows[name][route]=contact_metrics(meshes,asset)
 print(name,flush=True)
(p/'contacts.json').write_text(json.dumps({'method':'Frozen VTK triangle intersections, digit partitions from existing dominant weights','limitations':'Counts are not depth, volume, naturalness or skin-contact correctness. Same-digit folds and mixed palm regions can be missed; cuffs are open.','cases':rows},indent=2),encoding='utf8')
