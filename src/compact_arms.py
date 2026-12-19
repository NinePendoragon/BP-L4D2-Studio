"""Bake a small, independently textured viewmodel for multiplayer rosters."""
from pathlib import Path
import sys

import bpy
import numpy as np


def mesh_object(label,points,faces,uv=None):
    mesh=bpy.data.meshes.new(label)
    mesh.from_pydata(points.tolist(),[],faces.tolist(),shade_flat=False)
    mesh.update()
    if uv is not None:
        mesh.uv_layers.new().uv.foreach_set('vector',uv.astype('f').ravel())
    obj=bpy.data.objects.new(label,mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def separate_layers(mesh,points,faces):
    # Only adjust a smaller piece if a modest expansion reduces the number
    # of crossings with a larger underlying layer. Keep the bake cage intact.
    from mathutils.bvhtree import BVHTree
    labels=np.empty(len(points),'i')
    mesh.attributes['piece'].data.foreach_get('value',labels)
    pieces=labels[faces[:,0]]
    for part in np.unique(pieces):
        mask=labels==part
        local=points[mask]
        if len(local)<8 or not 1.<=np.ptp(local,axis=0).max()<=7.:
            continue
        lo,hi=local.min(0),local.max(0)
        near=((points>=lo-.25)&(points<=hi+.25)).all(1)
        candidates=np.unique(labels[near & ~mask])
        others=[p for p in candidates if (labels==p).sum()>2*len(local)]
        if not others:
            continue
        outer=faces[pieces==part]
        inner=faces[np.isin(pieces,others)]
        ref=BVHTree.FromPolygons(points,inner,all_triangles=True)
        def hits():
            return len(ref.overlap(BVHTree.FromPolygons(points,outer,all_triangles=True)))
        best,scale=hits(),0.
        delta=local-(lo+hi)*.5
        for step in (.01,.02,.03,.04):
            if best==0:
                break
            points[mask]=local+step*delta
            count=hits()
            if count<best:
                best,scale=count,step
        points[mask]=local+scale*delta


def reduce_mesh(data,budget):
    # Weld chart splits before collapsing edges. Source counts every UV and
    # normal split as another vertex, even on tiny seams around each finger.
    p=data['xyz']
    _,first,back=np.unique(p.round(5),axis=0,return_index=True,return_inverse=True)
    faces=back.ravel()[data['faces']]
    obj=mesh_object('Hands',p[first],faces)
    obj.data.validate()
    # Keep neighbouring sleeves, cuffs and rings separate when projecting.
    ranks=np.arange(len(first))
    while True:
        prev=ranks.copy()
        np.minimum.at(ranks,faces,ranks[faces].min(1)[:,None])
        ranks=ranks[ranks]
        if np.array_equal(ranks,prev):
            break
    labels=np.unique(ranks,return_inverse=True)[1].astype('i').ravel()
    obj.data.attributes.new('piece','INT','POINT').data.foreach_set('value',labels)
    data['piece']=labels[back.ravel()]
    ids=data['ids'][first]
    weights=data['weights'][first]
    groups={i:obj.vertex_groups.new(name=str(i)) for i in np.unique(ids)}
    for v,(row,values) in enumerate(zip(ids,weights)):
        for bone,w in zip(row,values):
            if w>0:
                groups[bone].add([v],float(w),'REPLACE')
    bpy.context.view_layer.objects.active=obj
    obj.select_set(True)
    if len(faces)>budget:
        dec=obj.modifiers.new('Simplify','DECIMATE')
        dec.use_collapse_triangulate=True
        dec.ratio=budget/len(faces)
        bpy.ops.object.modifier_apply(modifier=dec.name)
    mesh=obj.data
    mesh.uv_layers.new()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=1.28,island_margin=.006,margin_method='FRACTION')
    bpy.ops.object.mode_set(mode='OBJECT')
    mesh.update()
    f=np.array([t.vertices[:] for t in mesh.polygons],dtype=int)
    uv=np.array([l.uv[:] for l in mesh.uv_layers.active.data]).reshape(-1,3,2)
    points=np.array([v.co[:] for v in mesh.vertices])
    normals=np.array([v.normal[:] for v in mesh.vertices])[f]
    # Two-sided decorations can have cancelling vertex normals.
    flat=np.array([t.normal[:] for t in mesh.polygons])
    normals=np.where(np.linalg.norm(normals,axis=2)[:,:,None]<.5,flat[:,None,:],normals)
    links=np.zeros((len(points),int(ids.max())+1))
    for v in mesh.vertices:
        for entry in v.groups:
            links[v.index,int(obj.vertex_groups[entry.group].name)]=entry.weight
    idx=np.argsort(-links,axis=1)[:,:3]
    wt=np.take_along_axis(links,idx,axis=1)
    wt[wt<.001]=0
    if np.any(wt.sum(1)==0):
        raise ValueError('精简后存在未绑定的顶点')
    wt/=wt.sum(1,keepdims=True)
    result=dict(xyz=points,faces=f,normals=normals,weights=wt,ids=idx,uv=uv,slots=np.full(len(f),'body'))
    return obj,result


