"""Fit the user's hands and sleeves to the installed survivor's first-person bind pose."""
from pathlib import Path
import re
import shutil
import struct

import numpy as np

from source import ROLES, humanoid, rotation, write_mesh
from stock import read_files

SIDES=('Left','Right')
DIGITS=('Thumb','Index','Middle','Ring','Little')
JOINTS=('Proximal','Intermediate','Distal')
PARTS=('UpperArm','LowerArm','Hand')+tuple(d+j for d in DIGITS for j in JOINTS)


def model_name(role):
    stem=role.lower() if role in ('Bill','Louis','Francis','Zoey') else ROLES[role]+'_new'
    return 'models/weapons/arms/v_arms_'+stem+'.mdl'


def skeleton(mdl):
    if mdl[:4]!=b'IDST' or len(mdl)<164:
        raise ValueError('手臂模型头无效')
    count,offset=struct.unpack_from('<ii',mdl,156)
    if not 36<=count<=256 or offset<164 or offset+count*216>len(mdl):
        raise ValueError('手臂骨架数据无效')
    bones={}
    links=humanoid()
    required={links[s+p] for s in SIDES for p in PARTS}
    rows=[]
    for i in range(count):
        o=offset+i*216
        rel,parent=struct.unpack_from('<ii',mdl,o)
        pos=o+rel
        label=mdl[pos:mdl.index(0,pos)].decode('ascii')
        if parent>=i or parent < -1 or not re.fullmatch(r'[\w. -]+',label):
            raise ValueError('手臂骨架层级无效')
        inv=np.eye(4)
        inv[:3]=np.array(struct.unpack_from('<12f',mdl,o+96)).reshape(3,4)
        rows.append((label,parent,inv))
    # Keep only the hand and arm chains and the ancestors needed to pose them.
    used=set()
    for i,(label,_,_) in enumerate(rows):
        if label.lower() in required:
            while i!=-1 and i not in used:
                used.add(i)
                i=rows[i][1]
    for i in sorted(used):
        label,parent,inv=rows[i]
        frame=np.linalg.inv(inv)
        local=rows[parent][2]@frame if parent>=0 else frame
        # Convert the rigid pose to SMD's XYZ Euler angles.
        c=np.hypot(local[0,0],local[1,0])
        y=np.arctan2(-local[2,0],c)
        if c>1e-6:
            x=np.arctan2(local[2,1],local[2,2])
            z=np.arctan2(local[1,0],local[0,0])
        else:
            x=np.arctan2(-local[1,2],local[1,1])
            z=0.
        p=bones[rows[parent][0].lower()][0] if parent>=0 else -1
        bones[label.lower()]=(len(bones),label,p,frame,(*local[:3,3],x,y,z))
    if not required.issubset(bones):
        raise ValueError('本机手臂骨架缺少手指或手腕')
    return bones


def unit(a):
    return a/max(np.linalg.norm(a),1e-9)


def close_wrist(data,keep,src):
    """Unify nearly coincident boundary pairs left by the original wrist split."""
    faces=data['faces'][keep].copy()
    if 'material_ids' not in data:
        return faces
    skin=np.array(['_skin_' in name.lower() and '_bdu_' in name.lower()
                   for name in data['material_names']])[data['material_ids'][keep]]
    tris=faces[skin]
    edges=np.concatenate([tris[:,[0,1]],tris[:,[1,2]],tris[:,[2,0]]])
    edges,counts=np.unique(np.sort(edges,axis=1),axis=0,return_counts=True)
    border=np.unique(edges[counts==1])
    points=data['xyz']
    length=np.linalg.norm(src['Hand']-src['LowerArm'])
    ring=border[np.linalg.norm(points[border]-src['Hand'],axis=1)<.22*length]
    remap=np.arange(len(points))
    for j,i in enumerate(ring):
        near=ring[:j][np.linalg.norm(points[ring[:j]]-points[i],axis=1)<length*.001]
        if len(near)!=1:
            continue
        target=remap[near[0]]
        if target in faces[(faces==i).any(1)]:
            continue
        remap[i]=target
    return remap[faces]


