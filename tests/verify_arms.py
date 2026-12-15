"""Compare local first-person rigs and optionally compile a supplied character for all eight slots."""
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
    start=struct.unpack_from('<i',vvd,56)[0]
    rows=np.frombuffer(vvd,dtype=np.uint8,offset=start,count=count*48).reshape(-1,48)
    weights=rows[:,:12].copy().view('<f4')
    assert np.allclose(weights.sum(1),1,atol=.0001) and (weights>=0).all()
    assert rows[:,15].min()>=1 and rows[:,15].max()<=3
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
    refs=read_files(GAME,[arms.model_name(role) for role in ROLES])
    assert len(refs)==8
    (ROOT/'work').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'work') as tmp:
        folder=Path(tmp)
        if len(sys.argv)>1:
            src=Path(sys.argv[1]).resolve()
            if src.suffix=='.npz':
                shutil.copyfile(src,folder/'mesh0.npz')
            else:
                blender(folder,'bake','low','toon',blend=src)
            (folder/'game').mkdir()
            shutil.copyfile(GAME/'left4dead2/gameinfo.txt',folder/'game/gameinfo.txt')
        for role in ROLES:
            ref=refs[arms.model_name(role)]
            rig=arms.skeleton(ref)
            print(role,len(rig),'bind nodes')
            if len(sys.argv)>1:
                info=arms.compile_arms(GAME,folder,role,BIN/'studiomdl.exe',run,ref)
                inspect(folder,info)
                print(info,flush=True)
    print('Passed all 8 first-person skeleton checks'+(' and hand mesh compilations.' if len(sys.argv)>1 else '.'))


if __name__=='__main__':
    main()
