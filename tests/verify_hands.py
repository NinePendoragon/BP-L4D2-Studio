"""Compare first-person skin poses on a local baked mesh. Does not open the game."""
import argparse
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import arms
from motion import crossings,intersects,pose
from stock import read_files


def self_crossings(points,faces):
    """Count intersecting triangle pairs, excluding neighbors sharing vertices."""
    triangles=points[faces]
    lo,hi=triangles.min(1),triangles.max(1)
    hits=0
    for start in range(0,len(faces),64):
        block=slice(start,start+64)
        test=(lo[block,0,None]<=hi[:,0])&(hi[block,0,None]>=lo[:,0])
        for k in (1,2):
            test&=(lo[block,k,None]<=hi[:,k])&(hi[block,k,None]>=lo[:,k])
        i,j=np.nonzero(test)
        i+=start
        keep=(i<j)&~(faces[i,:,None]==faces[j,None,:]).any((1,2))
        a,b=triangles[i[keep]],triangles[j[keep]]
        hits+=int((crossings(a,b)|crossings(b,a)).sum())
    return hits


def check(data,bones,side,high):
    # Carry material names in the slot array for diagnostics only.
    labels=data['material_names'][data['material_ids']]
    mesh=arms.one_side(dict(data,slots=labels),bones,side,high=high)
    names=np.char.lower(mesh['slots'])
    gloves=np.char.find(names,'_glv_')>=0
    skin=gloves if gloves.any() else np.char.find(names,'_skin_')>=0
    rings=np.char.find(np.char.lower(mesh['slots']),'_acc_fng_')>=0
    faces=mesh['faces'][skin]
    assert len(faces) and np.isfinite(mesh['xyz']).all()
    assert np.allclose(mesh['weights'].sum(1),1) and mesh['weights'].min()>=0
    assert np.allclose(np.linalg.norm(mesh['normals'][skin],axis=2),1,atol=.001)
    edges,count=np.unique(np.sort(np.vstack([faces[:,[i,(i+1)%3]] for i in range(3)])),
                          axis=0,return_counts=True)
    assert count.max()<=2
    for part in arms.DIGITS:
        for joint in arms.JOINTS:
            key=arms.humanoid()[side+part+joint]
            assert bones[key][0] in mesh['ids'][mesh['weights']>.01]
    positions=mesh['xyz'][edges]
    length=np.linalg.norm(positions[:,0]-positions[:,1],axis=1)
    print(side,'high' if high else 'standard',len(faces),'glove triangles' if gloves.any() else 'skin triangles','index borders',int((count==1).sum()),
          'edge P95',round(float(np.percentile(length,95)),3),
          'ring contacts',intersects(mesh['xyz'][mesh['faces']],rings,skin),
          'sleeve/other contacts',intersects(mesh['xyz'][mesh['faces']],~(rings|skin),skin))
    probes={'bind':{},'flex':{side+'Hand':(40,0)},'extend':{side+'Hand':(-40,0)},
            'curl':{side+d+j:(0,28) for d in arms.DIGITS[1:] for j in arms.JOINTS[:2]}}
    result={}
    for label,angles in probes.items():
        xyz=pose(bones,mesh['xyz'],mesh['ids'],mesh['weights'],angles)
        result[label]=self_crossings(xyz,faces)
    print('surface intersections',result,flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mesh',type=Path)
    parser.add_argument('game',type=Path)
    parser.add_argument('role',choices=arms.ROLES)
    args=parser.parse_args()
    name=arms.model_name(args.role)
    bones=arms.skeleton(read_files(args.game,[name])[name])
    with np.load(args.mesh) as archive:
        data=dict(archive)
    for side in arms.SIDES:
        previous=check(data,bones,side,False)
        current=check(data,bones,side,True)
        assert all(current[label]<=previous[label] for label in previous)
