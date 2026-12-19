"""Fitted bind pose and atlas, plus fixed-light offline checks for toon exports."""
import bpy
import numpy as np
import sys
from pathlib import Path
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parent))
from look import diffuse, ink_pixels
from portraits import framing, SIZES, incap_panel
args = sys.argv[sys.argv.index("--")+1:]
folder, target = (Path(p).resolve() for p in args[:2])
data=np.load(folder/'preview.npz')
mesh=bpy.data.meshes.new('Mesh')
s=bpy.context.scene
for item in list(s.objects): item.hide_render=True
obj=bpy.data.objects.new('Model',mesh)
s.collection.objects.link(obj)
image=bpy.data.images.load(str(folder/'atlas.tga'))
image.alpha_mode='CHANNEL_PACKED'
for kind in ['body','cutout','glass','ink']:
    mat=bpy.data.materials.new(kind)
    mat.use_nodes=True
    nodes=mat.node_tree.nodes
    link=mat.node_tree.links.new
    tex=nodes.new("ShaderNodeTexImage")
    tex.image=image
    if kind=='body':body_texture=tex
    out=nodes.get('Material Output')
    em=nodes.new('ShaderNodeEmission')
    link(tex.outputs['Color'],em.inputs[0])
    if kind=='ink':
        tree=mat.node_tree
        tree.links.remove(em.inputs[0].links[0])
        # The right quarter of the exported outline texture carries the lip crease.
        split=nodes.new('ShaderNodeSeparateXYZ')
        link(nodes.new('ShaderNodeTexCoord').outputs['UV'],split.inputs[0])
        lip=nodes.new('ShaderNodeMath')
        lip.operation='GREATER_THAN'
        link(split.outputs['X'],lip.inputs[0])
        lip.inputs[1].default_value=.75
        tint=nodes.new('ShaderNodeMixRGB')
        link(lip.outputs[0],tint.inputs[0])
        tint.inputs[1].default_value=(.047,.028,.065,1)
        rgb=np.array(list(ink_pixels()[-3:])[::-1])/255.
        tint.inputs[2].default_value=(*(.55*((rgb+.055)/1.055)**2.4),1)
        link(tint.outputs[0],em.inputs[0])
    # Like the exported VMT, hide reversed faces inside the mouth.
    if kind in ('ink','body'):
        mix=nodes.new('ShaderNodeMixShader')
        link(nodes.new('ShaderNodeNewGeometry').outputs['Backfacing'],mix.inputs[0])
        link(em.outputs[0],mix.inputs[1])
        link(nodes.new('ShaderNodeBsdfTransparent').outputs[0],mix.inputs[2])
        link(mix.outputs[0],out.inputs[0])
    else:
        mix=nodes.new('ShaderNodeMixShader')
        link(tex.outputs['Alpha'],mix.inputs[0])
        link(nodes.new('ShaderNodeBsdfTransparent').outputs[0],mix.inputs[1])
        link(em.outputs[0],mix.inputs[2])
        link(mix.outputs[0],out.inputs[0])
    mesh.materials.append(mat)
def load_geometry(mesh,data):
    mesh.clear_geometry()
    mesh.from_pydata(data['xyz'].tolist(),[],data['faces'].tolist())
    mesh.update()
    layer=mesh.uv_layers.new()
    layer.uv.foreach_set('vector',data["uv"].astype('f').ravel())
    indices=[['body','cutout','glass','ink'].index(k) for k in data['slots']]
    mesh.polygons.foreach_set("material_index",np.array(indices,dtype=np.int32))


load_geometry(mesh,data)
s.render.engine='CYCLES'
s.cycles.samples=4
s.view_settings.view_transform='Standard'
s.world.use_nodes=True
s.world.node_tree.nodes.get('Background').inputs[0].default_value=(.10,.13,.17,1)
cam=bpy.data.cameras.new('Camera')
cam.type='ORTHO'
cam.ortho_scale=np.ptp(data['xyz'][:,2])*1.1
ob=bpy.data.objects.new('Camera',cam)
s.collection.objects.link(ob)
s.camera=ob
ob.location=Vector((0,-180, (data["xyz"][:,2].min()+data["xyz"][:,2].max())/2))
ob.rotation_euler=(1.57079633,0,0)
# Only the Studio cutouts use alpha. Keep the portrait and pose backdrops.
s.render.film_transparent=True
s.render.image_settings.color_mode='RGBA'
s.render.resolution_x=620
s.render.resolution_y=930
s.render.resolution_percentage=100
s.render.filepath=str(target.resolve())
bpy.ops.render.render(write_still=True)


