"""BP L4D2 Studio. Run with Blender's bundled standalone Python via build.cmd."""
import argparse
from datetime import datetime
import json
import hashlib
import re
import os
from pathlib import Path
import shutil
import struct
import subprocess
from worker import run_tool
import sys
import tempfile

import numpy as np

import actions
import reuse
import time
import arms
import motion
import look
import portraits
from source import ROLES, prepare, write_mesh, fit, humanoid, body_frame, exposed_shoulders
from audio import DEFAULT_GAIN_DB, build_voice, voice_code, reaction
from stock import read_files, single_entries

VERSION='1.0.0'
ROOT=Path(__file__).resolve().parents[1]
GAME=Path(os.environ['L4D2_ROOT'])
BIN=GAME/'bin'
BLENDER=Path(os.environ['BP_BLENDER'])
KIT=GAME/'sdk_content/Starter_Kits.zip'


def progress(percent, text):
    print(f"{percent}%  {text}",flush=True)


def run(folder,command,label,timeout=420):
    log=folder/(label+'.log')
    with log.open('wb') as out:
        proc=run_tool(command,cwd=folder,stdout=out,stderr=subprocess.STDOUT,timeout=timeout)
    if proc.returncode:
        lines=log.read_bytes().decode('utf8','replace').splitlines()
        cause=[s for s in lines if 'ERROR:' in s or 'Error:' in s or 'Exception:' in s]
        raise RuntimeError(label+" 失败\n"+'\n'.join(cause[:3] or lines[-6:]))
    return log


def validate_payload(addon,role,voice,character=None,name=''):
    groups=voice.get('actions') if isinstance(voice,dict) else None
    scripts={}
    required=set()
    if groups or character:
        slot=character or ROLES[role]
        scripts=actions.scripts(slot,groups or {},name)
        clips=actions.allowed_actions(slot,groups or {})
        if clips:
            scripts[actions.CACHE]=actions.sound_cache(addon,clips)
        required=clips | set(scripts)
        if not character:
            required.update(actions.originals_all(GAME,slot))
    speaker='teengirl' if role=='Zoey' else ROLES[role]
    reactions=Path('sound/player/survivor/voice')/speaker
    for item in addon.rglob('*'):
        if not item.is_file():
            continue
        rel=item.relative_to(addon)
        if rel.as_posix()=='addoninfo.txt':
            continue
        if (groups or character) and rel.parts[0] in ('sound','scripts'):
            allowed=rel in required and (rel not in scripts or item.read_bytes()==scripts[rel])
            required.discard(rel)
        elif character:
            allowed=(rel.parent==Path('models/survivors') and rel.name in
                     {character+ext for ext in ('.mdl','.vvd','.dx90.vtx','.phy')} or
                     rel.parent==Path('materials/models/bpl4d2')/character and
                     rel.suffix in ('.vtf','.vmt'))
        elif rel.parts[0]=='sound':
            allowed=voice and rel.parent==reactions and reaction(rel.name,True)
        else:
            allowed=(rel.parts[0]=='models' and rel.suffix in ('.mdl','.vvd','.vtx','.phy') or
                     rel.parts[0]=='materials' and rel.suffix in ('.vtf','.vmt'))
        if not allowed:
            raise ValueError('拒绝打包非目标资源 '+rel.as_posix())


    if required:
        raise ValueError('缺少语音或事件文件 '+str(len(required)))


def package(folder, addon, dest, role, voice=False, character=None, name=''):
    if character:
        for rel,content in actions.scripts(character,(voice or {}).get('actions',{}),name).items():
            (addon/rel).parent.mkdir(parents=True,exist_ok=True)
            (addon/rel).write_bytes(content)
    validate_payload(addon,role,voice,character,name)
    title=f'BP Studio - {role} Survivor'+(' + Voice' if voice else '')
    if character:
        title=f'BP {character[-2:]} - {name}'
    elif name:
        title=f'BP {role} - {name}'
    flags=' "addonContent_Survivor" "1"\n'
    if voice:
        flags+=' "addonContent_Sound" "1"\n'
    write_vpk(folder,addon,dest,title,flags)


