"""Check deployed template variants and the numbering convention for automatic voice selection."""
from pathlib import Path
import sys
import os
import tempfile
import struct
import json
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from source import prepare,ROLES,humanoid
from audio import voice_code


def inspect(role,bones,folder):
    stem='survivor_'+ROLES[role]
    mdl=(folder/(stem+'.mdl')).read_bytes()
    vvd=(folder/(stem+'.vvd')).read_bytes()
    vtx=(folder/(stem+'.dx90.vtx')).read_bytes()
    phy=(folder/(stem+'.phy')).read_bytes()
    assert mdl[8:12]==vvd[8:12]==vtx[16:20]==phy[12:16]
    assert struct.unpack_from('<i',vvd,12)[0]==3
    count,pos=struct.unpack_from('<ii',mdl,156)
    targets=set(humanoid().values())
    error=[]
    for j in range(count):
        p=pos+216*j
        start=p+struct.unpack_from('<i',mdl,p)[0]
        name=mdl[start:mdl.index(b'\0',start)].decode('ascii').lower()
        if name not in targets:continue
        inv=np.eye(4)
        inv[:3]=np.array(struct.unpack_from('<12f',mdl,p+96)).reshape(3,4)
        error.append(np.linalg.norm(np.linalg.inv(inv)[:3,3]-bones[name][3][:3,3]))
        targets.remove(name)
    assert not targets and max(error)<.002,(role,targets,max(error))
    verts=struct.unpack_from('<3i',vvd,16)
    assert 65536>verts[0]>verts[1]>verts[2]>0
    start=struct.unpack_from('<i',vvd,56)[0]
    rows=np.frombuffer(vvd,dtype=np.uint8,offset=start,count=verts[0]*48).reshape(-1,48)
    assert rows[:,15].min()>=1 and rows[:,15].max()<=3
    assert np.allclose(rows[:,:12].copy().view('<f4').sum(axis=1),1,atol=1e-4)
    return dict(role=role,bones=count,vertices=verts,max_joint_error=float(max(error)))


def main():
    kit=Path(os.environ['L4D2_ROOT'])/'sdk_content/Starter_Kits.zip'
    for gender,code in enumerate("MF"):
        for i in range(6):
            assert voice_code(dict(gender=gender,voice_id=i),'auto')==f'AV{code}0{i+1}'
    reports=[]
    (ROOT/"work").mkdir(exist_ok=True)
    for role in ROLES:
        with tempfile.TemporaryDirectory(dir=ROOT/'work') as d:
            p=Path(d)
            bones=prepare(kit,role,p)
            assert not set(humanoid().values())-set(bones)
            folder=ROOT/'work'/role/'game/models/survivors'
            if folder.is_dir():
                reports.append(inspect(role,bones,folder))
    print(json.dumps(reports,indent=2))
    print('Passed 12 voice mappings, 8 SDK templates,',len(reports),'compiled rig checks')

if __name__=='__main__':
    main()