def lighting():
    """Two fixed lights on fitted corner normals. Do not light the HUD or pose sheets."""
    corners=data['normals']
    nodes_to_restore=[]
    for mat in mesh.materials:
        if mat.name=='ink':
            continue
        tree=mat.node_tree
        emit=next(n for n in tree.nodes if n.type=='EMISSION')
        color=emit.inputs[0]
        base=color.links[0].from_socket
        attr=tree.nodes.new('ShaderNodeVertexColor')
        attr.layer_name='Response'
        mix=tree.nodes.new('ShaderNodeMixRGB')
        mix.blend_type='MULTIPLY'
        mix.inputs[0].default_value=1
        tree.links.new(base,mix.inputs[1])
        tree.links.new(attr.outputs['Color'],mix.inputs[2])
        tree.links.new(mix.outputs[0],color)
        nodes_to_restore.append((tree,base,color))
    layer=mesh.color_attributes.new(name='Response',type='FLOAT_COLOR',domain='CORNER')
    eyes=data['xyz'][data['eye_vertices']]
    focus=eyes.mean(0)
    h=np.ptp(data['xyz'][:,2])
    cam.ortho_scale=h*.285
    ob.location=Vector((focus[0],-180,focus[2]))
    s.render.resolution_x=s.render.resolution_y=512
    s.render.film_transparent=False
    for name,direction,ambient,power in [('day',(-.68,-.58,.45),(.37,.36,.35),.89),
                                           ('night',(.86,-.26,.45),(.085,.14,.19),.68)]:
        value=np.clip((corners@np.array(direction)+1)*.5,0,1)
        response=diffuse(value) if 'classic' not in args and (folder/'portrait-source.tga').exists() else value[...,None]**2
        rgb=ambient+power*response
        rgba=np.column_stack([rgb.reshape(-1,3),np.ones(value.size)]).astype('f')
        layer.data.foreach_set('color',rgba.ravel())
        mesh.update()
        s.render.filepath=str(target.parent/('lighting-'+name+'.png'))
        bpy.ops.render.render(write_still=True)
    # Inspect the actual exported VTA offsets. Never add them to pose variants.
    if 'open' in data and 'smile' in data:
        for key in ('open','smile'):
            mesh.vertices.foreach_set('co',(data['xyz']+data[key]).astype('f').ravel())
            mesh.update()
            s.render.filepath=str(target.parent/('expression-'+key+'.png'))
            bpy.ops.render.render(write_still=True)
        mesh.vertices.foreach_set('co',data['xyz'].astype('f').ravel())
        mesh.update()
    for tree,base,color in nodes_to_restore:
        tree.links.new(base,color)
    mesh.color_attributes.remove(layer)
    s.render.film_transparent=True


if 'normals' in data and len(data['eye_vertices']) and ('detail' in args or 'lighting' in args):
    lighting()


def backdrop():
    tree=s.world.node_tree
    nodes=tree.nodes
    link=tree.links.new
    screen=nodes.new('ShaderNodeTexCoord')
    split=nodes.new('ShaderNodeSeparateXYZ')
    link(screen.outputs['Window'],split.inputs[0])
    ramp=nodes.new('ShaderNodeValToRGB')
    link(split.outputs[1],ramp.inputs[0])
    link(ramp.outputs[0],nodes['Background'].inputs[0])
    return ramp.color_ramp.elements


def portraits():
    s.render.film_transparent=False
    if (folder/'portrait-source.tga').is_file():
        portrait=bpy.data.images.load(str(folder/'portrait-source.tga'))
        portrait.alpha_mode='CHANNEL_PACKED'
        for mat in mesh.materials:
            for node in mat.node_tree.nodes:
                if node.type=='TEX_IMAGE':
                    node.image=portrait
    centre,span=framing(data)
    ramp=backdrop()
    s.cycles.samples=12
    s.render.image_settings.color_mode='RGBA'
    s.render.use_persistent_data=True
    # The front view is intentionally tight. Show shoulders and ears in the lobby.
    for kind,yaw,tilt,width,dz in [('hud',-18,0,3.30,.05),('lobby',-23,0,4.22,.02)]:
        x,y=SIZES[kind]
        s.render.resolution_x=x
        s.render.resolution_y=y
        if kind=='hud':
            excess=np.clip((np.max(data['xyz'][:,2])-centre[2])/span-1.60,0,.6)
            dz+=.6*excess
            width+=.95*excess
        if kind=='lobby':
            # Account for ears and horns. Avoid zooming out to frame tall back props.
            top=np.max(data['xyz'][:,2])-centre[2]
            excess=np.clip(top/span-1.65,0,.9)
            dz+=.53*excess
            width+=1.05*excess
        cam.ortho_scale=width*span
        angle=np.radians(yaw)
        direction=Vector((np.sin(angle),-np.cos(angle),.026))
        focus=Vector(centre)+Vector((-.18*span,0,dz*span))
        ob.rotation_euler=(-direction).to_track_quat('-Z','Y').to_euler()
        ob.rotation_euler.rotate_axis('Z',np.radians(tilt))
        ob.location=focus+direction*160
        ramp[0].color=(.008,.012,.018,1)
        ramp[1].color=(.095,.13,.17,1)
        s.render.image_settings.file_format='PNG'
        s.render.filepath=str(target.parent/(kind+'.png'))
        bpy.ops.render.render(write_still=True)
        s.render.image_settings.file_format='TARGA_RAW'
        bpy.data.images['Render Result'].save_render(str(folder/(kind+'.tga')),scene=s)


    icon=bpy.data.images.load(str(target.parent/'hud.png'))
    icon.scale(52,52)
    canvas=incap_panel(np.array(icon.pixels[:]).reshape(52,52,4))
    frame=bpy.data.images.new('Incap',*SIZES['incap'],alpha=True)
    frame.pixels.foreach_set(canvas.ravel())
    frame.update()
    for fmt,path in [('PNG',target.parent/'incap.png'),('TARGA_RAW',folder/'incap.tga')]:
        frame.file_format=fmt
        frame.filepath_raw=str(path)
        frame.save()


