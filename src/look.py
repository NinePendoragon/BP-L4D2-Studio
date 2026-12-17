"""Studio surface and auxiliary deformation data for the Source exporter."""
import numpy as np


def facial_material(name):
    return any(tag in name.lower() for tag in
               ('_fac_', '_eye', '_mouth', '_brw_', '_nose_'))


def reuse_detail(near, data, include_outfit=False, *, shoulders=False):
    """Copy complete material islands so lips, eyelids and skin share one LOD."""
    def selected(names):
        return np.array([facial_material(n) or '_har_' in n.lower() or '_hat_' in n.lower()
                         or (include_outfit and '_sho_' in n.lower())
                         or (shoulders and '_bdu_' in n.lower())
                         for n in names], dtype=bool)

    if not np.array_equal(near['material_names'][:len(data['material_names'])], data['material_names']):
        raise ValueError('不同距离的材质表不一致')
    core=selected(near['material_names'])
    keep=~core[data['material_ids']]
    add=core[near['material_ids']]
    if shoulders and keep.sum()+add.sum()>.82*len(near['faces']):
        return reuse_detail(near,data,include_outfit)
    if not add.any() or not keep.any() or keep.sum()+add.sum()>=len(near['faces']):
        return data
    faces=np.vstack([data['faces'][keep],near['faces'][add]+len(data['xyz'])])
    used,idx=np.unique(faces.ravel(),return_inverse=True)
    result=dict(data,faces=idx.reshape(-1,3).astype(np.int32))
    for name in ('uv','normals','material_ids','slots'):
        result[name]=np.concatenate([data[name][keep],near[name][add]])
    for name in ('xyz','weights','controls'):
        result[name]=np.concatenate([data[name],near[name]])[used]
    eyes=[i for i,n in enumerate(data['material_names']) if '_eye_' in n.lower()]
    result['eye_vertices']=np.unique(result['faces'][np.isin(result['material_ids'],eyes)])
    return result


def silhouette(xyz,faces,weights,materials,names):
    """Rebuild on the final mesh. An unmodified source hull leaks through a reduced face."""
    rigid=weights[:,names.index('Head')]>.995
    select=np.array([any(t in n.lower() for t in ('_har_', '_fac_', '_hat_')) for n in materials])
    select &= rigid[faces].all(1)
    skin=np.array(['_fac_' in m.lower() for m in materials])
    # The recessed eye sockets and nose have their own line art. Inverting
    # these interior faces adds creases across the bridge and the eyelids.
    eyes=faces[np.array(['_eye_' in m.lower() for m in materials])]
    if len(eyes):
        eye=xyz[np.unique(eyes)]
        span=np.ptp(eye[:,0])
        center=eye.mean(0)
        x,y,z=(xyz[faces].mean(1)-center).T
        interior=(abs(x)<span*.60)&(y<span*.16)&(z>-.45*span)&(z<.46*span)
        select &= ~(skin & interior)
    use=faces[select]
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
    skin=skin[select]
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


def mouth_deltas(samples,xyz,faces,materials,eyes):
    """Transfer only matching BP facial vertices. UV splits may repeat a point."""
    if not samples or not len(eyes):
        return {}
    eye=xyz[eyes]
    span=np.ptp(eye[:,0])
    if span<1e-6:
        return {}
    region=np.array([any(k in n.lower() for k in ('_fac_','_mouth','_nose_'))
                     for n in materials],dtype=bool)
    vertices=np.unique(faces[region])
    _,y,z=((xyz-eye.mean(0))/span).T
    vertices=vertices[(z[vertices]<-.21)&(y[vertices]<.44)]
    if not len(vertices):
        return {}
    base=samples['base']
    # Blender's neutral face is pinned during near-LOD simplification.
    # Fall back to jaw weights if the native surface no longer matches.
    index={tuple(point):i for i,point in enumerate(base.round(6))}
    ids=np.array([index.get(tuple(p),-1) for p in xyz[vertices].round(6)])
    for j in np.flatnonzero(ids<0):
        distance=np.linalg.norm(base-xyz[vertices[j]],axis=1)
        if distance.min()>.00001:
            return {}
        ids[j]=distance.argmin()
    fade=ramp((-z[vertices]-.24)/.10)
    result={}
    for name in ('M_shout_03','M_smile_01'):
        delta=samples[name][ids]*fade[:,None]
        if not np.isfinite(delta).all() or np.max(abs(delta))>.5*span:
            return {}
        values=np.zeros_like(xyz)
        values[vertices]=delta
        result[name]=values
    return result