def package_server(folder,addon,out,role,voice,label=''):
    """Copy only the verified event scripts and custom sounds needed by a dedicated host."""
    if not voice or not voice.get('actions'):
        return None
    groups=voice['actions']
    slot=ROLES[role]
    clips=actions.allowed_actions(slot,groups)
    files=actions.scripts(slot,groups)
    files[actions.CACHE]=actions.sound_cache(addon,clips)
    server=folder/'server'
    server.mkdir()
    for rel in sorted(clips | set(files)):
        target=server/rel
        target.parent.mkdir(parents=True,exist_ok=True)
        if rel in files and (addon/rel).read_bytes()!=files[rel]:
            raise ValueError('服务器与玩家包不一致 '+rel.as_posix())
        shutil.copyfile(addon/rel,target)
    dest=out/'server'/'left4dead2'/'addons'/actions.vpk_filename(role,label,server=True)
    dest.parent.mkdir(parents=True,exist_ok=True)
    write_vpk(folder,server,dest,f'BP Studio - {role} Dedicated Server',' "addonContent_Sound" "1"\n')
    return dict(path=dest.relative_to(out).as_posix(),bytes=dest.stat().st_size,
                sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),clips=len(clips))


def write_vpk(folder,addon,dest,title,flags):
    (addon/'addoninfo.txt').write_text(
        f'"AddonInfo"\n{{\n "addonSteamAppID" "550"\n "addonTitle" "{title}"\n'
        f' "addonVersion" "{VERSION}"\n "addonAuthor" "BP L4D2 Studio"\n{flags}}}\n',encoding='utf8')
    run(folder,[BIN/'vpk.exe',addon.name],addon.name+'-pack')
    # Valve's legacy tool can return success even when it cannot read a filename.
    target=addon.with_suffix('.vpk').rename(folder/dest.name)
    try:
        listing=run(folder,[BIN/'vpk.exe','l',target.name],addon.name+'-list')
    except RuntimeError as exc:
        if not target.name.isascii():
            raise ValueError('无法列出 VPK 内容，可勾选「英文文件名」后重试。'+str(exc)) from exc
        raise
    if b'addoninfo.txt' not in listing.read_bytes():
        if not target.name.isascii():
            raise ValueError('VPK 工具无法读取生成的文件，请勾选「英文文件名」并填写英文名，或使用 --english-name QingLan')
        raise ValueError('VPK 工具未能列出 addoninfo.txt，请检查生成的文件')
    # Verify every single-file VPK entry, including preloaded bytes and CRC.
    expected={p.relative_to(addon).as_posix().lower() for p in addon.rglob('*') if p.is_file()}
    for file,content in single_entries(target):
        if file not in expected or content!=(addon/file).read_bytes():
            raise ValueError('VPK 校验失败 '+file)
        expected.remove(file)
    if expected:
        raise ValueError('打包缺少文件 '+str(expected))
    # Publish only complete archives, including when the optional voice job fails.
    target.replace(dest)


