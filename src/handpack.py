"""Optional local first-person layer. Keep installed base meshes out of shareable kits."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import tempfile
import zipfile
import zlib

import numpy as np
import arms
import stock
import sync_server

ROOT=Path(__file__).resolve().parents[1]
FORMATS=('.mdl','.vvd','.dx90.vtx')
MAT='models/bp_hands/'
STOCK_TEXTURES=dict(Zoey='teenangst/zoey_color',Bill='namvet/bill_color',
    Francis='biker/francis_color',Louis='manager/louis_color',Rochelle='producer/producer_body_color',
    Ellis='mechanic/mechanic_body_color',Nick='gambler/gambler_body',Coach='coach/coach_body_color')


def require(ok,what):
    if not ok:
        raise ValueError('第一人称包校验失败 · '+what)


def integer(b,p):
    return struct.unpack_from('<i',b,p)[0]


def put(b,p,*values):
    struct.pack_into('<'+'i'*len(values),b,p,*values)


def names(m):
    result={}
    for i in range(integer(m,156)):
        p=integer(m,160)+216*i
        start=p+integer(m,p)
        result[m[start:m.index(0,start)].decode('ascii').lower()]=i
    return result


def layout(m,v,t):
    # Support the single-body, one-LOD arm format emitted by the L4D2 tools.
    require(m[:4]==b'IDST' and integer(m,4)==49 and v[:4]==b'IDSV' and integer(t,0)==7
            and m[8:12]==v[8:12]==t[16:20],'MDL / VVD / VTX')
    require(integer(m,232)==integer(m,204)==integer(m,220)==integer(m,224)==1,'模型需为单材质手臂')
    body=integer(m,236)
    mdl=body+integer(m,body+12)
    mesh=mdl+integer(m,mdl+76)
    n=integer(v,16)
    require(integer(m,mdl+72)==integer(m,body+4)==1 and integer(m,mesh+16)==0 and
            n==integer(m,mesh+8)==integer(m,mdl+80) and 0<n<=60000,'顶点或网格')
    require(integer(v,12)==1 and integer(v,48)==0 and integer(v,56)==64 and
            integer(v,60)==64+48*n and len(v)==64+64*n,'不支持此 VVD 布局')
    require(struct.unpack_from('<4i',t,28)==(1,36,1,8) and
            struct.unpack_from('<4i',t,44)==(1,8,1,12) and
            struct.unpack_from('<ii',t,64)==(1,9) and t[97]&2 and
            integer(t,integer(t,24))==0,'不支持此 VTX 布局')
    return mdl,mesh,n


def remap(data,base):
    m,v,t=data
    _,mesh,n=layout(m,v,t)
    rig=arms.skeleton(base)
    for name,bone in arms.skeleton(m).items():
        require(name in rig and np.allclose(bone[3],rig[name][3],atol=.002),'绑定姿势不匹配')
    table=names(base)
    lut=np.array([table[s] for s in names(m)],dtype='uint8')
    vertex=bytearray(v[64:64+n*48])
    rows=np.frombuffer(vertex,dtype='u1').reshape(-1,48)
    require(np.isin(rows[:,15],[1,2,3]).all(),'权重数量')
    for j in range(3):
        mask=rows[:,15]>j
        rows[mask,12+j]=lut[rows[mask,12+j]]
        rows[~mask,12+j]=0
    # Hardware palette indices in strip vertices stay local. The strip bone
    # state changes refer to the MDL skeleton, just like the VVD bone indices.
    group=bytearray(t[73:])
    for j in range(integer(group,16)):
        strip=integer(group,20)+27*j
        for k in range(integer(group,strip+19)):
            off=strip+integer(group,strip+23)+8*k+4
            old=integer(group,off)
            if old!=-1:
                require(0<=old<len(lut),'骨骼调色板')
                put(group,off,int(lut[old]))
    return m[mesh:mesh+116],vertex,v[64+n*48:],group,n


def merge(original,roles,role):
    m,v,t=original
    model,mesh,n=layout(m,v,t)
    slots=[('base_'+role.lower(),m[mesh:mesh+116],v[64:64+n*48],v[64+n*48:],t[73:],n)]
    for slot,data in roles.items():
        slots.append(('bp%02d'%slot,*remap(data,m)))
    total=sum(row[-1] for row in slots)
    require(total<=60000,f'{role} 共 {total} 顶点，降低手臂精度或减少第一人称名单。第三人称名单可保持不变')
    count=len(slots)
    # Leave the local skeleton, attachments, sequences and stock vertex data
    # intact. All newly allocated MDL offsets point to the appended tables.
    a=bytearray(m)
    meshes=len(a)
    tex=meshes+116*count
    skin=tex+64*count
    folder=(skin+2*count+3)&~3
    a.extend(bytes(folder+4-len(a)))
    put(a,204,count,tex,1,folder,count,1,skin)
    put(a,folder,len(a))
    a.extend(MAT.replace('/','\\').encode()+b'\0')
    put(a,model+72,count,meshes-model,total)
    off=0
    for j,(title,desc,vertex,tangents,group,size) in enumerate(slots):
        h=meshes+116*j
        a[h:h+116]=desc
        put(a,h,j,model-h,size,off)
        put(a,h+32,j)
        put(a,h+48,0)
        put(a,tex+64*j,len(a)-(tex+64*j))
        a.extend(title.encode()+b'\0')
        struct.pack_into('<H',a,skin+2*j,j)
        off+=size
    a.extend(bytes(-len(a)%4))
    put(a,76,len(a))
    b=bytearray(v[:64])
    put(b,16,*([total]*8))
    put(b,60,64+48*total)
    b.extend(b''.join(row[2] for row in slots))
    b.extend(b''.join(row[3] for row in slots))
    c=bytearray(t[:64])+bytearray(count*9)
    put(c,52,count)
    put(c,24,integer(t,24)+9*(count-1))
    for j,row in enumerate(slots):
        h=64+9*j
        put(c,h,1,len(c)-h)
        c[h+8]=t[72]
        c.extend(row[4])
    checksum=struct.pack('<I',zlib.crc32(b,zlib.crc32(c)))
    a[8:12]=b[8:12]=c[16:20]=checksum
    return bytes(a),bytes(b),bytes(c)



def render_panels(stage,game,bin_dir,run):
    dest=stage/'icons'
    dest.mkdir(exist_ok=True)
    for key in ('hud','incap'):
        (stage/(key+'.txt')).write_text('nomip 1\nnolod 1\nnonice 1\n',encoding='ascii')
    run(stage,[bin_dir/'vtex.exe','-nopause','-nop4','-game',stage/'game','-outdir',dest,
               stage/'hud.tga',stage/'incap.tga'],'panels')


def panel_texture(frames,down):
    # One mip, frame zero is read from the player's own archives.
    size=32768 if down else 8192
    w=256 if down else 128
    fmt=15 if down else 13
    header=bytearray(80)
    struct.pack_into('<4sIIIHHIHH',header,0,b'VTF\0',7,2,80,w,128,8960 if down else 768,len(frames),0)
    struct.pack_into('<fIBiBBH',header,48,1.,fmt,1,-1,0,0,1)
    for f in frames:
        require(f[:4]==b'VTF\0' and len(f)>=size+80 and integer(f,52)==fmt and
                struct.unpack_from('<HH',f,16)==(w,128),'状态头像格式')
    return bytes(header)+b''.join(f[-size:] for f in frames)


def decoder(period,radix):
    # x = 512 + local hand index + 8 * sum(frame[j]*5**j).
    # Bias to the centre of a digit before taking its fractional part.
    fields=[' "$bpraw" "200.0"',' "$bpoffset" "511.5"',f' "$bpperiod" "{period}.0"',
            f' "$bpradix" "{radix}.0"',' "$bpwork" "0.0"',' "$bpactive" "512.0"']
    ops=['  ConVar { convar "sv_rollspeed" resultVar "$bpraw" }',
         '  Subtract { srcVar1 "$bpraw" srcVar2 "$bpoffset" resultVar "$bpwork" }',
         '  Divide { srcVar1 "$bpwork" srcVar2 "$bpperiod" resultVar "$bpwork" }',
         '  Frac { srcVar1 "$bpwork" resultVar "$bpwork" }',
         '  Multiply { srcVar1 "$bpwork" srcVar2 "$bpradix" resultVar "$bpwork" }',
         '  LessOrEqual { srcVar1 "$bpactive" srcVar2 "$bpraw" lessEqualVar "$bpwork" greaterVar "$bpzero" resultVar "$bpvalue" }']
    return fields,ops


def panel_material(stem,j,count):
    fields,ops=decoder(8*5**(j+1),5)
    base=['"UnlitGeneric"','{',f' "$basetexture" "vgui/{stem}"',' "$translucent" "1"',
          ' "$vertexcolor" "1"',' "$vertexalpha" "1"',' "$ignorez" "1"',' "$no_fullbright" "1"',
          ' "$frame" "0"',' "$bpzero" "0.0"',' "$bpvalue" "0.0"',' "$choice" "0.0"']
    ops.append('  Equals { srcVar1 "$bpzero" resultVar "$choice" }')
    for n in range(1,count+1):
        fields.append(f' "$number{n}" "{n}.0"')
        ops.append(f'  LessOrEqual {{ srcVar1 "$number{n}" srcVar2 "$bpvalue" lessEqualVar "$number{n}" greaterVar "$choice" resultVar "$choice" }}')
    lines=base+fields+[' Proxies',' {']+ops+['  Equals { srcVar1 "$choice" resultVar "$frame" }',' }','}']
    return ('\n'.join(lines)+'\n').encode('ascii')


def material(texture,numbers,stock_layer,encoded=False):
    # The stock layer is visible for every value except this pack's exact
    # selections. Selecting a number not installed locally keeps stock arms.
    lines=['"VertexLitGeneric"','{',f' "$basetexture" "{texture}"',
           ' "$halflambert" "1"', ' "$alphatest" "1"', ' "$alphatestreference" "0.50"',
           ' "$alpha" "1"' if stock_layer else ' "$alpha" "0"',
           ' "$bpvalue" "200.0"', ' "$bpzero" "0.0"', ' "$bpone" "1.0"',
           ' "$bptest" "0.0"',' "$bpvisible" "0.0"']
    for n in numbers:
        if encoded:
            lines += [f' "$lo{n}" "{n}.25"',f' "$hi{n}" "{n}.75"']
            continue
        lines += [f' "$lo{n}" "{200+n-.01:.3f}"',f' "$hi{n}" "{200+n+.01:.3f}"']
    fields,ops=decoder(8,8) if encoded else ([],['  ConVar { convar "sv_rollspeed" resultVar "$bpvalue" }'])
    lines+=fields+[' Proxies',' {']+ops
    initial,match=('$bpone','$bpzero') if stock_layer else ('$bpzero','$bpone')
    lines.append(f'  Equals {{ srcVar1 "{initial}" resultVar "$bpvisible" }}')
    for n in numbers:
        lines += [f'  LessOrEqual {{ srcVar1 "$lo{n}" srcVar2 "$bpvalue" lessEqualVar "{match}" greaterVar "$bpvisible" resultVar "$bptest" }}',
                  f'  LessOrEqual {{ srcVar1 "$bpvalue" srcVar2 "$hi{n}" lessEqualVar "$bptest" greaterVar "$bpvisible" resultVar "$bpvisible" }}']
    lines+=['  Equals { srcVar1 "$bpvisible" resultVar "$alpha" }',' }','}']
    return ('\n'.join(lines)+'\n').encode('ascii')


def patch(out,game,header,files,originals,locations,external=None):
    """Share only BP additions and a recipe referencing locally installed data."""
    with zipfile.ZipFile(out,'x',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        lines=[]
        def literal(data):
            if not data: return
            key=hashlib.sha256(data).hexdigest()
            if key not in z.NameToInfo:
                z.writestr(key,data)
            lines.append(key)
        def local(key,start,length):
            for file,pos,size in locations[key]:
                if start>=size:
                    start-=size
                    continue
                use=min(size-start,length)
                lines.append(f'{file.relative_to(game).as_posix()} {pos+start} {use}')
                length-=use
                start=0
                if not length: return
            raise ValueError('缺少本机资源 '+key)
        def changed(key,data,old):
            p=0
            while p<len(old):
                same=data[p]==old[p]
                q=p+1
                while q<len(old) and (data[q]==old[q])==same: q+=1
                if same: local(key,p,q-p)
                else: literal(data[p:q])
                p=q
        literal(header)
        for key,file in sorted(files.items()):
            if external is not None and key in external:
                lines.append(sync_server.digest(file))
                continue
            data=file.read_bytes()
            if key.startswith('materials/vgui/') and key.endswith('.vtf'):
                size=32768 if key.endswith('_incap.vtf') else 8192
                literal(data[:80])
                local(key,len(originals[key])-size,size)
                literal(data[80+size:])
                continue
            if key not in originals:
                literal(data)
                continue
            old=originals[key]
            if key.endswith('.mdl'):
                changed(key,data,old)
                literal(data[len(old):])
            elif key.endswith('.vvd'):
                changed(key,data,old[:64])
                a,b=integer(old,60),integer(data,60)
                local(key,64,a-64)
                literal(data[a:b])
                local(key,a,len(old)-a)
                literal(data[b+len(old)-a:])
            else:
                changed(key,data,old[:64])
                group=64+9*integer(data,52)
                literal(data[64:group])
                local(key,73,len(old)-73)
                literal(data[group+len(old)-73:])
        z.writestr('layout.txt','\n'.join(lines)+'\n')



def hand_texture(model):
    # Legacy components share the body atlas. New ones have their own UVs.
    texture=integer(model,208)
    start=texture+integer(model,texture)
    return 'gloves' if model[start:start+7]==b'gloves\0' else 'atlas'


def fixed_pack(out,slot,asset,data):
    """One local choice, independent of server signals. Use only the BP mesh."""
    model,vertices,strips=data
    layout(*data)
    texture=integer(model,208)
    start=texture+integer(model,texture)
    require(model[start:model.index(0,start)] in (b'body',b'gloves'),'固定手臂缺少适用的材质')
    with tempfile.TemporaryDirectory(dir=out) as folder:
        folder=Path(folder)
        files={}
        def add(name,value):
            path=folder/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(value)
            files[name]=path
        add('addoninfo.txt',('"AddonInfo"\n{\n "addonSteamAppID" "550"\n'
            f' "addonTitle" "BP Hands Fixed {slot:02}"\n "addonVersion" "29"\n'
            ' "addonContent_Survivor" "1"\n "addonContent_Sound" "1"\n}\n').encode('ascii'))
        for role in arms.ROLES:
            key=arms.model_name(role)
            m=bytearray(model)
            m[12:76]=key[7:].encode('ascii').ljust(64,b'\0')
            put(m,integer(m,216),len(m))
            m.extend(f'models\\bpl4d2\\{asset}\\'.encode('ascii')+b'\0')
            m.extend(bytes(-len(m)%4))
            put(m,76,len(m))
            for ext,value in zip(FORMATS,(m,vertices,strips)):
                add(key[:-4]+ext,value)
        stem=f'BP-Hands-Fixed-{slot:02}'
        vpk=folder/(stem+'.vpk')
        sync_server.vpk(vpk,files)
        with zipfile.ZipFile(out/(stem+'.zip'),'x',zipfile.ZIP_DEFLATED) as z:
            z.write(vpk,vpk.name)
            z.writestr('使用说明.txt',f'固定 {slot:02} 号，所有幸存者均显示同一双手。保留对应的 BP Sync 资源包。退出游戏，移走动态包和其他手臂包，只装这一份 VPK 到 left4dead2/addons。固定包不会随 !bp 切换，退出游戏移走即可恢复。')


SHARED='BP-BareHands.vpk'
BARE='materials/models/bpl4d2/bpbarehands/bare'


def shared_pack():
    """Local, optional BP skin only. Never include arbitrary add-on files."""
    path=ROOT/'output'/SHARED
    if not path.is_file():
        return None
    require(path.stat().st_size<=12*1024**2,'共享手模过大')
    assets=dict(stock.single_entries(path))
    assets.pop('addoninfo.txt',None)
    prefixes=[arms.model_name(role)[:-4] for role in arms.ROLES]
    expected={key+ext for key in prefixes for ext in FORMATS}|{BARE+'.vmt',BARE+'.vtf'}
    require(set(assets)==expected,'共享手模需要八个槽位和一套裸手材质')
    tex=assets[BARE+'.vtf']
    require(tex[:4]==b'VTF\0' and len(tex)>=80 and struct.unpack_from('<HH',tex,16)==(1024,1024)
            and integer(tex,52)==13 and BARE[10:].encode() in assets[BARE+'.vmt'],'共享裸手贴图')
    baseline=None
    for key in prefixes:
        m,v,t=[assets[key+ext] for ext in FORMATS]
        require(layout(m,v,t)[2]<=4096 and m[12:76].split(b'\0')[0]==(key[7:]+'.mdl').encode(),'共享手模路径或顶点数')
        signature=(m[:12],m[76:],v,t)
        if baseline is None:
            baseline=signature
        require(signature==baseline,'八个槽位必须使用同一个手模')
    return assets


def build(game,roster,sources,out,player=None,fixed=False,panels=None,client=None,online=False,shared=None):
    """sources maps roster numbers to compiled BP hand MDL, VVD and VTX files."""
    rows={r['number']:r['model'] for r in roster}
    require(sources and set(sources)<=set(rows),'角色编号与分发清单不一致')
    numbers=sorted(sources)
    for n in numbers:
        require(1<=n<=32 and re.fullmatch('bp[a-z2-7]{9}',rows[n]),'角色路径')
    textures={} if shared else {n:f'models/bpl4d2/{rows[n]}/'+hand_texture(sources[n][0]) for n in numbers}
    if player and not shared:
        assets={k for k,_ in stock.single_entries(player)}
        for n in numbers:
            require(f'materials/{textures[n]}.vtf' in assets,'缺少对应角色贴图')
    paths={role:arms.model_name(role)[:-4] for role in arms.ROLES}
    encoded=bool(panels) and set(panels)==set(numbers) and len(numbers)<=4
    frame={n:i+1 if encoded else n for i,n in enumerate(numbers)}
    loc={}
    stock_files={} if shared else stock.read_files(game,[p+ext for p in paths.values() for ext in FORMATS],loc)
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        tmp=Path(tmp)
        files={}
        def add(key,data):
            path=tmp/key
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
            files[key]=path
        if encoded:
            for j,slot in enumerate(arms.ROLES.values()):
                for kind in ('hud','incap'):
                    stem='s_panel_'+slot+('_incap' if kind=='incap' else '')
                    key='materials/vgui/'+stem
                    texture=key+'.vtf'
                    stock_files.update(stock.read_files(game,[texture],loc))
                    add(texture,panel_texture([stock_files[texture]]+[panels[n][kind] for n in numbers],kind=='incap'))
                    add(key+'.vmt',panel_material(stem,j,len(numbers)))
        add('addoninfo.txt',b'"AddonInfo"\n{\n "addonSteamAppID" "550"\n "addonTitle" "BP Sync RC29"\n "addonVersion" "29"\n "addonContent_Survivor" "1"\n "addonContent_Sound" "1"\n}\n')
        if shared:
            for key,data in shared.items():
                add(key,data)
        else:
            for n in numbers:
                add(f'materials/{MAT}bp{n:02}.vmt',material(textures[n],[frame[n]],False,encoded))
            for role,prefix in paths.items():
                original=[stock_files[prefix+ext] for ext in FORMATS]
                merged=merge(original,{n:sources[n] for n in numbers},role)
                print(role,integer(merged[1],16),'vertices')
                for ext,data in zip(FORMATS,merged):
                    add(prefix+ext,data)
                add('materials/'+MAT+'base_'+role.lower()+'.vmt',
                    material('models/survivors/'+STOCK_TEXTURES[role],list(frame.values()),True,encoded))
        external={}
        if client:
            for f in client.rglob('*'):
                if not f.is_file():continue
                key=f.relative_to(client).as_posix()
                if key.split('/')[0] not in ('materials','models','sound'):continue
                require(key not in files,'资源冲突 '+key)
                external[key]=f
            files.update(external)
        target=out/('bp-sync.vpk' if client else 'BP-Hands.vpk')
        header=sync_server.vpk(target,files)
        patch(out/'BP-Hands.data',game,header,files,stock_files,loc,external if online else None)
        with zipfile.ZipFile(out/'BP-Hands.data','a') as z:
            z.writestr('sha256.txt',sync_server.digest(target))
            if online:
                z.writestr('assets.json',json.dumps({k:sync_server.digest(v) for k,v in external.items()},sort_keys=True))
        # A negative frame denotes a HUD-only selector. No per-player
        # hand model or local sleeve digit is needed for the fixed pack.
        selectors={n:(-frame[n] if shared else frame[n]) if encoded else 0 for n in numbers}
        (out/'bp_hands.txt').write_bytes(''.join(f'{n}\t{rows[n]}\t{selectors[n]}\n'
            for n in numbers if encoded or not shared).encode('ascii'))
        if online:
            with zipfile.ZipFile(out/'BP-Hands.data','a') as z:
                z.write(out/'bp_hands.txt','bp_hands.txt')
        print(target.name,sync_server.digest(target))
    if fixed and not shared:
        (out/'Fixed').mkdir()
        for n in numbers:
            fixed_pack(out/'Fixed',n,rows[n],sources[n])


def write_part(package,compiled,out,*,icons=None):
    from fastdl import read_pack,version_model
    slot,_,visual,*_=read_pack(package)
    asset,_=version_model(slot,visual)
    n=int(slot[-2:])
    info=dict(number=n,asset=asset,atlas=hashlib.sha256(visual['materials/models/bpl4d2/'+slot+'/atlas.vtf']).hexdigest())
    if compiled is None:
        info['shared']=SHARED
        data=[]
    else:
        data=[compiled.with_suffix(ext).read_bytes() for ext in FORMATS]
        layout(*data)
        icons=compiled.parents[4]/'icons'
    target=out/f'BP-Hands-{n:02}.zip'
    with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED) as z:
        z.writestr('hands.json',json.dumps(info))
        for kind in ('hud','incap'):
            f=icons/(kind+'.vtf')
            if f.is_file():z.write(f,f.name)
        for ext,value in zip(FORMATS,data):
            z.writestr('hands'+ext,value)
    return target.name


def package(out):
    # The local VPK includes data from this machine. Only distribute the recipe.
    with zipfile.ZipFile(out/'BP-Hands-Players.zip','x',zipfile.ZIP_DEFLATED) as z:
        z.write(ROOT/'sync/BP-Hands.exe','BP-Hands.exe')
        z.write(out/'BP-Hands.data','BP-Hands.data')
        z.write(ROOT/'sync/hands.txt','使用说明.txt')
    dest=out/'server'
    for path,src in [('BP/fastdl/bp_view.smx',ROOT/'fastdl/bp_view.smx'),
                     ('left4dead2/addons/sourcemod/plugins/bp_fastdl.smx',ROOT/'fastdl/bp_view.smx'),
                     ('left4dead2/addons/sourcemod/configs/bp_hands.txt',out/'bp_hands.txt')]:
        (dest/path).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,dest/path)
    with zipfile.ZipFile(out/'BP-Hands-Server.zip','x',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(dest.rglob('*')):
            if path.is_file():
                z.write(path,path.relative_to(dest).as_posix())


def assemble(game,kit,out,hands,player=None,fixed=False,client=None,online=False,packages=None):
    roster=kit if packages else json.loads((kit/'manifest.json').read_text(encoding='utf-8-sig'))['roles']
    shared=shared_pack()
    inputs={}
    panels={}
    from fastdl import read_pack,version_model
    tags={}
    gloves=set()
    for file in (packages or (kit/'BP/models').glob('*.vpk')):
        slot,_,visual,*_=read_pack(file)
        asset,_=version_model(slot,visual)
        if all(f'materials/models/bpl4d2/{slot}/gloves.{ext}' in visual for ext in ('vmt','vtf')):
            gloves.add(int(slot[-2:]))
        tags[int(slot[-2:])]=(asset,hashlib.sha256(visual['materials/models/bpl4d2/'+slot+'/atlas.vtf']).hexdigest())
    for file in hands:
        with zipfile.ZipFile(file) as z:
            require(z.getinfo('hands.json').file_size<=4096,'手臂清单过大')
            info=json.loads(z.read('hands.json'))
            n=info['number']
            require(n not in inputs and n in tags and (info['asset'],info['atlas'])==tags[n] and
                any(x['number']==n and x['model']==info['asset'] for x in roster),'独立包、贴图或编号不一致')
            if 'hud.vtf' in z.namelist() and 'incap.vtf' in z.namelist():
                require(all(z.getinfo(k+'.vtf').file_size<=131072 for k in ('hud','incap')),'头像过大')
                panels[n]={k:z.read(k+'.vtf') for k in ('hud','incap')}
            if shared:
                inputs[n]=None
                continue
            require('shared' not in info,'请把 BP-BareHands.vpk 放回工坊 output 目录')
            require(all(z.getinfo('hands'+ext).file_size<=8*1024*1024 for ext in FORMATS),'手臂文件过大')
            inputs[n]=tuple(z.read('hands'+ext) for ext in FORMATS)
            layout(*inputs[n])
            require((hand_texture(inputs[n][0])=='gloves')==(n in gloves),'手臂贴图与模型不匹配，请重新导出对应角色')
    with tempfile.TemporaryDirectory(dir=out.parent) as d:
        stage=Path(d)/'arms'
        build(game,roster,inputs,stage,player,fixed,panels,client,online,shared)
        if not client:package(stage)
        stage.rename(out)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='为已有的 BP Sync 名单制作独立手臂包')
    parser.add_argument('--game',type=Path,required=True)
    parser.add_argument('--kit',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--player-vpk',type=Path)
    parser.add_argument('--fixed',action='store_true',help='另存每个编号的固定手臂备选包')
    parser.add_argument('hands',nargs='+',type=Path,help='工坊生成的 BP-Hands-NN.zip')
    args=parser.parse_args()
    assemble(args.game,args.kit,args.out,args.hands,args.player_vpk,args.fixed)

def manual(game,roster,packs,addon,temp,result,web,sm):
    from fastdl import read_pack
    parts=[f.with_name('BP-Hands-'+n+'.zip') for f,n in
           ((p,read_pack(p)[0][-2:]) for p in packs)]
    parts=[p for p in parts if p.is_file()]
    if not parts:return None
    dest=temp/'combined'
    assemble(game,roster,dest,parts,client=addon,packages=packs)
    (dest/'bp-sync.vpk').rename(result/'bp-sync.vpk')
    (sm/'configs').mkdir(parents=True,exist_ok=True)
    shutil.copyfile(dest/'bp_hands.txt',sm/'configs/bp_hands.txt')
    web.mkdir(parents=True,exist_ok=True)
    path=web/'BP-Players-Offline.zip'
    with zipfile.ZipFile(path,'x',zipfile.ZIP_STORED) as z:
        z.write(ROOT/'sync/BP-Hands.exe','BP-Combine.exe')
        z.write(dest/'BP-Hands.data','BP-Hands.data')
        z.writestr('single.txt','退出游戏，双击 BP-Combine.exe 选择 left4dead2.exe。移走旧 BP 包，仅安装生成的 bp-sync.vpk。')
    return dict(name=path.name,sha256=sync_server.digest(path),bytes=path.stat().st_size,combined=True)