def neutral_mouth(data,outline):
    """Close the BP lip loop in bind space, before fitting any survivor rig."""
    if 'controls' not in data or 'material_names' not in data:
        return
    xyz,faces,eyes=data['xyz'],data['faces'],data['eye_vertices']
    if not len(eyes) or not len(faces):
        return
    span=np.ptp(xyz[eyes,0])
    if span<1e-6:
        return
    center=xyz[eyes].mean(0)
    x,y,z=((xyz-center)/span).T
    jaw=data['controls'][:,0]
    materials=data['material_names']
    def select(tag):
        return np.array([tag in m.lower() for m in materials])[data['material_ids']]
    skin=faces[select('_fac_')]
    if not len(skin):
        return
    # Find the open border in the face material. Mouth interiors share a
    # material with the whites of the eyes, so never shift that whole slot.
    edges=np.stack([skin.ravel(),np.roll(skin,1,axis=1).ravel()],1)
    edges,count=np.unique(np.sort(edges,axis=1),axis=0,return_counts=True)
    rim=np.unique(edges[count==1])
    rim=rim[(abs(x[rim])<.19)&(y[rim]<.02)&(z[rim]<-.42)&(z[rim]>-.7)]
    if len(rim)<10 or not np.any(jaw[rim]>.8):
        return
    mid=(x[rim].max()+x[rim].min())*.5
    width=np.ptp(x[rim])*.5
    upper=rim[jaw[rim]<.31]
    lower=rim[jaw[rim]>.75]
    if not .04<width<.18 or len(upper)<5 or len(lower)<3:
        return
    gap=np.median(z[upper])-np.median(z[lower])
    if not .004<gap<.06:
        return
    t=(x-mid)/width
    height=np.median(z[rim])
    local=np.zeros(len(x),bool)
    local[skin]=True
    local[faces[select('_mouth')]]=True
    # Meet along a shallow curve. Keep a small separation so opposite
    # flex vertices remain distinct after StudioMDL quantisation.
    # The saved part identifies the lip profile, independently of outfit,
    # survivor and roster order. Width and placement come from this mesh.
    part=str(data.get('mouth_mesh',''))
    radius=np.minimum(abs(t),1.)
    if part=='SK_CH_F100_mou_01_101':
        # A shallow centre with a slight lift and taper at each corner.
        curve=.006+.005*radius**2-.002*ramp((radius-.89)/.11)
    elif part=='SK_CH_F100_mou_01_502':
        curve=.015-.011*radius+.002*ramp((radius-.82)/.18)
    elif part=='SK_CH_F100_mou_01_001':
        curve=.009-.004*ramp(radius/.55)+.001*radius
    else:
        curve=.003*(1-radius**2)
    line=height+curve
    dz=z-line
    strength=local*ramp((1.36-abs(t))/.34)*ramp((.095-abs(dz))/.064)*ramp((.055-y)/.08)
    native=all(key in data for key in ('M_shout_03','M_smile_01'))
    if native:
        # Native targets are absolute in the pre-closure bind frame. Rebase
        # both of them, including teeth, tongue and the inverted lip shell.
        targets={key:xyz+data[key] for key in ('M_shout_03','M_smile_01')}
    xyz[:,2]-=span*strength*np.clip((.96 if outline else 1.)*dz,-.034,.034)
    # Fade stray jaw weights out before the cheek and chin folds.
    jaw[local]*=ramp((.154-abs(x[local]-mid))/.045)
    if native:
        data['mouth_motion']={key:target-xyz for key,target in targets.items()}
    if not outline:
        return
    nearby=local&(abs(dz)<.024)&(abs(t)<1.3)
    if not nearby.any():
        return
    # Replace only the inward-facing shell around the lips. Its folds
    # protrude through the cheeks in three-quarter views.
    ink=data['slots']=='ink'
    X,Y,Z=[v[faces].mean(1) for v in (x,y,z)]
    skip=ink&(abs(X)<.28)&(Y<.05)&(Z<-.39)&(Z>-.73)
    if native:
        # Keep the lip contour for open vowels but discard the lower
        # folds that turn inside out beneath the chin.
        lips=skip&(abs(X-mid)<width*1.16)&(abs(Z-height)<.041)
        skip &= ~lips
        inner=np.unique(faces[lips])
        xyz[inner,2]-=span*.96*dz[inner]
        for key,target in targets.items():
            data['mouth_motion'][key][inner]=target[inner]-xyz[inner]
    for key in ('faces','uv','normals','material_ids','slots'):
        data[key]=data[key][~skip]
    upper=upper[np.argsort(x[upper])]
    u=t[upper]
    thickness=.0047*(1-.83*u**6)
    # Trace a tapered crease just in front of the lip. Both sides follow
    # the upper rim so the line cannot stretch across an open mouth.
    depth=np.array([np.min(y[nearby]+.95*abs(x[nearby]-q)) for q in x[upper]])-.003
    row=np.column_stack([x[upper],depth,line[upper]])
    rows=np.vstack([row,row])
    rows[:,2]+=np.r_[-thickness,thickness]
    ids=np.tile(upper,2)
    k=np.arange(len(upper)-1)
    a=np.column_stack([k,k+1,k+len(upper)])
    b=np.column_stack([k+1,k+1+len(upper),k+len(upper)])
    tris=np.vstack([a,b])
    if 'BP_ink' not in materials:
        data['material_names']=np.append(data['material_names'],'BP_ink')
    material=np.flatnonzero(data['material_names']=='BP_ink')[0]
    extra=dict(faces=tris+len(xyz),xyz=rows*span+center,
               uv=([.875,.5]+rows[:,[0,2]]*.18)[tris],
               normals=np.tile([0.,-1.,0.],(len(tris),3,1)),
               slots=np.full(len(tris),'ink'),material_ids=np.full(len(tris),material),
               weights=data['weights'][ids],controls=data['controls'][ids])
    if native:
        for key,target in targets.items():
            # Fold the neutral crease into the upper lip as the original
            # contour opens. It must never bridge the teeth.
            end=target[ids].copy()
            end[:,1]+=.004*span
            end[:,2]+=span*np.r_[-thickness,thickness]*.2
            delta=np.concatenate([data['mouth_motion'][key],end-extra['xyz']])
            data['mouth_motion'][key]=delta
    for key,value in extra.items():
        data[key]=np.concatenate([data[key],value.astype(data[key].dtype)])