def materials(folder, addon, slot, kinds):
    textures=addon/'materials/models/bpl4d2'/slot
    textures.mkdir(parents=True)
    (folder/'atlas.txt').write_text('nomip 0\nnolod 0\n',encoding='ascii')
    run(folder,[BIN/'vtex.exe','-nopause','-nop4','-game',folder/'game',
                '-outdir',textures,folder/'atlas.tga'],'vtex')
    (textures/'atlas.pwl.vtf').unlink(missing_ok=True)
    raw=(textures/'atlas.vtf').read_bytes()
    if raw[:4]!=b'VTF\0' or raw[56]<2:
        raise ValueError('VTF 贴图或 mipmap 生成失败')
    warp=''
    if (folder/'portrait-source.tga').exists():
        (folder/'shade.tga').write_bytes(look.warp_tga())
        (folder/'shade.txt').write_text('nomip 1\nnolod 1\nnocompress 1\nclamps 1\nclampt 1\n',encoding='ascii')
        run(folder,[BIN/'vtex.exe','-nopause','-nop4','-game',folder/'game',
                    '-outdir',textures,folder/'shade.tga'],'shade')
        (textures/'shade.pwl.vtf').unlink(missing_ok=True)
        lut=(textures/'shade.vtf').read_bytes()
        if lut[:4]!=b'VTF\0' or struct.unpack_from('<HH',lut,16)!=(256,16):
            raise ValueError('卡通光照贴图生成失败')
        warp=f' "$lightwarptexture" "models/bpl4d2/{slot}/shade"\n'
    if 'ink' in kinds:
        # A tiny opaque swatch avoids sampling the colour atlas on the
        # inverted head shell. Default backface culling is essential.
        header=struct.pack('<BBB5xHHHHBB',0,0,2,0,0,16,16,24,32)
        (folder/'ink.tga').write_bytes(header+look.ink_pixels())
        (folder/'ink.txt').write_text('nomip 1\nnolod 1\nnocompress 1\n',encoding='ascii')
        run(folder,[BIN/'vtex.exe','-nopause','-nop4','-game',folder/'game',
                    '-outdir',textures,folder/'ink.tga'],'ink')
        (textures/'ink.pwl.vtf').unlink(missing_ok=True)
        if (textures/'ink.vtf').read_bytes()[:4]!=b'VTF\0':
            raise ValueError('描边纹理生成失败')
    for kind in kinds:
        if kind=='ink':
            (textures/'ink.vmt').write_text(look.outline_material(slot),encoding='ascii')
            continue
        extra={'body':'','cutout':' "$alphatest" "1"\n "$alphatestreference" "0.42"\n "$nocull" "1"\n',
               'glass':' "$translucent" "1"\n "$nocull" "1"\n'}[kind]
        vmt=('"VertexLitGeneric"\n{\n'+f' "$basetexture" "models/bpl4d2/{slot}/atlas"\n'
             ' "$halflambert" "1"\n'+warp+extra+'}\n')
        (textures/(kind+'.vmt')).write_text(vmt,encoding='ascii')
    return dict(size=struct.unpack_from('<HH',raw,16),mips=raw[56],materials=kinds,
                atlas_bytes=len(raw),texture_format={13:'DXT1',15:'DXT5'}.get(struct.unpack_from('<I',raw,52)[0],'other'))


def glove_material(folder,addon,slot):
    dest=addon/'materials/models/bpl4d2'/slot
    (folder/'gloves.txt').write_text('nomip 0\nnolod 0\n',encoding='ascii')
    run(folder,[BIN/'vtex.exe','-nopause','-nop4','-game',folder/'game',
                '-outdir',dest,folder/'gloves.tga'],'gloves-vtex')
    (dest/'gloves.pwl.vtf').unlink(missing_ok=True)
    raw=(dest/'gloves.vtf').read_bytes()
    if (raw[:4]!=b'VTF\0' or struct.unpack_from('<HH',raw,16)!=(2048,2048)
            or raw[56]<2 or struct.unpack_from('<I',raw,52)[0]!=13):
        raise ValueError('手臂贴图格式错误')
    (dest/'gloves.vmt').write_text('"VertexLitGeneric"\n{\n'
        f' "$basetexture" "models/bpl4d2/{slot}/gloves"\n "$halflambert" "1"\n}}\n',encoding='ascii')
    return len(raw)


