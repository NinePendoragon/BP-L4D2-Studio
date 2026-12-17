"""Studio surface and auxiliary deformation data for the Source exporter."""
import numpy as np


def silhouette(xyz,faces,weights,materials,names):
    """Rebuild on the final mesh. An unmodified source hull leaks through a reduced face."""
    rigid=weights[:,names.index('Head')]>.995
    select=np.array([any(t in n.lower() for t in ('_har_', '_fac_', '_hat_')) for n in materials])
    use=faces[select & rigid[faces].all(1)]
    if not len(use):
        return None
    ids,index=np.unique(use.ravel(),return_inverse=True)
    f=index.reshape(-1,3)
    p=xyz[ids]
    # Weld directions, never the UV or skinning records. Use geometric
    # normals here because the artist's cheek lighting is not a surface normal.
    _,key=np.unique(p.round(5),axis=0,return_inverse=True)
    key=key.ravel()
    acc=np.zeros_like(p)
    a,b,c=p[f].transpose(1,0,2)
    np.add.at(acc,key[f],np.cross(b-a,c-a)[:,None,:])
    n=acc[key]
    length=np.linalg.norm(n,axis=1,keepdims=True)
    n/=np.maximum(length,1e-12)
    f=f[(length[f,0]>1e-12).all(1)]
    # Narrow facial edges. The hair and hat need a heavier silhouette,
    # but the same offset intersects recessed lips and the underside of the chin.
    skin=np.array(['_fac_' in m.lower() for m in materials])[select & rigid[faces].all(1)]
    width=np.full(len(ids),.00078,dtype=p.dtype)
    width[index.reshape(-1,3)[skin]]=.00034
    return p+n*(width[:,None]*np.ptp(xyz[:,2])),-n,f[:,::-1],weights[ids],ids


def ramp(x):
    t=np.clip(x,0.,1.)
    return t*t*(3-2*t)


def secondary(data,bones,fitted,level,plans):
    """Small, bounded client-side swings. Only the tails of authored groups move."""
    from source import humanoid
    xyz,normals,ids,w=fitted
    links=humanoid()
    src=data['xyz']
    height=np.ptp(src[:,2])
    if not level:
        for tag,parent,col,limit in [('lock','Head',2,5),('hem','Hips',3,3)]:
            eligible=data['controls'][:,col]>(.35 if col==2 else .10)
            if eligible.sum()<25:
                continue
            low,high=np.quantile(src[eligible,2],[.05,.95])
            if high-low<height*.022:
                continue
            anchor=np.median(xyz[eligible & (src[:,2]>=high)],axis=0)
            index,name,_,matrix,_=bones[links[parent]]
            world=np.diag([1.,-1.,-1.,1.])
            world[:3,3]=anchor
            local=np.linalg.inv(matrix)@world
            x=np.arctan2(local[2,1],local[2,2])
            y=np.arcsin(np.clip(-local[2,0],-1,1))
            z=np.arctan2(local[1,0],local[0,0])
            key='bp_'+tag
            bones[key]=(len(bones),key,index,world,(*local[:3,3],x,y,z))
            plans.append((key,col,limit,low,high))
    ids,w=ids.copy(),w.copy()
    for key,col,limit,low,high in plans:
        amount=data['controls'][:,col]*ramp((high-src[:,2])/(high-low))
        amount*=.62 if col==2 else .25
        # Avoid throwing away a third influence on the hips to free a slot.
        amount*=1-ramp(w[:,2]/.05)
        hit=amount>.012
        ids[hit,2]=bones[key][0]
        w[hit,2]=0
        w[hit]*=((1-amount[hit])/w[hit].sum(1))[:,None]
        w[hit,2]=amount[hit]
    return xyz,normals,ids,w