def expressions(data,xyz,frame=None):
    if 'mouth_motion' in data:
        if frame is None:
            src=data['xyz'][data['eye_vertices']]
            dst=xyz[data['eye_vertices']]
            frame=np.linalg.lstsq(src-src.mean(0),dst-dst.mean(0),rcond=None)[0]
        return {name:data['mouth_motion'][key]@frame for name,key in
                [('open','M_shout_03'),('smile','M_smile_01')]}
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


def write_face(folder,reference,data,fitted,plans,frame=None):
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
    motions=expressions(data,xyz,frame)
    rules={'open':('jaw_drop','left_mouth_drop','right_mouth_drop'),
           'smile':('left_corner_puller','right_corner_puller')}
    motions={k:v for k,v in motions.items() if set(rules[k])<=controllers.keys()}
    if motions:
        # VTA vertices are matched by position. Split normals require a row
        # per distinct corner, not a single arbitrary normal at a UV seam.
        faces=data['faces'].ravel()
        affected=np.logical_or.reduce([np.linalg.norm(v,axis=1)>.001 for v in motions.values()])
        # Anchor stationary neighbours as well. StudioMDL finds VTA matches
        # by proximity and otherwise pulls nearby lip and chin vertices along.
        active=xyz[affected]
        nearby=((xyz>=active.min(0)-.5)&(xyz<=active.max(0)+.5)).all(1)
        ix=np.flatnonzero(nearby[faces])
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
        # The SMD is the authoritative neutral shape. A sparse defaultflex
        # would snap unrelated vertices to the nearest VTA reference point.
        spec=['$model character "model0.smd" {',' flexfile "face.vta" {']
        spec.extend(f'  flex "bp_{k}" frame {i}' for i,k in enumerate(motions,1))
        spec.append(' }')
        spec.extend(f' flexcontroller {group} range {lo:g} {hi:g} "{name}"'
                    for name,(group,lo,hi) in controllers.items())
        if 'open' in motions:
            spec.append(' %bp_open = max(jaw_drop, (left_mouth_drop + right_mouth_drop) * 0.5)')
        if 'smile' in motions:
            rule='(left_corner_puller + right_corner_puller) * 0.5'
            if 'mouth_motion' in data and 'open' in motions:
                # Two absolute shapes share vertices. Keep their sum at one
                # or less even when the game requests both at full strength.
                rule=f'min({rule}, 1 - %bp_open)'
            spec.append(' %bp_smile = '+rule)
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


def ink_pixels():
    # The shell samples the middle of the unmipped swatch. Reserve its
    # right quarter for a warmer, softer lip crease in the same draw call.
    return (bytes((72,47,61))*12+bytes((107,101,151))*4)*16


def outline_material(slot):
    """Let the inverted shell darken with the character in shaded areas."""
    return ('"VertexLitGeneric"\n{\n'
            ' "$halflambert" "1"\n'
            ' "$color2" "[0.55 0.55 0.55]"\n'
            f' "$basetexture" "models/bpl4d2/{slot}/ink"\n'
            '}\n')
