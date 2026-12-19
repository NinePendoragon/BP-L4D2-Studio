"""Prepare a neutral Studio mesh and one shared, unlit colour/coverage atlas in Blender."""
import json
import struct
import zlib
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blend_input as character
from palette import shade, protect_highlights


def array(items, key, width, dtype=np.float32):
    data = np.empty(len(items)*width, dtype=dtype)
    items.foreach_get(key, data)
    return data.reshape(-1, width)


def fill_small_islands(mesh,uv_layer,kinds,pixels,size):
    """Pad subpixel opaque islands missed by the bake, using their own material."""
    from mathutils.kdtree import KDTree
    tex=pixels.reshape(size,size,4)
    loops=array(mesh.loop_triangles,'loops',3,np.int32)
    texels=array(mesh.uv_layers[uv_layer].uv,'vector',2)[loops]*size
    coords=np.clip(texels.mean(axis=1).astype(int),0,size-1)
    pos=array(mesh.vertices,'co',3)[array(mesh.loop_triangles,'vertices',3,np.int32)].mean(axis=1)
    slots=np.array([t.material_index for t in mesh.loop_triangles])
    alpha=tex[coords[:,1],coords[:,0],3]
    small=np.ptp(texels,axis=1).max(axis=1)<9
    total=0
    for slot,mat in enumerate(mesh.materials):
        if kinds.get(mat)!='body':
            continue
        missing=np.flatnonzero((slots==slot)&(alpha==0)&small)
        valid=np.flatnonzero((slots==slot)&(alpha>.99))
        if not len(missing) or not len(valid):
            continue
        tree=KDTree(len(valid))
        for i in valid:
            tree.insert(pos[i],int(i))
        tree.balance()
        for i in missing:
            _,j,_=tree.find(pos[i])
            x,y=coords[j]
            color=tex[y,x]
            for u,v in np.vstack([coords[i],texels[i].astype(int)]):
                patch=tex[max(0,v-2):v+3,max(0,u-2):u+3]
                blank=(patch==0).all(axis=2)
                patch[blank]=color
                total+=int(blank.sum())
    print("Padded missed opaque texels",total,flush=True)


