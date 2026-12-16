"""Exercise all survivor poses and compare garment intersections on the same mesh."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile
import shutil
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from build import KIT, ROLES, BIN, GAME, blender, compile_model, run, check_role
from source import prepare,fit
from motion import evaluate,intersects
from verify import inspect
from verify_arms import inspect as inspect_hands
import arms
from stock import read_files


def synthetic_checks():
    base=[[0,0,0],[2,0,0],[0,2,0]]
    cross=[[.3,.3,-1],[.3,.3,1],[.9,.5,1]]
    edge=[[0,0,0],[2,0,0],[0,0,2]]
    clear=[[0,0,2],[2,0,2],[0,2,2]]
    tri=np.array([base,cross,edge,clear,base],float)
    assert intersects(tri,[0],[1])==1 and intersects(tri,[1],[0])==1
    assert intersects(tri,[0],[2,3,4])==0
    assert intersects(tri,[0],[]) is None


def test(role,folder,meshdir,compile_rig,refs):
    bones=prepare(KIT,role,folder)
    with np.load(meshdir/'mesh0.npz') as archive:
        mesh=dict(archive)
    row={'role':role}
    for label,enabled in [('before',False),('after',True)]:
        fitted=fit(mesh,bones,enabled)
        assert np.allclose(fitted[3].sum(1),1,atol=1e-5) and np.min(fitted[3])>=0
        variants,report=evaluate(mesh,bones,fitted)
        assert all(x.shape==mesh['xyz'].shape for x in variants.values())
        assert all(np.linalg.norm(x-variants['bind'])>1 for k,x in variants.items() if k!='bind')
        row[label]=report
    if compile_rig:
        for i in range(3):
            shutil.copyfile(meshdir/f'mesh{i}.npz',folder/f'mesh{i}.npz')
        high=(meshdir/'mesh.json').exists() and json.loads((meshdir/'mesh.json').read_text())['texture']==4096
        if high and (meshdir/'hands-source.npz').exists():
            shutil.copyfile(meshdir/'hands-source.npz',folder/'hands-source.npz')
        compile_model(folder,role)
        assert json.loads((folder/'motion.json').read_text())==row['after']
        bodies=folder/'game/models/survivors'
        row['model']=inspect(role,bones,bodies)
        mdl=(bodies/('survivor_'+ROLES[role]+'.mdl')).read_bytes()
        row['model']['animations']=check_role(GAME,role,mdl)
        row['arms']=arms.compile_arms(GAME,folder,role,BIN/'studiomdl.exe',run,refs[arms.model_name(role)],high=high)
        inspect_hands(folder,row['arms'])
    return row


def main():
    p=argparse.ArgumentParser()
    p.add_argument('model',type=Path)
    p.add_argument('--quality',default='balanced',choices=['low','balanced','high'])
    p.add_argument('--jobs',default=1,type=int,choices=range(1,5))
    p.add_argument('--compile',action='store_true')
    p.add_argument('--report',type=Path)
    args=p.parse_args()
    synthetic_checks()
    (ROOT/'work').mkdir(exist_ok=True)
    refs=read_files(GAME,[arms.model_name(role) for role in ROLES]) if args.compile else {}
    rows=[]
    with tempfile.TemporaryDirectory(dir=ROOT/'work') as temp:
        meshdir=Path(temp)
        if args.model.is_dir():
            meshdir=args.model.resolve()
        else:
            blender(meshdir,'bake',args.quality,'toon','hands',blend=args.model.resolve())
        def check(role):
            with tempfile.TemporaryDirectory(dir=temp) as stage:
                return test(role,Path(stage),meshdir,args.compile,refs)
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            for row in pool.map(check,ROLES):
                rows.append(row)
                print(json.dumps(row),flush=True)
                if args.report:
                    args.report.write_text(json.dumps(rows,indent=2),encoding='utf8')
    print('Passed 8 survivor pose checks'+(' with compiled body and hand meshes' if args.compile else ''))

if __name__=='__main__':
    main()