def render_poses():
    s.render.film_transparent=False
    # Rigid three-quarter views of the already skinned test poses.
    shapes=[]
    for key,angle in zip(('stride','crouch','rescue','reach','flex'),(-42,49,-130,-36,43)):
        xyz=data[key].copy()
        a=np.radians(angle)
        xyz=xyz@np.array([[np.cos(a),-np.sin(a),0],[np.sin(a),np.cos(a),0],[0,0,1]])
        xyz-=(xyz.min(0)+xyz.max(0))*.5
        xyz[:,2]-=xyz[:,2].min()
        shapes.append(xyz)
    height=max(np.ptp(q[:,2]) for q in shapes)
    pitch=max(.69*height,1.09*max(np.ptp(q[:,0]) for q in shapes))
    for i,q in enumerate(shapes):
        q[:,0]+=(i-(len(shapes)-1)/2)*pitch
    joined=dict(xyz=np.concatenate(shapes),
                faces=np.concatenate([data['faces']+i*len(q) for i,q in enumerate(shapes)]),
                slots=np.tile(data['slots'],len(shapes)),uv=np.tile(data['uv'],(len(shapes),1,1)))
    load_geometry(mesh,joined)
    s.render.resolution_x=432*len(shapes)
    s.render.resolution_y=640
    ob.location=Vector((0,-180,height*.5))
    cam.ortho_scale=max(pitch*len(shapes),height*1.10*s.render.resolution_x/640)
    s.render.filepath=str(target.parent/'poses.png')
    bpy.ops.render.render(write_still=True)


if 'stride' in data:
    render_poses()
    if 'arms' not in args[2:] and 'icons' in args[2:]:
        load_geometry(mesh,data)

if 'arms' in args[2:]:
    with np.load(folder/'arms.npz') as archive:
        arms=dict(archive)
    # Display each arm broadside in its own row. Rotate the mesh rigidly
    # for inspection without changing the skin or the compiled rest pose.
    xyz=arms['xyz']
    left=xyz[:,0]>0
    for side,sel in [(1,left),(-1,~left)]:
        v=xyz[sel]
        centred=v-v.mean(axis=0)
        _,_,vt=np.linalg.svd(centred,full_matrices=False)
        axis=vt[0]*(-1 if vt[0,2]>0 else 1)
        normal=np.cross([0,-1,0],axis)
        normal/=np.linalg.norm(normal)
        up=np.cross(axis,normal)
        q=centred@np.stack([axis,np.cross(up,axis),up]).T
        q-=(q.min(axis=0)+q.max(axis=0))*.5
        q[:,2]+=side*5.4
        xyz[sel]=q
    if (folder/'gloves.tga').is_file():
        body_texture.image=bpy.data.images.load(str(folder/'gloves.tga'))
    load_geometry(mesh,arms)
    s.cycles.samples=8
    s.render.image_settings.file_format='PNG'
    s.render.film_transparent=True
    zoom=2 if 'detail' in args[2:] else 1
    s.render.resolution_x=960*zoom
    s.render.resolution_y=640*zoom
    ob.location=Vector((0,-180,0))
    ob.rotation_euler=(1.57079633,0,0)
    cam.ortho_scale=max(np.ptp(xyz[:,0])*1.08,np.max(np.abs(xyz[:,2]))*3.15)
    s.world.node_tree.nodes['Background'].inputs[0].default_value=(.1,.13,.17,1)
    s.render.filepath=str(target.parent/'arms.png')
    bpy.ops.render.render(write_still=True)
    body_texture.image=image

if 'icons' in args[2:]:
    if 'arms' in args[2:]:
        load_geometry(mesh,data)
    portraits()
