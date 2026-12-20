"""Build a complete, offline L4D2 dedicated-server snapshot and a static FastDL site."""
import argparse
import base64
import bz2
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
from urllib.parse import urlsplit

import actions
import delivery
import rigs
from stock import single_entries

ROOT=Path(__file__).resolve().parents[1]
MODEL='models/survivors/'
MATERIAL='materials/models/bpl4d2/'
MANIFEST='scripts/vscripts/bpstudio/'
EXTS=('.mdl','.vvd','.dx90.vtx','.phy')


def base_url(value):
    url=value.strip().rstrip('/')+'/'
    u=urlsplit(url)
    if (not re.fullmatch(r'https?://[A-Za-z0-9.-]+(?::[0-9]+)?(?:/[a-zA-Z0-9_.~-]+)*/',url)
            or '..' in url or not u.hostname or u.port==0 or len(url)>180):
        raise ValueError('请填静态文件目录的 HTTP 或 HTTPS 地址，如 https://cdn.example.com/bp/，不含登录信息、空格或参数')
    return url


def read_pack(path):
    # Input can come from another player's machine. Do not unpack arbitrary paths,
    # evaluate scripts or copy any of the supplied code into the server bundle.
    if path.stat().st_size>256*1024*1024:
        raise ValueError('请选单个独立角色 VPK（最大 256 MiB）')
    files={}
    for key,data in single_entries(path):
        if not re.fullmatch(r'[a-z0-9_./]+',key) or '..' in key or key.startswith('/'):
            raise ValueError('包内路径无效')
        if key.startswith((MODEL,MATERIAL,'sound/bpstudio/',MANIFEST)):
            files[key]=data
    ids=[k for k in actions.CHARACTERS if MANIFEST+k+'.nut' in files]
    if len(ids)!=1:
        raise ValueError('需要独立编号角色包，原版替换、专服包和合并包不能用于自动分发')
    slot=ids[0]
    config=MANIFEST+slot+'.nut'
    text=files[config].decode('utf8').replace('\r\n','\n')
    name=re.match(r'displayName <- "([^"\n]+)"\n',text)
    if not name:
        raise ValueError('缺少角色名')
    title=actions.display_name(name[1])
    groups={}
    for key,value in re.findall(r'^    ([a-z_]+) = (.*),$',text,re.M):
        if key in ('lines','pickup'):
            value=re.sub(r'([a-z0-9_]+) = ',r'"\1":',value)
        groups[key]=json.loads(value)
    if not title or actions.scripts(slot,groups,title)[Path(config)].decode()!=text:
        raise ValueError('角色清单格式不符合工坊输出，请使用原始 VPK')
    clips=actions.allowed_actions(slot,groups)
    for clip in clips:
        if clip.as_posix() not in files:
            raise ValueError('缺少语音 '+clip.name)
    visual={MODEL+slot+ext:files[MODEL+slot+ext] for ext in EXTS}
    for key,data in files.items():
        if re.fullmatch(MATERIAL+slot+r'/[a-z0-9_]+\.(?:vmt|vtf)',key):
            visual[key]=data
    if MATERIAL+slot+'/atlas.vtf' not in visual or not any(k.endswith('.vmt') for k in visual):
        raise ValueError('模型缺少材质或图集')
    return slot,title,visual,groups,{p.as_posix():files[p.as_posix()] for p in clips}


def version_model(slot,visual):
    # Source retains a downloaded path even after the server changes. Keep the
    # compiled model's string offsets fixed while rotating the visual set together.
    digest=hashlib.sha256(b'BP-FastDL-v1')
    for key,data in sorted(visual.items()):
        digest.update(key.encode()+b'\0'+hashlib.sha256(data).digest())
    asset='bp'+base64.b32encode(digest.digest()).decode().lower()[:9]
    old,new=slot.encode(),asset.encode()
    assert len(old)==len(new)
    result={}
    for key,data in visual.items():
        if key.endswith('.mdl'):
            if not data.startswith(b'IDST') or data.count(old)!=2 or (b'survivors/'+old+b'.mdl\0') not in data:
                raise ValueError('模型不是工坊独立角色格式')
            data=data.replace(old,new)
        if key.endswith('.vmt'):
            if (b'models/bpl4d2/'+old+b'/') not in data:
                raise ValueError('材质引用不属于该角色')
            data=data.replace(old,new)
        result[key.replace(slot,asset)]=data
    return asset,result