def expressions(data,xyz):
    jaw,corner=data['controls'][:,:2].T
    eyes=data['eye_vertices']
    if not len(eyes) or not np.any(jaw>.1):
        return {}
    h=np.ptp(xyz[:,2])
    center=np.median(xyz[eyes],axis=0)
    under=ramp(((center[2]-xyz[:,2])/h-.008)/.018)
    jaw=jaw*under
    corner=corner*under
    lateral=np.sign(xyz[:,0]-center[0])
    drop=h*jaw[:,None]*[0,.00055,-.0060]
    smile=h*corner[:,None]*np.column_stack([lateral*.0014,np.zeros(len(xyz)),np.full(len(xyz),.0015)])
    return {k:v for k,v in [('open',drop),('smile',smile)] if np.any(abs(v)>.002)}


def write_face(folder,reference,data,fitted,plans):
    """Keep the survivor's ordered controller table for the networked model."""
    import struct
    import re
    path=folder/'survivor.qc'
    qc=path.read_text(encoding='ascii')
    for key,col,limit,low,high in plans:
        qc+=f'''$jigglebone "{key}" {{
 is_flexible
 {{
  length 5
  tip_mass 18
  yaw_stiffness 220
  yaw_damping 12
  pitch_stiffness 240
  pitch_damping 14
  angle_constraint {limit}
 }}
}}
'''
    count,start=struct.unpack_from('<ii',reference,268)
    if not 0<=count<=96 or start<0 or start+count*20>len(reference):
        raise ValueError('表情控制器表无效')
    controllers={}
    for p in range(start,start+20*count,20):
        group,name,_,lo,hi=struct.unpack_from('<iiiff',reference,p)
        def read(offset):
            text=reference[p+offset:p+offset+96].split(b'\0')[0].decode('ascii')
            if not re.fullmatch(r'[A-Za-z0-9_]+',text):
                raise ValueError('无法读取表情控制器')
            return text
        controllers[read(name)]=(read(group),lo,hi)
    xyz,normals=fitted[:2]
    motions=expressions(data,xyz)
    rules={'open':('jaw_drop','left_mouth_drop','right_mouth_drop'),
           'smile':('left_corner_puller','right_corner_puller')}
    motions={k:v for k,v in motions.items() if set(rules[k])<=controllers.keys()}
    if motions:
        # VTA vertices are matched by position. Split normals require a row
        # per distinct corner, not a single arbitrary normal at a UV seam.
        faces=data['faces'].ravel()
        affected=np.logical_or.reduce([np.linalg.norm(v,axis=1)>.001 for v in motions.values()])
        ix=np.flatnonzero(affected[faces])
        records=np.column_stack([faces[ix],normals.reshape(-1,3)[ix].round(6)])
        ix=ix[np.unique(records,axis=0,return_index=True)[1]]
        ids=faces[ix]
        n=normals.reshape(-1,3)[ix]
        with (folder/'face.vta').open('w',encoding='ascii') as file:
            file.write('version 1\nnodes\n0 "root" -1\nend\nskeleton\n')
            for i in range(len(motions)+1):
                file.write(f'time {i}\n0 0 0 0 0 0 0\n')
            file.write('end\nvertexanimation\n')
            for i,v in enumerate([np.zeros_like(xyz),*motions.values()]):
                file.write(f'time {i}\n')
                for j,(point,normal) in enumerate(zip((xyz+v)[ids],n)):
                    file.write('%d %.6f %.6f %.6f %.6f %.6f %.6f\n'%(j,*point,*normal))
            file.write('end\n')
        spec=['$model character "model0.smd" {',' flexfile "face.vta" {','  defaultflex frame 0']
        spec.extend(f'  flex "bp_{k}" frame {i}' for i,k in enumerate(motions,1))
        spec.append(' }')
        spec.extend(f' flexcontroller {group} range {lo:g} {hi:g} "{name}"'
                    for name,(group,lo,hi) in controllers.items())
        if 'open' in motions:
            spec.append(' %bp_open = max(jaw_drop, (left_mouth_drop + right_mouth_drop) * 0.5)')
        if 'smile' in motions:
            spec.append(' %bp_smile = (left_corner_puller + right_corner_puller) * 0.5')
        spec.append('}')
        qc=qc.replace('$body character "model0.smd"','\n'.join(spec))
    path.write_text(qc,encoding='ascii')
    return motions