def compile_model(folder,role,adjust_clothing=True,character=None,*,variant=False):
    bones=prepare(KIT,role,folder,character)
    game=folder/'game'
    game.mkdir()
    shutil.copyfile(GAME/'left4dead2/gameinfo.txt',game/'gameinfo.txt')
    kinds=set()
    plans=[]
    path='models/survivors/survivor_'+ROLES[role]+'.mdl'
    reference=read_files(GAME,[path])[path]
    for level in range(3):
        with np.load(folder/f'mesh{level}.npz') as archive:
            data=dict(archive)
        if level==0:
            outline=bool(np.any(data['slots']=='ink'))
        look.neutral_mouth(data,outline)
        look.clean(data)
        if level==0:
            # A sparse LOD can lose a small skin patch. Keep the same fit at all distances.
            exposed=exposed_shoulders(data)
        fitted=fit(data,bones,adjust_clothing,exposed=exposed)
        if level==0:
            src=dict(zip(data['names'],data['joints']))
            dst={key:bones[value][3][:3,3] for key,value in humanoid().items() if key in src}
            scale,rot,_=body_frame(src,dst)
            body_fit=dict(uniform_scale=scale,relative_to_hip_scale=scale*src['Hips'][2]/dst['Hips'][2],
                          pitch_degrees=float(np.degrees(np.arctan2(rot[2,1],rot[2,2]))))
            (folder/'proportions.json').write_text(json.dumps(body_fit),encoding='utf8')
            if not variant: progress(41,'检查跨步、下蹲、救援、前伸和屈肘抬膝时的衣物交叉')
            variants,report=motion.evaluate(data,bones,fitted)
            (folder/'motion.json').write_text(json.dumps(report),encoding='utf8')
        motions={}
        if 'controls' in data:
            fitted=look.secondary(data,bones,fitted,level,plans)
            if level==0:
                motions=look.write_face(folder,reference,data,fitted,plans,rot.T*scale)
        kinds.update(write_mesh(folder/f'model{level}.smd',data,bones,*fitted))
        if level==0:
            face_keys=list(motions)
            np.savez(folder/'preview.npz',xyz=variants.pop('bind'),**variants,faces=data['faces'],uv=data['uv'],
                     normals=fitted[1],slots=data['slots'],eye_vertices=data['eye_vertices'],**motions)
    if not variant: progress(48,'使用 L4D2 官方工具编译模型和碰撞')
    if character:
        from rigs import align_attachments, declare_sequences, sequence_labels
        if role in ('Francis','Louis'):
            shared=read_files(GAME,['models/survivors/'+kind+'_biker.mdl' for kind in ('anim','gestures')])
            declare_sequences(folder/'survivor.qc',reference,shared.values())
    run(folder,[BIN/'studiomdl.exe','-game',game,'-nop4','survivor.qc'],'compile')
    model=game/'models/survivors'/((character or 'survivor_'+ROLES[role])+'.mdl')
    compiled=model.read_bytes()
    if 'controls' in data:
        if struct.unpack_from('<I',compiled,276)[0]!=len(face_keys):
            raise ValueError('口型规则未正确编译')
        if face_keys and struct.unpack_from('<I',compiled,268)!=struct.unpack_from('<I',reference,268):
            raise ValueError('表情控制器数与对应角色不匹配')
    if character:
        aligned=align_attachments(compiled,reference)
        if sequence_labels(aligned)[1:]!=sequence_labels(reference)[1:]:
            raise ValueError('角色动作索引不一致 '+role)
        model.write_bytes(aligned)
    return sorted(kinds)


def icon_textures(folder, addon, role):
    names=portraits.names(role,ROLES[role])
    target=addon/'materials/vgui'
    target.mkdir(parents=True)
    temp=folder/'icons'
    temp.mkdir()
    for key in names:
        flags='nomip 1\nnolod 1\nnonice 1\n'
        if key=='incap':
            flags+='nocompress 1\n'
        (folder/(key+'.txt')).write_text(flags,encoding='ascii')
    run(folder,[BIN/'vtex.exe','-nopause','-nop4','-game',folder/'game','-outdir',temp,
                *(folder/(k+'.tga') for k in names)],'portraits')
    entries={}
    for key,name in names.items():
        file=temp/(key+'.vtf')
        header=file.read_bytes()[:64]
        if (header[:4]!=b'VTF\0' or struct.unpack_from('<HH',header,16)!=portraits.SIZES[key]
                or (struct.unpack_from('<I',header,20)[0] & 768)!=768):
            raise ValueError('头像尺寸或纹理标志不匹配 '+name)
        if key=='incap' and not struct.unpack_from('<I',header,20)[0]&0x3000:
            raise ValueError('倒地头像丢失透明通道')
        dest=target/(name+'.vtf')
        shutil.copyfile(file,dest)
        entries[key]=dest.relative_to(addon).as_posix()
    return entries


def check_role(game,role,mdl):
    """Catch a valid compiled mesh linked to the wrong animation set."""
    path='models/survivors/survivor_'+ROLES[role]+'.mdl'
    original=read_files(game,[path])[path]
    def links(data):
        return sorted(set(p.decode('ascii') for p in re.findall(
            rb'models/survivors/(?:anim|gestures)_[a-z0-9_]+\.mdl',data.lower().replace(b'\\',b'/'))))
    expected=links(original)
    if not expected or expected!=links(mdl):
        raise ValueError('角色动作引用与原版不一致 '+role)
    return expected