def trim(groups,limit):
    """Apply the roster's sound budget before sending files to clients."""
    if not limit:
        return groups
    chosen={}
    for key,rows in groups.items():
        if key not in ('pickup','lines') and rows and rows[0] and limit:
            chosen[key]=[[rows[0][0]]]
            limit-=1
    lines=groups.get('lines',{})
    order='gift assist plea comfort praise depart ready cover weak faint boss horde worry why wake sleepy alone'.split()
    for key in dict.fromkeys(order+list(lines)):
        if limit and key in lines:
            chosen.setdefault('lines',{})[key]=lines[key]
            limit-=1
    for key,rows in groups.get('pickup',{}).items():
        if limit and rows:
            chosen.setdefault('pickup',{})[key]=rows[:limit]
            limit-=min(len(rows),limit)
    for key,rows in groups.items():
        if not limit or key in ('pickup','lines'):
            continue
        for i,row in enumerate(rows):
            if not limit or not row:
                break
            if i==0:
                extra=row[1:1+limit]
                chosen[key][0].extend(extra)
                limit-=len(extra)
            else:
                chosen[key].append(row[:limit])
                limit-=min(len(row),limit)
    return chosen


def put(folder,key,data):
    path=folder/key
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(data)


def compact_fire_pool(groups):
    """Keep a single take in each existing fire group without changing other banks."""
    if not groups.get('fire'):
        return groups
    return dict(groups,fire=[row[:1] for row in groups['fire'] if row])


def stage(packs,addon,voice=True,notify=print,*,compact_fire=False):
    # Retain only the voice configuration between packs, not the models or WAV data.
    roster={}
    for file in packs:
        try:
            slot,title,visual,groups,clips=read_pack(file)
        except (ValueError,KeyError,TypeError,IndexError,OSError) as exc:
            raise ValueError(file.name+' · '+str(exc)) from exc
        if slot in roster:
            raise ValueError(f'编号 {slot[-2:]} 重复，请只保留一份。改文件名不会改编号。')
        asset,versioned=version_model(slot,visual)
        notify(f'处理 {slot[-2:]} {title}')
        for key,data in versioned.items():
            if (addon/key).exists():
                raise ValueError('资源路径发生冲突，请更换角色编号')
            put(addon,key,data)
        roster[slot]=(title,asset,file,rigs.stage(file,slot,asset,addon),groups if voice else {})
        del visual,versioned,clips
    banks=sum(bool(values[-1]) for values in roster.values())
    limit=640//banks if banks>4 else 0
    names=[]
    audio=set()
    for slot,(title,asset,file,variants,groups) in sorted(roster.items()):
        # Reduce before budgeting so small rosters keep all non-fire actions.
        selected=trim(compact_fire_pool(groups) if compact_fire else groups,limit)
        targets={p.as_posix() for p in actions.allowed_actions(slot,selected)}
        replacements={}
        if targets:
            for key,data in single_entries(file):
                if key not in targets:
                    continue
                dest='sound/bpstudio/fastdl/'+hashlib.sha256(data).hexdigest()[:24]+'.wav'
                replacements[key[6:]]=dest[6:]
                if dest not in audio:
                    put(addon,dest,data)
                    audio.add(dest)
            if len(replacements)!=len(targets):
                raise ValueError('语音文件在处理时发生变化，请重试')
        files=actions.scripts(slot,selected,title)
        manifest=Path(MANIFEST+slot+'.nut')
        text=files[manifest].decode()
        text=re.sub(r'"(bpstudio/[^"]+\.wav)"',lambda m:'"'+replacements[m[1]]+'"',text)
        files[manifest]=(f'assetKey <- "{asset}"\n'+text).encode()
        for key,data in files.items():
            put(addon,key,data)
        names.append(dict(number=int(slot[-2:]),name=title,model=asset,clips=len(targets)))
        if variants:names[-1]["rigs"]=variants
    if audio:
        put(addon,actions.CACHE,actions.sound_cache(addon,{Path(p) for p in audio}))
    return names