def atlas(obj, size, dest, style):
    mesh = obj.data
    original = next(u.name for u in mesh.uv_layers if u.active_render)
    name = mesh.uv_layers.new(name="SourceUV").name
    mesh.uv_layers.active = mesh.uv_layers[name]
    character.select(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(island_margin=0)
    character.pack_atlas(mesh, original, name, size, detail=size>=2048)
    bpy.ops.object.mode_set(mode="OBJECT")
    mesh.calc_loop_triangles()
    # Keep shared UV edges intact. Per-triangle face charts can put Source
    # above its combined LOD vertex limit on a single survivor mesh.
    mesh.uv_layers[original].active_render = True
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 1
    image = bpy.data.images.new("SourceColor", size, size, alpha=True)
    image.alpha_mode = "CHANNEL_PACKED"
    mask = bpy.data.images.new("SourceAlpha", size, size, is_data=True)
    surfaces = []
    shaded = {}
    kinds = {}
    for mat in set(mesh.materials):
        if not mat:
            continue
        mat.use_nodes = True
        tree = mat.node_tree
        nodes = tree.nodes
        uv = nodes.new("ShaderNodeUVMap")
        uv.uv_map = original
        shader = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
        out = tree.get_output_node("CYCLES") or nodes.new("ShaderNodeOutputMaterial")
        emit = nodes.new("ShaderNodeEmission")
        tree.links.new(emit.outputs[0], out.inputs["Surface"])
        color = emit.inputs[0]
        color.default_value = mat.diffuse_color if shader else (.035,.016,.022,1)
        palette = hair = None
        alpha, opacity = None, 1
        for node in list(nodes):
            if node.type == "TEX_IMAGE" and not node.inputs["Vector"].is_linked:
                tree.links.new(uv.outputs[0], node.inputs["Vector"])
            if node.type == "TEX_COORD":
                for link in list(node.outputs["UV"].links):
                    tree.links.new(uv.outputs[0], link.to_socket)
        if shader:
            source = shader.inputs["Base Color"]
            palette = nodes.get("BP lit and shadow palettes")
            if palette and source.is_linked and source.links[0].from_node == palette:
                source = palette.inputs[2]
            hair = next((n for n in nodes if n.label == "Hair palette under scene lighting"), None)
            if hair and hair.inputs[0].is_linked:
                source = hair.inputs[0].links[0].from_node.inputs[2]
            color.default_value = source.default_value
            if source.is_linked:
                tree.links.new(source.links[0].from_socket, color)
            a = shader.inputs["Alpha"]
            opacity = a.default_value
            if a.is_linked:
                alpha = a.links[0].from_socket
        for node in nodes:
            if node.label == "Filtered eyelash coverage":
                alpha = node.outputs["Color"]
            if node.label == "BP dye" and any(n.label == "BP iris diffuse" for n in nodes):
                tree.links.new(node.outputs["Color"], color)
        if style == "toon":
            category=shade(mat, color, palette, hair)
            shaded[category]=shaded.get(category,0)+1
        kind = "cutout" if alpha else ("glass" if opacity < .99 else "body")
        kinds[mat] = kind
        target = nodes.new("ShaderNodeTexImage")
        target.image = image
        nodes.active = target
        label=mat.name.lower()
        surfaces.append((tree,color,alpha,opacity,target,'_skin_' in label,hair is not None))
    def bake():
        if "FINISHED" not in bpy.ops.object.bake(type="EMIT", uv_layer=name, margin=4, use_clear=True):
            raise RuntimeError("贴图烘焙失败")
    bake()
    pixels = np.empty(size*size*4, np.float32)
    image.pixels.foreach_get(pixels)
    for tree,color,alpha,opacity,target,skin,hair in surfaces:
        target.image = mask
        for link in list(color.links):
            tree.links.remove(link)
        # Use two spare bake channels to mark skin and hair. Red is still
        # the original coverage channel. No extra texture at run time.
        color.default_value=(opacity,float(skin),float(hair),1)
        if alpha:
            split=tree.nodes.new("ShaderNodeSeparateColor")
            pack=tree.nodes.new("ShaderNodeCombineColor")
            tree.links.new(alpha,split.inputs[0])
            tree.links.new(split.outputs[0],pack.inputs[0])
            pack.inputs[1].default_value=float(skin)
            pack.inputs[2].default_value=float(hair)
            tree.links.new(pack.outputs[0],color)
    bake()
    values = np.empty_like(pixels)
    mask.pixels.foreach_get(values)
    pixels[3::4] = values[::4]
    if not np.isfinite(pixels).all() or np.max(pixels[::4]) < .01:
        raise ValueError("图集为空或含异常颜色")
    fill_small_islands(mesh,name,kinds,pixels,size)
    if style=='toon':
        # Keep a separate, temporary unattenuated source for HUD portraits.
        image.pixels.foreach_set(pixels)
        image.update()
        image.file_format="TARGA_RAW"
        image.filepath_raw=str(dest/'portrait-source.tga')
        image.save()
        protect_highlights(pixels,values)
    image.pixels.foreach_set(pixels)
    image.update()
    image.filepath_raw = str(dest / "atlas.tga")
    image.file_format = "TARGA_RAW"
    image.save()
    mesh.uv_layers[name].active_render = True
    mesh.uv_layers.active = mesh.uv_layers[name]
    return [kinds.get(m,"body") for m in mesh.materials],shaded


def skin_regions(mesh):
    return {i for i,m in enumerate(mesh.materials) if m and '_skin_' in m.name.lower()
            and any(tag in m.name.lower() for tag in ('_fac_','_bdu_'))}


def stitch_skin(mesh,regions):
    """Join coincident skin splits before simplification, keeping UVs on loops."""
    import bmesh
    bm=bmesh.new()
    try:
        bm.from_mesh(mesh)
        before=len(bm.verts)
        groups={i:set() for i in regions}
        for face in bm.faces:
            if face.material_index in regions:
                groups[face.material_index].update(face.verts)
        # Leg surfaces have duplicated vertices along texture charts. Collapsing
        # each chart separately opens holes at the knee in the lower LODs.
        # Keep the UVs on loops and join skin to hosiery at coincident edges.
        for face in bm.faces:
            mat=mesh.materials[face.material_index]
            name=mat.name.lower() if mat else ''
            if '_bdl_' in name or '_sho_' in name:
                key=-1 if '_bdl_' in name and ('_skin_' in name or '_socks' in name) else face.material_index
                groups.setdefault(key,set()).update(face.verts)
        for verts in groups.values():
            if verts:
                bmesh.ops.remove_doubles(bm,verts=sorted((v for v in verts if v.is_valid),key=lambda v:v.index),dist=1e-5)
        bm.to_mesh(mesh)
        mesh.update()
        return before-len(bm.verts)
    finally:
        bm.free()


def restore_normals(mesh,original,regions,normals):
    """Project custom split normals from the undecimated surface in the same material."""
    from mathutils.bvhtree import BVHTree
    original.calc_loop_triangles()
    src=array(original.vertices,'co',3).astype(float)
    dst=array(mesh.vertices,'co',3).astype(float)
    src_faces=array(original.loop_triangles,'vertices',3,np.int32)
    src_loops=array(original.loop_triangles,'loops',3,np.int32)
    src_slots=np.array([t.material_index for t in original.loop_triangles])
    src_normals=array(original.corner_normals,'vector',3)
    attr=original.attributes.get('bp_face_normal')
    if attr and attr.domain=='POINT' and attr.data_type=='FLOAT_VECTOR':
        custom=array(attr.data,'vector',3)[array(original.loops,'vertex_index',1,np.int32).ravel()]
        valid=np.linalg.norm(custom,axis=1)>.5
        src_normals[valid]=custom[valid]
    dst_slots=np.array([t.material_index for t in mesh.loop_triangles])
    dst_faces=array(mesh.loop_triangles,'vertices',3,np.int32)
    dst_loops=array(mesh.loop_triangles,'loops',3,np.int32)
    for mat in sorted(regions):
        source=np.flatnonzero(src_slots==mat)
        target=np.flatnonzero(dst_slots==mat)
        if not len(source) or not len(target):
            continue
        tree=BVHTree.FromPolygons(src,src_faces[source],all_triangles=True)
        ids,remap=np.unique(dst_faces[target].ravel(),return_inverse=True)
        nearest=[tree.find_nearest(dst[i]) for i in ids]
        if any(hit[0] is None for hit in nearest):
            continue
        indices=source[[hit[2] for hit in nearest]]
        a,b,c=src[src_faces[indices]].transpose(1,0,2)
        delta=np.array([hit[0] for hit in nearest])-a
        axis=np.cross(b-a,c-a)
        area=np.maximum((axis*axis).sum(1),1e-30)
        u=(np.cross(delta,c-a)*axis).sum(1)/area
        v=(np.cross(b-a,delta)*axis).sum(1)/area
        interp=np.stack([1-u-v,u,v],axis=1).clip(0,1)
        values=np.einsum('ij,ijk->ik',interp,src_normals[src_loops[indices]])
        lengths=np.linalg.norm(values,axis=1,keepdims=True)
        values/=np.maximum(lengths,1e-8)
        loops=dst_loops[target].ravel()
        valid=(lengths[:,0]>.1)[remap]
        if '_fac_' not in original.materials[mat].name.lower():
            # Never borrow a back-facing normal from the opposite side of a thin card.
            valid&=(normals[loops]*values[remap]).sum(1)>.35
        normals[loops[valid]]=values[remap[valid]]
    return normals


def bone_weights(tmp,rig):
    mesh=tmp.data
    bones = rig.data.bones
    names = list(character.human_names().values())
    mapping = {}
    for group in tmp.vertex_groups:
        bone = bones.get(group.name)
        while bone and bone.name not in names:
            bone = bone.parent
        mapping[group.index] = names.index(bone.name if bone else "Hips")
    weights = np.zeros((len(mesh.vertices),len(names)),np.float32)
    for v in mesh.vertices:
        for ref in v.groups:
            weights[v.index, mapping[ref.group]] += ref.weight
    weights/=np.maximum(weights.sum(1,keepdims=True),1e-8)
    return names,weights


def head_ink(obj,rig):
    # Use the native head outline as an opt-in, then rebuild on the actual LOD.
    mesh=obj.data
    flag=mesh.attributes.get('bp_native_outline')
    if not flag:
        return None
    names,w=bone_weights(obj,rig)
    mesh.calc_loop_triangles()
    faces=array(mesh.loop_triangles,'vertices',3,np.int32)
    enabled=np.empty(len(mesh.polygons),bool)
    flag.data.foreach_get('value',enabled)
    active=enabled[array(mesh.loop_triangles,'polygon_index',1,np.int32).ravel()]
    rigid=w[:,names.index('Head')]>.9999
    faces=faces[active & rigid[faces].all(1)]
    if not len(faces):
        return None
    return True


def detail_group(tmp, pin_face=False):
    from look import facial_material
    # In the collapse modifier low weights increase edge cost. A zero pins
    # both ends. Lock the facial islands that are shared by the other LODs.
    group=tmp.vertex_groups.new(name="BP reduction")
    sets=[set() for _ in tmp.data.materials]
    for polygon in tmp.data.polygons:
        sets[polygon.material_index].update(polygon.vertices)
    for slot,mat in enumerate(tmp.data.materials):
        name=mat.name.lower() if mat else ''
        weight=(.015 if any(t in name for t in ('_eye','_brw_','_nose_','_mouth'))
                else .10 if '_fac_' in name else .68 if '_har_' in name
                else .80 if '_glv_' in name else 1.)
        if pin_face and facial_material(name):
            weight=0.
        ids=sets[slot]
        if ids:
            group.add(sorted(ids),weight,'REPLACE')
    return group


def native_mouth(obj,scene):
    """Sample the embedded inverse binds using cached BP Studio mouth tracks."""
    import base64,os,re
    from copy import deepcopy
    text=scene.get('bp_native_face_skin')
    if not text or 'bp_face_vertex_id' not in obj.data.attributes:
        return
    name=json.loads(scene.get('bp_part_meshes','{}')).get('mouth','')
    match=re.fullmatch(r'SK_CH_([FM]\d{3})_mou_\d+_(\d{3})',name)
    if not match:
        return
    family,variant=match.groups()
    home=Path(os.environ['BP_STUDIO_HOME']) if os.environ.get('BP_STUDIO_HOME') else Path(__file__).resolve().parents[2]/'bp-character-studio'
    if not (home/'vrc/native_face.py').is_file():
        return
    # No asset extraction during L4D2 export. Prefer an exact cached pose.
    roots=[home/'.c',home/'character-cache/pak-versions']
    if os.environ.get('BP_ASSET_CACHE'):
        roots.insert(0,Path(os.environ['BP_ASSET_CACHE'])/'pak-versions')
    # Use the matching F100 rig as a fallback for the 001 part.
    # Only the motion is shared. Geometry comes from the saved character.
    variants=[variant]
    if family=='F100' and variant=='001':
        variants.append('101')
    for suffix in variants:
        leaf=f'body-shape/UmodelSaved/Game/Facial/{family}/Mouth/PO_CH_{family}_mou_{suffix}.uasset'
        choices=[p for root in roots for p in root.glob('*/'+leaf) if p.with_suffix('.uexp').is_file()]
        if choices:
            break
    if not choices:
        return
    path=max(choices,key=lambda p:p.stat().st_mtime_ns)
    original=sys.path[:]
    try:
        sys.path[:0]=[str(home),str(home/'vrc')]
        from face_shape import read_poses,apply_poses
        from native_face import FaceSurface,face_mapping
        tracks=read_poses(path)
        surface=FaceSurface(zlib.decompress(base64.b85decode(bpy.data.texts[text].as_string())))
        ids=np.empty(len(obj.data.vertices),np.int32)
        obj.data.attributes['bp_face_vertex_id'].data.foreach_get('value',ids)
        world=np.asarray(obj.matrix_world)
        pos=array(obj.data.vertices,'co',3)@world[:3,:3].T+world[:3,3]
        selected,src,axes=face_mapping(ids,pos,surface.neutral,surface.outlines)
        use=~surface.outlines[src]
        src=src[use]
        result={'base':pos[selected[use]]}
        for label in ('M_shout_03','M_smile_01'):
            nodes=deepcopy(surface.nodes)
            changed=apply_poses(nodes,{},None,expression_layers=[(tracks[label],1.)])
            deltas={}
            for i,node in enumerate(nodes):
                if node['name'] in changed:
                    matrix=np.array(node['matrix']).reshape(4,4).T
                    deltas[node['name']]=np.linalg.solve(surface.local[i],matrix)
            result[label]=(surface.evaluate(deltas)-surface.neutral)[src]@axes
        print('BP mouth',name,'using',path.stem,flush=True)
        return result
    finally:
        sys.path[:]=original


def movement(obj):
    # Keep BP auxiliary weights before collapsing the rig to survivor bones.
    mask=np.zeros((len(obj.vertex_groups),4),np.float32)
    for g in obj.vertex_groups:
        name=g.name.lower().split('.')[0]
        if ('mouth' in name or 'teeth' in name) and 'down' in name:
            mask[g.index,0]=.4 if 'side' in name else 1.
        if 'mouth' in name and '_s' in name:
            mask[g.index,1]=1.
        if 'hair' in name and 'front' not in name and '_opt' in name:
            mask[g.index,2]=1.
        if 'hip' in name and ('_bdu' in name or '_bdl' in name) and '_opt' in name:
            mask[g.index,3]=1.
    result=np.zeros((len(obj.data.vertices),4),np.float32)
    for v in obj.data.vertices:
        for g in v.groups:
            if mask[g.group].any():
                result[v.index]+=g.weight*mask[g.group]
    return result.clip(0,1)


def geometry(obj, rig, dest, kinds, level, ratio, ink=None, mouth_samples=None):
    tmp = obj.copy()
    tmp.data = obj.data.copy()
    bpy.context.collection.objects.link(tmp)
    tmp.modifiers.clear()
    character.select(tmp)
    regions=skin_regions(tmp.data)
    joined=stitch_skin(tmp.data,regions)
    print('LOD',level,'joined skin vertices',joined,flush=True)
    if ratio < .999:
        detail=detail_group(tmp, level==0) if level in (0,1) else None
        mod = tmp.modifiers.new("Distance", "DECIMATE")
        if detail:
            mod.vertex_group=detail.name
            mod.vertex_group_factor=4. if level==0 else 1.25
        mod.ratio = ratio
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=mod.name)
        if detail:
            tmp.vertex_groups.remove(tmp.vertex_groups['BP reduction'])
    mesh = tmp.data
    mesh.calc_loop_triangles()
    bones = rig.data.bones
    names,weights=bone_weights(tmp,rig)
    if np.any(weights.sum(1) < .0001):
        raise ValueError("发现无权重顶点")
    xyz = array(mesh.vertices,"co",3)
    mat = np.array(tmp.matrix_world.to_3x3())
    xyz = xyz @ mat.T + np.array(tmp.matrix_world.translation)
    normals = array(mesh.corner_normals,"vector",3)
    regions.update(i for i,m in enumerate(mesh.materials) if m and
                   any(t in m.name.lower() for t in ('_har_', '_glv_')))
    restore_normals(mesh,obj.data,regions,normals)
    normals = normals @ np.linalg.inv(mat)
    faces = array(mesh.loop_triangles,"vertices",3,np.int32)
    loops = array(mesh.loop_triangles,"loops",3,np.int32)
    uv = array(mesh.uv_layers["SourceUV"].uv,"vector",2)
    slots = np.array([kinds[t.material_index] for t in mesh.loop_triangles])
    joints = np.array([rig.matrix_world @ bones[n].head_local if n in bones else (0,0,0) for n in names])
    eye_slots = [i for i,m in enumerate(mesh.materials) if m and "_eye_" in m.name.lower()]
    eye_tris = np.array([t.material_index in eye_slots for t in mesh.loop_triangles])
    # Some Studio meshes contain a detached head-weighted marker below the
    # origin. It moves with the face in game. Never remove connected geometry.
    tiny = np.linalg.norm(xyz,axis=1) < .015 * np.ptp(xyz[:,2])
    detached = np.bincount(faces.ravel(),minlength=len(xyz)) == 1
    marker = tiny & detached & (xyz[:,2] < 0) & (weights[:,names.index("Head")] > .98)
    keep = ~marker[faces].all(axis=1)
    faces, loops, slots = faces[keep], loops[keep], slots[keep]
    used,indices = np.unique(faces.ravel(),return_inverse=True)
    xyz, weights = xyz[used], weights[used]
    faces = indices.reshape(-1,3).astype(np.int32)
    eye_vertices = np.unique(faces[eye_tris[keep]].ravel())
    material_ids=np.array([t.material_index for t in mesh.loop_triangles],dtype=np.int32)[keep]
    material_names=np.array([m.name if m else "" for m in mesh.materials])
    normals=normals[loops]
    uv=uv[loops]
    body_count=len(faces)
    controls=movement(tmp)[used]
    from look import mouth_deltas
    poses=mouth_deltas(mouth_samples,xyz,faces,material_names[material_ids],eye_vertices)
    if mouth_samples and not poses:
        print('原始口型与当前网格不一致，使用基础口型',flush=True)
    if ink is not None:
        from look import silhouette
        ink=silhouette(xyz,faces,weights,material_names[material_ids],names)
    if ink is not None:
        p,n,f,w,source=ink
        controls=np.concatenate([controls,controls[source]])
        poses={key:np.concatenate([v,v[source]]) for key,v in poses.items()}
        faces=np.concatenate([faces,f+len(xyz)])
        xyz=np.concatenate([xyz,p])
        weights=np.concatenate([weights,w])
        normals=np.concatenate([normals,n[f]])
        uv=np.concatenate([uv,(.5+.18*p[:,[0,2]])[f]])
        slots=np.concatenate([slots,np.full(len(f),'ink')])
        material_ids=np.append(material_ids,np.full(len(f),len(material_names),np.int32))
        material_names=np.append(material_names,'BP_ink')
    axes=np.array([rig[side+'RestAxis'] for side in ('Left','Right')])
    mouth=json.loads(bpy.context.scene.get("bp_part_meshes","{}")).get("mouth","")
    np.savez(dest/f"mesh{level}.npz",mouth_mesh=mouth,rest_axes=axes,controls=controls,material_ids=material_ids,material_names=material_names,
             eye_vertices=eye_vertices,xyz=xyz, normals=normals, faces=faces,
             uv=uv, slots=slots, names=names, weights=weights, joints=joints, **poses)
    return body_count, int((~keep).sum())