def stage_model(folder,role,kinds,icons=True,first_person=None,character=None):
    slot=ROLES[role]
    addon=folder/'model'
    models=addon/'models/survivors'
    models.mkdir(parents=True)
    prefix=character or 'survivor_'+slot
    for ext in ['mdl','phy','dx90.vtx','vvd']:
        file=folder/'game/models/survivors'/(prefix+'.'+ext)
        if not file.stat().st_size:
            raise ValueError("模型文件为空")
        shutil.copy2(file,models)
    mdl=(models/(prefix+'.mdl')).read_bytes()
    vvd=(models/(prefix+'.vvd')).read_bytes()
    if mdl[:4]!=b'IDST' or vvd[:4]!=b'IDSV' or mdl[8:12]!=vvd[8:12] or struct.unpack_from('<I',vvd,12)[0]!=3:
        raise ValueError("编译模型或 LOD 校验失败")
    if (models/(prefix+'.dx90.vtx')).read_bytes()[16:20]!=mdl[8:12] or (models/(prefix+'.phy')).read_bytes()[12:16]!=mdl[8:12]:
        raise ValueError('模型与网格、碰撞文件的版本不一致')
    if first_person and not character:
        arms.include(folder,addon,first_person)
        kinds=sorted(set(kinds).union(first_person['materials']))
    info=materials(folder,addon,character or slot,kinds)
    info['animations']=check_role(GAME,role,mdl)
    if character and first_person and first_person['compact']:
        first_person['texture_bytes']=glove_material(folder,addon,character)
    info['arms']=first_person
    info["portraits"]=icon_textures(folder,addon,role) if icons else {}
    info.update(bones=struct.unpack_from('<I',mdl,156)[0],lod_vertices=struct.unpack_from('<3I',vvd,16))
    info['ui_texture_bytes']=sum((addon/path).stat().st_size for path in info['portraits'].values())
    info['mesh_bytes']=sum(f.stat().st_size for f in (addon/'models').rglob('*') if f.is_file())
    return info


def blender(folder,script,*args,blend=None):
    command=[BLENDER,'--factory-startup','-b','--disable-autoexec']
    if blend:
        command.append(blend)
    run(folder,[*command,'--python-exit-code','1','-P',ROOT/'src'/(script+'.py'),
                '--',folder,*args],script,timeout=1200)


def build(args):
    started=time.monotonic()
    args.name=actions.display_name(args.name)
    args.file_label=actions.filename_label(args.name,args.english_name,'mbcs' if os.name=='nt' else None)
    if args.number:
        if not args.name:
            raise ValueError('独立角色需要填写角色名')
        if args.keep_original and args.voice!='off':
            raise ValueError('独立角色支持动作语音或仅模型，不能替换共用的原版反应语音')
        args.icons=args.friendly_fire=False
    outroot=ROOT/'output'
    outroot.mkdir(exist_ok=True)
    (ROOT/'work').mkdir(exist_ok=True)
    label=f'BP{args.number:02}' if args.number else args.role
    dest=outroot/(datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'-'+label)
    with tempfile.TemporaryDirectory(prefix='job-',dir=ROOT/'work') as d:
        stage=Path(d)
        out=stage/'result'
        out.mkdir()
        cache=reuse.Cache(ROOT/'work'/'reuse-v1',getattr(args,'rebuild',False))
        try:
            meta=build_model(args,stage,out,cache)
        finally:
            cache.trim()
        meta.update(reused=cache.hits,seconds=round(time.monotonic()-started,2))
        meta.update(version=VERSION,slot=ROLES[args.role],display_name=args.name,number=args.number,
                    english_name=args.english_name)
        meta['sha256']={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(out.glob('*.vpk'))}
        (out/'report.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf8')
        out.rename(dest)
    progress(100,str(dest))
    return 2 if any(k in meta for k in ('audio_error','server_error','hands_error')) else 0