def publish(packs,url,voice=True,notify=print,output=None,*,mode="global",cloud=False,compact_fire=False):
    compact_fire=bool(voice and compact_fire)
    if mode=='sync':
        import sync_kit
        return sync_kit.create(packs,url,voice,notify,output or ROOT/'output',compact_fire=compact_fire)
    import build
    if mode not in ('global','preload','manual'):
        raise ValueError('不支持的分发模式')
    url=delivery.cloud_url(url) if cloud else base_url(url)
    if not 1<=len(packs)<=32:
        raise ValueError('请选择 1–32 个独立角色包')
    if not (build.BIN/'vpk.exe').is_file():
        raise ValueError('请先配置游戏根目录和 Authoring Tools')
    out=output or ROOT/'output'
    out.mkdir(parents=True,exist_ok=True)
    dest=out/('FastDL-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    with tempfile.TemporaryDirectory(dir=out,prefix='.bp-fastdl-') as tmp:
        temp=Path(tmp)
        addon=temp/'bundle'
        result=temp/'result'
        server=result/'server/left4dead2'
        sm=server/'addons/sourcemod'
        web=result/'web'
        roster=stage(packs,addon,voice,notify,compact_fire=compact_fire)
        assets=sorted(k for k in addon.rglob('*') if k.is_file() and
                      k.relative_to(addon).parts[0] in ('models','materials','sound') and k.suffix!='.cache')
        records={}
        for i,path in enumerate(assets):
            key=path.relative_to(addon).as_posix()
            data=path.read_bytes()
            packed=b''
            if mode!='manual':
                if i%50==0:
                    notify(f'压缩网站文件 {i+1}/{len(assets)}')
                packed=bz2.compress(data)
                put(web,key,data)
                put(web,key+'.bz2',packed)
            records[key]=dict(bytes=len(data),bz2=len(packed),sha256=hashlib.sha256(data).hexdigest())
        size=sum(v['bytes'] for v in records.values())
        if size>1900*1024**2:
            raise ValueError('专服包大于 1900 MiB，请降低模型精度或减少角色数')
        plugin='bp_fastdl.smx' if mode=='global' else 'bp_view.smx'
        put(sm,'plugins/bp_fastdl.smx',(ROOT/'fastdl'/plugin).read_bytes())
        flags=' "addonContent_Survivor" "1"\n'
        if any(p['clips'] for p in roster):
            flags+=' "addonContent_Sound" "1"\n'
        client=None
        if mode=='manual':
            notify('生成不含脚本的玩家资源包')
            import handpack
            client=handpack.manual(build.GAME,roster,packs,addon,temp,result,web,sm)
            if not client:
                client=delivery.resource_pack(temp,addon,web,assets,flags,build.write_vpk)
        else:
            put(sm,'configs/bp_fastdl.txt',(str(len(records))+'\n'+'\n'.join(records)+'\n').encode('ascii'))
            put(server,'cfg/bp_fastdl.cfg',f'sv_allowdownload 1\nsv_downloadurl "{url}"\n'.encode('ascii'))
        if mode!='global':
            page=delivery.configure(result,addon,sm,roster,mode,url,client,cloud)
        notify('校验合并专服包')
        vpk=server/'addons/bp-studio-fastdl.vpk'
        build.write_vpk(temp,addon,vpk,'BP Studio FastDL Server',flags)
        summary=dict(version=build.VERSION,url=url,roles=roster,files=records,bytes=size,
                     compressed=sum(v['bz2'] for v in records.values()))
        summary['mode']=mode
        summary['compact_fire']=compact_fire
        if client:
            summary['client']=client
        if mode!='global':
            summary['page']=page
        put(result,'manifest.json',json.dumps(summary,ensure_ascii=False,indent=2).encode())
        guide=(ROOT/'fastdl'/('deploy.txt' if mode=='global' else 'mixed.txt')).read_text(encoding='utf8')
        if mode!='global':
            policy=('自选下载。没有自动分发清单；愿意使用的玩家按网页安装单个资源包。更新后需要换包。' if client else
                    '自动预下载。进服请求资源，开启或关闭显示不影响已有下载。关闭下载后须重连才生效。')
            config=('若之前为 BP 配过 FastDL，移除旧的 exec bp_fastdl.cfg 行并恢复原下载设置。不要关闭其他 MOD 的下载。' if client else
                    '在专服 cfg/server.cfg 末尾加一行 exec bp_fastdl.cfg，只加一次。已有 FastDL 需共用一个根网址。')
            guide=guide.replace('{page}','见本机 manifest.json 中的 page 字段').replace('{policy}',policy).replace('{config}',config)
            guide=guide.replace('{count}',str(len(roster))).replace('{source}','opt-in VPK' if client else 'FastDL')
        guide=guide.replace('{url}','见本机 manifest.json 中的 url 字段').replace('{test}','在下载根网址末尾拼接 '+next(k for k in records if k.endswith('.mdl'))+'.bz2')
        guide=guide.replace('{roles}','\n'.join(f"!bp {r['number']}  {r['name']}" for r in roster))
        guide=guide.replace('{files}',str(len(records))).replace('{size}',f"{summary['compressed']/1024**2:.1f}")
        if cloud:
            guide=delivery.linux_files(result,url)+guide
        put(result,'部署步骤.txt',guide.encode('utf-8-sig'))
        result.rename(dest)
    return dest


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    address=parser.add_mutually_exclusive_group(required=True)
    address.add_argument('--url')
    address.add_argument('--cloud',help='Linux 同机下载 IPv4[:端口]')
    parser.add_argument('--mode',choices=('global','manual','preload','sync'),default='global')
    parser.add_argument('--compact-fire',action='store_true',help='火瓶语音每组只保留第一条')
    parser.add_argument('--no-audio',action='store_true')
    parser.add_argument('--check-address',action='store_true')
    parser.add_argument('packs',type=Path,nargs='*')
    args=parser.parse_args()
    try:
        if args.check_address:
            value=args.cloud or args.url
            if args.mode=='sync':
                import sync_kit
                sync_kit.address(value)
            elif args.cloud:
                delivery.cloud_url(value)
            else:
                base_url(value)
            sys.exit(0)
        if not args.packs:
            parser.error('请选择角色包')
        print('OK '+str(publish(args.packs,args.cloud or args.url,not args.no_audio,mode=args.mode,cloud=args.cloud is not None,compact_fire=args.compact_fire)))
    except Exception as exc:
        print('分发包生成失败：'+str(exc),file=sys.stderr)
        sys.exit(1)