def surface(obj):
    mat=bpy.data.materials.new(obj.name)
    obj.data.materials.append(mat)
    mat.use_nodes=True
    return mat.node_tree


def project(folder,data,target):
    scene=bpy.context.scene
    scene.render.engine='CYCLES'
    scene.cycles.samples=1
    def spread(points,labels):
        # A temporary grid is used only for baking, never for the actual rig.
        p=points.copy()
        p[:,0]+=64*(labels%16)
        p[:,1]+=64*(labels//16)
        return p
    mesh=target.data
    labels=np.empty(len(mesh.vertices),'i')
    mesh.attributes['piece'].data.foreach_get('value',labels)
    xyz=np.array([v.co[:] for v in mesh.vertices])
    mesh.vertices.foreach_set('co',spread(xyz,labels).astype('f').ravel())
    mesh.update()
    source=mesh_object('Original',spread(data['xyz'],data['piece']),data['faces'],data['uv'])
    tree=surface(source)
    tex=tree.nodes.new('ShaderNodeTexImage')
    tex.image=bpy.data.images.load(str(folder/'atlas.tga'))
    tex.image.alpha_mode='CHANNEL_PACKED'
    emit=tree.nodes.new('ShaderNodeEmission')
    tree.links.new(tex.outputs['Color'],emit.inputs[0])
    tree.links.new(emit.outputs[0],tree.get_output_node('CYCLES').inputs['Surface'])
    tree=surface(target)
    node=tree.nodes.new('ShaderNodeTexImage')
    image=bpy.data.images.new('Gloves',2048,2048,alpha=False)
    node.image=image
    tree.nodes.active=node
    source.select_set(True)
    if 'FINISHED' not in bpy.ops.object.bake(type='EMIT',use_selected_to_active=True,
            cage_extrusion=.13,max_ray_distance=.35,margin=5,margin_type='EXTEND'):
        raise ValueError('第一人称贴图投射失败')
    image.file_format='TARGA_RAW'
    image.filepath_raw=str(folder/'gloves.tga')
    image.save()


def main(folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with np.load(folder/'full.npz') as archive:
        data=dict(archive)
    budget=min(3900,max(2800,round(len(data['faces'])*.20)))
    limit=min(4060,max(2750,round(len(data['faces'])*.21)))
    for _ in range(5):
        obj,result=reduce_mesh(data,budget)
        corners=np.column_stack((result['faces'].ravel(),result['uv'].reshape(-1,2).round(7)))
        count=len(np.unique(corners,axis=0))
        print('Compact arms',budget,len(result['faces']),count,flush=True)
        if count<=limit:
            break
        bpy.data.objects.remove(obj,do_unlink=True)
        budget=int(budget*.91*limit/count)
    else:
        raise ValueError('动态手臂的 UV 接缝过多')
    if (not len(result['faces']) or not all(np.isfinite(v).all() for k,v in result.items() if k!='slots')
            or np.any(np.linalg.norm(result['normals'],axis=2)<.5)):
        raise ValueError('精简手臂的几何数据无效')
    separate_layers(obj.data,result['xyz'],result['faces'])
    project(folder,data,obj)
    np.savez(folder/'compact.npz',**result)


if __name__=='__main__':
    main(Path(sys.argv[sys.argv.index('--')+1]).resolve())