def build_model(args,stage,out,cache):
    character=actions.CHARACTERS[args.number-1] if args.number else None
    source=blend=args.blend.resolve()
    if source.suffix.lower() not in ('.json','.blend') or not source.is_file():
        raise ValueError("请选择蓝色协议 JSON 存档或 .blend 文件")
    tools=[BLENDER,KIT,GAME/'left4dead2/gameinfo.txt',*(BIN/(n+'.exe') for n in ['studiomdl','vtex','vpk'])]
    for p in tools:
        if not p.is_file():
            raise FileNotFoundError(str(p))
    origin={'source':source.name}
    scripts=None
    if source.suffix.lower()=='.json':
        import save_bridge
        digest, (appearance, (slot, title))=save_bridge.selected(source,args.character,args.save_sha256)
        scripts=save_bridge.prepare_environment()
        origin.update(source_slot=slot,source_sha256=digest)
        # Verify the entire selected save above, but a sibling's edits should
        # not invalidate the current character when the queue is reopened.
        identity=reuse.key(appearance,slot,title)
    elif getattr(args,'character',None) is not None or getattr(args,'save_sha256',None):
        raise ValueError('只有 JSON 存档支持角色编号和存档校验')
    else:
        identity=reuse.digest(source)
    import handpack
    shared=handpack.shared_pack() if args.arms else None
    speaker=None if character else ('teengirl' if args.role=='Zoey' else ROLES[args.role])
    progress(2,'核对角色和本机资源')
    try:
        inputs,voice_inputs=reuse.inputs(ROOT,GAME,tools,scripts,args.voice,speaker)
    except OSError:
        cache.enabled=False
        inputs=voice_inputs=None
    body_key=reuse.key(inputs,identity,args.number,args.role,args.quality,args.style,args.clothing)
    visual_key=reuse.key(body_key,args.arms,bool(shared),args.icons)
    audio_key=reuse.key(voice_inputs,character or ROLES[args.role],args.voice_gain,args.friendly_fire,args.keep_original)
    shared_path=ROOT/'output'/handpack.SHARED
    result_key=reuse.key(visual_key,args.name,args.english_name,args.voice,
                         audio_key if args.voice!='off' else None,reuse.digest(shared_path) if shared else None)
    meta=cache.load('result',result_key,out)
    if meta is not None:
        progress(98,'复用完整角色包，已校验全部文件')
        meta.update(origin)
        return meta

    work=stage/'assets'
    work.mkdir()
    # A cached preview does not include the source meshes. If the rig
    # snapshot was evicted, resume at the body stage to rebuild all slots.
    have_rigs=bool(character) and cache.load('rigs',body_key,work) is not None
    meta=cache.load('visual',visual_key,work) if not character or have_rigs else None
    if meta is None:
        body=cache.load('body',body_key,work)
        if body is None:
            if scripts:
                progress(3,f'读取存档中的第 {slot} 个角色，组装外观与服装')
                blender(stage,'save_bridge',scripts,source,str(slot),digest)
                blend=stage/'input.blend'
            work,meta,kinds=bake_body(args,work,blend,character)
            # A retry may switch to a nested stage and a different mesh.
            have_rigs=False
            if (work/'rigs').is_dir():
                shutil.rmtree(work/'rigs')
            if 'rigs' in cache.hits:
                cache.hits.remove('rigs')
            keep=['mesh0.npz','mesh1.npz','mesh2.npz','hands-source.npz','preview.npz',
                  'atlas.tga','portrait-source.tga','game/gameinfo.txt','game/models/survivors']
            cache.save('body',body_key,work,[work/n for n in keep],dict(meta=meta,kinds=kinds))
        else:
            progress(52,'复用三档模型、烘焙贴图和主骨架')
            meta,kinds=body['meta'],body['kinds']
        prepare_visual(args,work,character,shared,meta,kinds)
        if 'hands_error' not in meta:
            keep=['model','renders','icons','game/models/weapons']
            cache.save('visual',visual_key,work,[work/n for n in keep],meta)
    else:
        progress(74,'复用模型、手臂和预览')
    for image in (work/'renders').iterdir():
        image.rename(out/image.name)
    if shared:
        meta['shared_hands']=handpack.SHARED
        if not character:
            (out/'Shared').mkdir()
            shutil.copyfile(shared_path,out/'Shared'/handpack.SHARED)
    first_person=meta['model']['arms']
    stage=work
    meta['audio']=None
    if args.voice!='off':
        progress(82,'本地解析语音事件并匹配原版采样长度')
        try:
            # Keep incomplete audio isolated until all checks have passed.
            audio=stage/'audio'
            code=voice_code(meta,args.voice)
            token=reuse.key(audio_key,code)
            audio.mkdir()
            stats=cache.load('voice',token,audio)
            if stats is None:
                stats=build_voice(GAME,character or ROLES[args.role],stage/'bank',audio,code,
                                  args.friendly_fire,args.voice_gain,not args.keep_original)
                validate_payload(audio,args.role,stats,character)
                if not stats.get('action_warning'):
                    cache.save('voice',token,audio,audio.iterdir(),stats)
            else:
                progress(84,'复用已校验的语音')
                validate_payload(audio,args.role,stats,character)
            for name in ('sound','scripts'):
                if (audio/name).exists():
                    (audio/name).rename(stage/'model'/name)
            meta['audio']=dict(stats,integrated=True)
        except Exception as exc:
            for name in ('sound','scripts'):
                path=stage/'model'/name
                if path.exists():
                    shutil.rmtree(path)
            meta['audio_error']=str(exc)
            print('语音失败，已保留模型包。'+str(exc),flush=True)
    progress(89 if character else 96,'合并并逐项校验角色 VPK')
    output=out/actions.vpk_filename(args.role,args.file_label,args.number)
    meta['filename']=output.name
    package(stage,stage/'model',output,args.role,meta['audio'],character,args.name)
    meta['model']['vpk_bytes']=output.stat().st_size
    if character:
        if (first_person or shared) and 'hands_error' not in meta:
            try:
                compiled=None if shared else stage/'game'/first_person['path']
                meta['hands_part']=handpack.write_part(output,compiled,out,icons=stage/'icons')
            except Exception as exc:
                meta['hands_error']=str(exc)
                print('独立手臂失败，已保留角色包。'+str(exc),flush=True)
        import rigs
        if have_rigs:
            progress(94,'复用七套附加动作，更新模型引用')
            meta['rigs_part']=rigs.bundle(output,args.role,stage/'rigs',out)
        else:
            meta['rigs_part']=rigs.compile_set(output,stage,args.role,args.clothing,out)
            assets=(stage/'rigs').glob('*/game/models/survivors')
            cache.save('rigs',body_key,stage,assets,{})
        meta['character_model']=f'models/survivors/{character}.mdl'
        meta['server']=dict(path=output.name,shared=True,bytes=output.stat().st_size,
                            sha256=hashlib.sha256(output.read_bytes()).hexdigest())
    elif meta['audio'] and meta['audio'].get('actions'):
        progress(98,'生成自建专服语音包，校验脚本和音频')
        try:
            meta['server']=package_server(stage,stage/'model',out,args.role,meta['audio'],args.file_label)
        except Exception as exc:
            shutil.rmtree(out/'server',ignore_errors=True)
            meta['server_error']=str(exc)
            print('专服包生成失败，已保留玩家完整包。'+str(exc),flush=True)
    if not any(k in meta for k in ('audio_error','server_error','hands_error')) and not (meta['audio'] or {}).get('action_warning'):
        cache.save('result',result_key,out,out.iterdir(),meta)
    meta.update(origin)
    return meta