def clean(data):
    """Discard zero-area triangles, repair missing normals locally without changing UV seams."""
    p=data['xyz'][data['faces']]
    n=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
    length=np.linalg.norm(n,axis=1)
    keep=length>1e-12
    for key in ('faces','normals','slots','material_ids','uv'):
        data[key]=data[key][keep]
    normals=data['normals']
    valid=np.linalg.norm(normals,axis=2,keepdims=True)>1e-5
    fallback=(n[keep]/length[keep,None])[:,None,:]
    data['normals']=np.where(valid,normals,fallback)


def diffuse(t):
    """Linear light response for the half-Lambert lookup and the inspection view."""
    t=np.clip(np.asarray(t),0,1)[...,None]
    edge=ramp((t-.42)/.20)
    shadow=(.081+.31*t)*[.94,.97,1.08]
    light=(.48+.47*t)*[1.01,1.,.99]
    return shadow*(1-edge)+light*edge


def warp_tga():
    import struct
    # The shader doubles linear texture values. Replicate rows for vtex.
    samples=np.rint(diffuse(np.linspace(0,1,256))*127.5).astype('u1')
    return struct.pack('<BBB5xHHHHBB',0,0,2,0,0,256,16,24,32)+samples[:,::-1].tobytes()*16


def pad_atlas(folder):
    """Pad holes exposed by interpolated LOD UVs. Never change cutout coverage."""
    import struct
    path=folder/'atlas.tga'
    with path.open('rb') as file:
        header=file.read(18)
    size,height=struct.unpack_from('<HH',header,12)
    if size!=height or header[:3]!=b'\0\0\2' or header[16:]!=b'\x20\x08':
        raise ValueError('图集需要未压缩的 BGRA 格式')
    image=np.memmap(path,dtype='u1',mode='r+',offset=18,shape=(size,size,4))
    blank=~image.any(2)
    repaired=0
    # Probe corners, edge midpoints and interior. Scan only affected triangles.
    samples=np.array([(a,b,5-a-b) for a in range(6) for b in range(6-a)])/5
    samples=np.vstack((samples,np.full((1,3),1/3)))
    for level in range(3):
        with np.load(folder/f'mesh{level}.npz') as mesh:
            uv=mesh['uv'][mesh['slots']=='body']*size
        xy=np.clip((samples@uv).astype(int),0,size-1)
        missed=blank[xy[:,:,1],xy[:,:,0]]
        for i in np.flatnonzero(missed.any(1)):
            triangle=uv[i]
            lo=np.maximum(0,np.floor(triangle.min(0)-2).astype(int))
            hi=np.minimum(size,np.ceil(triangle.max(0)+2).astype(int))
            x,y=lo
            r,s=hi
            if (r-x)*(s-y)>size*size//32:
                continue
            missing=blank[y:s,x:r]
            valid=xy[i,~missed[i]]
            if not len(valid) or not missing.any():
                continue
            # Local extension from known opaque samples on this very triangle.
            valid=valid[image[valid[:,1],valid[:,0],3]==255]
            if not len(valid):
                continue
            v,u=np.where(missing)
            pixels=np.column_stack([u+x,v+y])
            dist=((pixels[:,None]-valid)**2).sum(2)
            pick=valid[dist.argmin(1)]
            image[v+y,u+x,:3]=image[pick[:,1],pick[:,0],:3]
            missing[v,u]=False
            repaired+=len(u)
    image.flush()
    return repaired


def outline_material(slot):
    """Let the inverted shell darken with the character in shaded areas."""
    return ('"VertexLitGeneric"\n{\n'
            ' "$halflambert" "1"\n'
            ' "$color2" "[0.55 0.55 0.55]"\n'
            f' "$basetexture" "models/bpl4d2/{slot}/ink"\n'
            '}\n')