def one_side(data,bones,side):
    names=list(data['names'])
    labels=[side+p for p in PARTS]
    links=humanoid()
    w=data['weights'][:,[names.index(n) for n in labels]]
    orig=data['xyz']
    faces=data['faces']
    # Cut inside the upper arm, away from collar, hair and torso vertices.
    src={p:data['joints'][names.index(side+p)] for p in PARTS}
    dst={p:bones[links[side+p]][3][:3,3] for p in PARTS}
    axis=src['LowerArm']-src['UpperArm']
    along=(orig-src['UpperArm'])@unit(axis)
    mask=(w.sum(1)>.56)&(along>.22*np.linalg.norm(axis))
    keep=mask[faces].all(axis=1)
    indices,remap=np.unique(close_wrist(data,keep,src).ravel(),return_inverse=True)
    if not len(indices):
        raise ValueError('无法分离左右手臂')
    faces=remap.reshape(-1,3)
    points=orig[indices]
    w=w[indices].copy()
    w/=w.sum(1,keepdims=True)
    if any(w[:,i].max()<.1 for i in (1,2,3,6,9,12,15)):
        raise ValueError('手掌或手指权重缺失')
    # Long kimono-style panels can extend past the outstretched fingertips.
    # Gather only the low drape toward the forearm before transferring the pose.
    # Work in the Studio T-pose so mirrored sleeves share the same constraints.
    length=np.linalg.norm(src['LowerArm']-src['Hand'])
    drop=(src['Hand'][2]-points[:,2])/length
    drape=np.clip((drop-.19)/.34,0,1)
    drape=drape*drape*(3-2*drape)
    forward=unit(src['Hand']-src['LowerArm'])
    extent=(points-src['Hand'])@forward
    gather=np.maximum(0,extent+.14*length)*.77+.08*length
    points-=forward*(drape*gather)[:,None]
    points[:,2]+=np.maximum(0,drop-.21)*length*.86
    transfer=w[:,2]*drape
    w[:,1]+=transfer
    w[:,2]-=transfer
    xyz=np.zeros_like(points)
    rotations=np.zeros((len(points),3,3))

    def transform(part,rot,scale,stretch=None):
        weights=w[:,PARTS.index(part),None]
        delta=points-src[part]
        moved=delta*scale
        if stretch is not None:
            a,b=stretch
            moved+=(delta@unit(a))[:,None]*unit(a)*(np.linalg.norm(b)/np.linalg.norm(a)-scale)
        xyz[:]+=weights*(dst[part]+moved@rot.T)
        rotations[:]+=weights[:,:,None]*rot

    # Fit the palm to the four knuckles. A rigid, uniform scale preserves rings.
    roots=[d+'Proximal' for d in DIGITS[1:]]
    a=np.array([src[p]-src['Hand'] for p in roots])
    b=np.array([dst[p]-dst['Hand'] for p in roots])
    u,_,v=np.linalg.svd(a.T@b)
    palm=(u@np.diag([1,1,np.sign(np.linalg.det(u@v))])@v).T
    scale=np.linalg.norm(b)/np.linalg.norm(a)
    transform('Hand',palm,scale)
    for digit in DIGITS:
        for i,joint in enumerate(JOINTS):
            part=digit+joint
            if i<2:
                end=digit+JOINTS[i+1]
                a,b=src[end]-src[part],dst[end]-dst[part]
                rot=rotation(palm@a,b)@palm
                transform(part,rot,scale,(a,b))
            else:
                transform(part,rot,scale)
    for part,end in [('UpperArm','LowerArm'),('LowerArm','Hand')]:
        a,b=src[end]-src[part],dst[end]-dst[part]
        transform(part,rotation(a,b),scale*.91,(a,b))

    # Bound hanging sleeves in first person while leaving fingers untouched.
    axis=unit(dst['Hand']-dst['LowerArm'])
    delta=xyz-dst['LowerArm']
    lateral=delta-(delta@axis)[:,None]*axis
    radius=np.linalg.norm(lateral,axis=1,keepdims=True)
    excess=np.maximum(0.,radius-3.15)
    compression=excess-1.45*np.tanh(excess/1.45)
    xyz-=lateral*compression/np.maximum(radius,1e-8)
    normals=np.einsum('...ij,...j->...i',rotations[faces],data['normals'][keep])
    normals/=np.maximum(1e-9,np.linalg.norm(normals,axis=2,keepdims=True))
    order=np.argsort(-w,axis=1)[:,:3]
    weights=np.take_along_axis(w,order,axis=1)
    weights[weights<.001]=0
    weights/=weights.sum(axis=1,keepdims=True)
    ids=np.array([bones[links[n]][0] for n in labels])[order]
    if not np.isfinite(xyz).all() or not np.isfinite(normals).all():
        raise ValueError('手臂坐标异常')
    return dict(xyz=xyz,normals=normals,faces=faces,ids=ids,weights=weights,
                uv=data['uv'][keep],slots=data['slots'][keep])


def fit(data,bones):
    left,right=[one_side(data,bones,s) for s in SIDES]
    right['faces']+=len(left['xyz'])
    return {k:np.concatenate([left[k],right[k]]) for k in left}


def compile_arms(game,folder,role,compiler,run,reference=None):
    name=model_name(role)
    bones=skeleton(reference if reference is not None else read_files(game,[name])[name])
    with np.load(folder/'mesh0.npz') as data:
        mesh=fit(dict(data),bones)
    kinds=write_mesh(folder/'arms.smd',mesh,bones,mesh['xyz'],mesh['normals'],mesh['ids'],mesh['weights'])
    qc=[f'$modelname "{name[7:]}"',f'$cdmaterials "models/bpl4d2/{ROLES[role]}"',
        '$body arms "arms.smd"','$sequence idle "arms.smd" fps 1',
        *[f'$bonemerge "{row[1]}"' for row in bones.values()]]
    (folder/'arms.qc').write_text('\n'.join(qc)+'\n',encoding='ascii')
    run(folder,[compiler,'-game',folder/'game','-nop4','arms.qc'],'arms-compile')
    mdl=folder/'game'/name
    compiled=skeleton(mdl.read_bytes())
    error=max(np.abs(compiled[n][3]-bones[n][3]).max() for n in bones)
    if not np.isfinite(error) or error>.002:
        raise ValueError(f'第一人称骨架与原版偏差过大 {error:.5f}')
    vvd=mdl.with_suffix('.vvd').read_bytes()
    vtx=mdl.with_suffix('.dx90.vtx').read_bytes()
    if vvd[:4]!=b'IDSV' or not (mdl.read_bytes()[8:12]==vvd[8:12]==vtx[16:20]):
        raise ValueError('手臂网格校验失败')
    np.savez(folder/'arms.npz',**{k:mesh[k] for k in ('xyz','faces','slots','uv')})
    return dict(path=name,bones=len(compiled),triangles=len(mesh['faces']),materials=kinds,
                vertices=struct.unpack_from('<I',vvd,16)[0],max_bind_error=float(error))


def include(folder,addon,info):
    path=Path(info['path'])
    (addon/path.parent).mkdir(parents=True,exist_ok=True)
    for suffix in ('.mdl','.vvd','.dx90.vtx'):
        item=path.with_suffix(suffix)
        shutil.copyfile(folder/'game'/item,addon/item)