def bake_body(args,stage,blend,character):
    progress(8,'读取模型、恢复绑定姿势并烘焙图集')
    # Keep the source mesh available when switching hand modes later.
    hands=['hands'] if character or args.quality=='high' else []
    blender(stage,'bake',args.quality,args.style,*hands,blend=blend)
    meta=json.loads((stage/'mesh.json').read_text())
    meta.update(role=args.role,quality=args.quality)
    progress(36,'适配 '+args.role+' 骨架和三档 LOD')
    retries=('compact','low',None)
    if args.quality=='high':
        retries=('tight',None) if meta['compact_mesh'] else ('compact','tight',None)
    for retry in retries:
        try:
            kinds=compile_model(stage,args.role,args.clothing,character)
            break
        except RuntimeError as exc:
            if not retry or args.quality=='low' or 'too many verts' not in str(exc).lower():
                raise
            # High detail always retains its atlas and separate hand geometry.
            quality='low' if retry=='low' else args.quality
            progress(38,'顶点超限，保留贴图精度并精简模型' if retry!='low' else '顶点仍超限，切换轻量模式')
            stage=stage/retry
            stage.mkdir()
            blender(stage,'bake',quality,args.style,retry,*hands,blend=blend)
            meta=json.loads((stage/'mesh.json').read_text())
            meta.update(role=args.role,quality=quality,requested_quality=args.quality)
    meta['clothing_adjusted']=args.clothing
    meta['body_fit']=json.loads((stage/'proportions.json').read_text(encoding='utf8'))
    meta['pose_checks']=json.loads((stage/'motion.json').read_text(encoding='utf8'))
    return stage,meta,kinds