def main():
    folder, preset, *options = sys.argv[sys.argv.index("--")+1:]
    style = options[0] if options else "toon"
    reduced='compact' in options or 'tight' in options
    dest = Path(folder).resolve()
    scene = bpy.context.scene
    body = bpy.data.objects.get("Character")
    if not body or "bp_appearance" not in scene or not body.get("bp_pose_controls"):
        raise ValueError("请选择 BP Character Studio 导出的、保留 Character 骨架的 .blend")
    meta = json.loads(scene["bp_appearance"])
    size, budgets = {"low":(1024,[22000,11000,5500]),"balanced":(2048,[36000,18000,8500]),
                     "high":(4096,[36000,18000,8500])}[preset]
    obj,rig = character.convert_rig(body)
    try:
        samples=native_mouth(obj,scene)
    except (ImportError,OSError,KeyError,ValueError,IndexError,AttributeError,RuntimeError,
            TypeError,ArithmeticError,np.linalg.LinAlgError,zlib.error,struct.error) as exc:
        print('无法读取本机 BP Studio 表情，使用基础口型',exc,flush=True)
        samples=None
    if preset!='low':
        budgets=[36000,13000,6000] if reduced else [50000,12500,5500]
    if 'tight' in options:
        budgets=[22000,10000,5000]
    ink=head_ink(obj,rig) if preset!='low' and style=='toon' and not reduced else None
    removed = character.remove_outline(obj)
    print("Packing atlas",size,flush=True)
    kinds,shaded = atlas(obj,size,dest,style)
    count = len(obj.data.loop_triangles)
    if not count:
        obj.data.calc_loop_triangles()
        count = len(obj.data.loop_triangles)
    # A compact third-person fallback must not simplify fingers in close-up.
    if 'hands' in options and count>budgets[0]:
        geometry(obj,rig,dest,kinds,'Hands',1.)
        (dest/'meshHands.npz').replace(dest/'hands-source.npz')
    counts = [geometry(obj,rig,dest,kinds,i,min(1,b/count),ink if i==0 else None,samples if i==0 else None) for i,b in enumerate(budgets)]
    # Estimate the split vertex count across all three LODs before running
    # the compiler. Dense outfits can exceed the shared limit even at 36k.
    # Reuse the current bake and full hand source, only rebuild body geometry.
    if preset=='high' and count>budgets[0] and not reduced:
        total=0
        for level in range(3):
            with np.load(dest/f'mesh{level}.npz') as data:
                corners=np.column_stack((data['faces'].ravel(),data['uv'].reshape(-1,2).round(7),
                                         data['normals'].reshape(-1,3).round(6)))
                total+=len(np.unique(corners,axis=0))
        if total>64000:
            reduced=True
            ratio=max(.48, min(.92,58000/total))
            budgets=[int(b*ratio) for b in budgets]
            print('Dense body: estimated split vertices',total,'new budgets',budgets,flush=True)
            counts=[geometry(obj,rig,dest,kinds,i,b/count,ink if i==0 else None,samples if i==0 else None) for i,b in enumerate(budgets)]
    triangles, markers = zip(*counts)
    if preset!='low':
        from look import reuse_detail
        with np.load(dest/'mesh0.npz') as f:
            near=dict(f)
        counts=[triangles[0]]
        for level in (1,2):
            path=dest/f'mesh{level}.npz'
            with np.load(path) as f:
                data=reuse_detail(near,dict(f),level==1 and not reduced and count<=budgets[0],
                                  shoulders=level==1)
            np.savez(path,**data)
            counts.append(len(data['faces']))
        triangles=tuple(counts)
    with np.load(dest/'mesh0.npz') as mesh:
        ink_count=int((mesh['slots']=='ink').sum())
        native_poses='M_shout_03' in mesh and 'M_smile_01' in mesh
    from look import pad_atlas
    padded=pad_atlas(dest)
    summary = dict(native_mouth=native_poses,extended_texels=padded,style=style,baked_materials=shaded,triangles=triangles,removed_markers=markers,texture=size,gender=meta.get("gender"),voice_id=meta.get("voice_id"),
                   source_triangles=count,removed_outline=bool(removed and not ink_count),
                   outline_triangles=ink_count,
                   detail_uv=size>=2048,compact_mesh=reduced)
    (dest/"mesh.json").write_text(json.dumps(summary),encoding="utf-8")
    print(summary,flush=True)

if __name__=="__main__":
    main()
