"""Read all runtime asset bytes and use the existing loader; only --report is written."""
import argparse,hashlib,json,stat,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'fingerspelling-asset-generator/src'))
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset,discover_rigged_hand_asset

def audit():
    record={'schema':'archive-asset-audit/1','git_reference':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'assets':[],'repairs_performed':False}
    for version in ['opengameart-fps-arms-cc0-v1','opengameart-fps-arms-cc0-v2','blendswap-hands-rigged-cc0-candidate-v1']:
        root=ROOT/'hand-assets'/version;st=root.lstat();attrs=getattr(st,'st_file_attributes',0)
        assert not (attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT),version+' requires explicit link audit'
        manifest=json.loads((root/'asset_manifest.json').read_bytes());row={'version':version,'directory_type':'ordinary directory; no reparse attribute','resolved_path_matches':root.resolve()==root,'files':[]}
        for name in ['asset_manifest.json',*manifest['files']]:
            path=root/name;data=path.read_bytes();h=hashlib.sha256(data).hexdigest();expected=manifest['files'].get(name);rel=path.relative_to(ROOT).as_posix();blob=subprocess.check_output(['git','show','HEAD:'+rel],cwd=ROOT)
            assert expected is None or h==expected,(version,name,'manifest mismatch')
            assert data==blob,(version,name,'differs from tracked Git object')
            if name.endswith('.json'):json.loads(data)
            row['files'].append({'path':rel,'bytes_read':len(data),'sha256':h,'matches_manifest':True if expected else 'manifest has no self-hash','matches_git_blob':True,'git_blob_bytes':len(blob)})
        asset=load_rigged_hand_asset(root)
        row.update(loader='passed: mesh, rig, weights, mapping, curves, semantic regions and licence',vertices={'left':len(asset.left_mesh.vertices),'right':len(asset.right_mesh.vertices)},licence=manifest['licence'],manifest_sha256=hashlib.sha256((root/'asset_manifest.json').read_bytes()).hexdigest(),manifest_size_contract='SHA256 recorded; byte sizes not specified by original manifest')
        record['assets'].append(row)
    active=ROOT/'hand-assets/active_asset.json';raw=active.read_bytes();assert raw==subprocess.check_output(['git','show','HEAD:hand-assets/active_asset.json'],cwd=ROOT)
    record['active']={'version':discover_rigged_hand_asset().asset_version,'selector_sha256':hashlib.sha256(raw).hexdigest(),'fully_loaded':True,'selector_unchanged':True}
    record['access_observation']='Restricted agent process reports access denied for FPS directories; same-user unsandboxed read and full loader succeed. No filesystem repair, ACL change, link replacement or asset switch.'
    return record

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--report',type=Path,required=True);args=p.parse_args();result=audit();args.report.parent.mkdir(parents=True,exist_ok=True);args.report.write_text(json.dumps(result,indent=2),encoding='utf8');print('All three assets fully read, manifest hashes and Git blob bytes match. Active:',result['active']['version'])