def prepare_visual(args,stage,character,shared,meta,kinds):
    first_person=None
    if args.arms and not shared:
        progress(58,'精简联机手臂，烘焙专用手套贴图' if character else '适配第一人称手臂和手指')
        try:
            first_person=arms.compile_arms(GAME,stage,args.role,BIN/'studiomdl.exe',run,
                                           high=bool(character) or meta['quality']=='high',
                                           compact=blender if character else None)
        except Exception as exc:
            if not character:
                raise
            meta['hands_error']=str(exc)
            progress(60,'手臂未生成，继续制作独立模型')
    (stage/'renders').mkdir()
    progress(65,'生成角色与头像预览' if args.icons else '生成角色预览')
    blender(stage,'preview',stage/'renders/preview.png','icons' if args.icons or (character and (first_person or shared)) else 'model',*(['arms'] if first_person else []),
            *(['detail'] if first_person and first_person['high_detail'] else []),
            *(['lighting'] if args.style=='toon' else []))
    progress(72,'转换材质并验证角色资源')
    meta['model']=stage_model(stage,args.role,kinds,args.icons,first_person,character)
    if character and (first_person or shared):
        import handpack
        try:
            handpack.render_panels(stage,GAME,BIN,run)
        except Exception as exc:
            meta['hands_error']=str(exc)
            progress(75,'状态头像失败，保留独立角色包')



if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('blend',type=Path,metavar='SAVE_OR_BLEND')
    parser.add_argument('--character',type=int,help='JSON 存档内的角色序号，从 1 开始')
    parser.add_argument('--save-sha256',help='校验选择时的存档，防止导错角色')
    parser.add_argument('--name',default='',help='游戏显示名，默认也用于 VPK 文件名，独立角色必填')
    parser.add_argument('--english-name',default='',help='仅用于 VPK 文件名的英文名，如 QingLan，不改游戏显示名')
    parser.add_argument('--number',type=int,choices=range(1,33),help='独立角色编号 1–32，不填则替换原版幸存者')
    parser.add_argument('--keep-original',action='store_true',help='保留对白，仅替换反应，不加入动作脚本')
    parser.add_argument('--friendly-fire',action='store_true',help='用受击短音替换队友误伤抱怨')
    parser.add_argument('--voice-gain',type=int,choices=[0,8,12],default=DEFAULT_GAIN_DB,help='角色语音增益（dB），默认 +12，自动限制峰值')
    parser.add_argument('--role',choices=list(ROLES),default='Zoey')
    parser.add_argument('--quality',choices=['low','balanced','high'],default='balanced')
    parser.add_argument('--style',choices=['toon','base'],default='toon')
    parser.add_argument('--no-clothing-fit',dest='clothing',action='store_false')
    parser.add_argument('--no-arms',dest='arms',action='store_false')
    parser.add_argument('--no-icons',dest='icons',action='store_false')
    parser.add_argument('--voice',default='auto',choices=['auto','off']+[f'AV{g}0{i}' for g in 'FM' for i in range(1,7)])
    parser.add_argument('--rebuild',action='store_true',help='忽略已有导出缓存并重新生成')
    args=parser.parse_args()
    try:
        sys.exit(build(args))
    except Exception as exc:
        print("导出失败 "+str(exc),file=sys.stderr)
        sys.exit(1)
