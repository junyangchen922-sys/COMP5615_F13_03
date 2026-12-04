"""Validated per-asset axes; no implicit fallback or global sign rule."""
import json,hashlib
from pathlib import Path
import numpy as np
PROFILE=Path(__file__).with_name('asset_axes.json')
def load_profile(rig,path=PROFILE):
    raw=Path(path).read_bytes();data=json.loads(raw)
    if data['schema']!='hand-anatomical-axes/1.0' or rig.shape_id!=data['asset_version']:
        raise ValueError('Anatomical profile belongs to a different asset; calibration required')
    hand=data['hands'][rig.side]
    if [b['name'] for b in hand['bones']]!=list(rig.names):raise ValueError('Bone mapping changed')
    for i,b in enumerate(hand['bones']):
        q=np.array(b['anatomical_frame_in_native']);bind=np.array(b['native_bind_world'])
        if not np.allclose(q.T@q,np.eye(3),atol=1e-7) or np.linalg.det(q)<.999999:raise ValueError('Invalid anatomical frame')
        if not np.allclose(bind,rig.bind_world[i],atol=1e-7):raise ValueError('Profile binding mismatch')
    return {**hand,'profile_sha256':hashlib.sha256(raw).hexdigest(),'profile_version':data['version']}
