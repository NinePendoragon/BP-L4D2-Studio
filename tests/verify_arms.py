"""Compare local first-person rigs and optionally compile a supplied character for all eight slots."""
import argparse
import shutil
import struct
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from build import GAME,BIN,blender,run
import arms
from source import ROLES,humanoid
from stock import read_files


def inspect(folder,meta):
    model=folder/'game'/meta['path']
    vvd=model.with_suffix('.vvd').read_bytes()
    count=meta['vertices']
    assert count>0 and count<65536
    if meta.get('compact'):
        assert count<=4096 and meta['materials']==['gloves']
        assert (folder/'gloves.tga').stat().st_size>=2048*2048*3
        if (folder/'mesh.json').exists():
            import json
            source=json.loads((folder/'mesh.json').read_text())
            if source['source_triangles']>source['triangles'][0]:
                assert meta['independent_source']
    start=struct.unpack_from('<i',vvd,56)[0]
    rows=np.frombuffer(vvd,dtype=np.uint8,offset=start,count=count*48).reshape(-1,48)
    weights=rows[:,:12].copy().view('<f4')
    assert np.allclose(weights.sum(1),1,atol=.0001) and (weights>=0).all()
    assert rows[:,15].min()>=1 and rows[:,15].max()<=3
    normals=rows[:,28:40].copy().view('<f4')
    assert np.isfinite(normals).all() and np.allclose(np.linalg.norm(normals,axis=1),1,atol=.002)
    active=set(rows[:,12:15][weights>.001])
    rig=arms.skeleton(model.read_bytes())
    links=humanoid()
    for side in arms.SIDES:
        for part in ('UpperArm','LowerArm','Hand')+tuple(d+'Proximal' for d in arms.DIGITS):
            assert rig[links[side+part]][0] in active,(side,part)
    with np.load(folder/'arms.npz') as data:
        points=data['xyz'][data['faces']]
        assert np.isfinite(points).all() and np.isfinite(data['uv']).all()
        assert ((points[:,:,0]>0).all(1)|(points[:,:,0]<0).all(1)).all()
        assert len(points)==meta['triangles']


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('source',nargs='?',type=Path)
    parser.add_argument('--high',action='store_true')
    parser.add_argument('--compact',action='store_true',help='Compile the independent multiplayer hand layer')
    args=parser.parse_args()
    high=args.high or args.compact
    refs=read_files(GAME,[arms.model_name(role) for role in ROLES])
    assert len(refs)==8
    (ROOT/'work').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'work') as tmp:
        folder=Path(tmp)
        if args.source:
            src=args.source.resolve()
            if src.suffix=='.npz':
                shutil.copyfile(src,folder/'mesh0.npz')
                full=src.with_name('hands-source.npz')
                if args.compact:
                    shutil.copyfile(src.with_name('atlas.tga'),folder/'atlas.tga')
                if high and full.exists():
                    shutil.copyfile(full,folder/full.name)
            else:
                blender(folder,'bake','high' if args.high else 'low','toon','hands',blend=src)
            (folder/'game').mkdir()
            shutil.copyfile(GAME/'left4dead2/gameinfo.txt',folder/'game/gameinfo.txt')
        for role in ROLES:
            ref=refs[arms.model_name(role)]
            rig=arms.skeleton(ref)
            print(role,len(rig),'bind nodes')
            if args.source:
                info=arms.compile_arms(GAME,folder,role,BIN/'studiomdl.exe',run,ref,high=high,compact=blender if args.compact else None)
                inspect(folder,info)
                print(info,flush=True)
    print('Passed all 8 first-person skeleton checks'+(' and hand mesh compilations.' if args.source else '.'))


if __name__=='__main__':
    main()
