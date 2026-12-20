"""Package a private server folder and a separate, pinned Windows player kit."""
from datetime import datetime
from pathlib import Path
import json
import re
import os
import shutil
import tempfile
import zipfile

import delivery
from worker import run_tool

ROOT=Path(__file__).resolve().parents[1]


def address(value):
    match=re.fullmatch(r'([0-9.]+)(?::([0-9]{1,5}))?(?::([0-9]{1,5}))?',value.strip())
    if not match:
        raise ValueError('请填 IPv4 或 IPv4:游戏端口:同步端口')
    ip,game,sync=match.groups()
    url=delivery.cloud_url(ip+':'+(sync or '8080'))
    game=int(game or 27015)
    sync=int(url.rstrip('/').rsplit(':',1)[1])
    if not 1<=game<=65535 or game==sync:
        raise ValueError('请检查游戏端口，同步端口须和游戏端口不同')
    return ip,game,sync


def create(packs,value,voice,notify,out,*,compact_fire=False):
    compact_fire=bool(voice and compact_fire)
    import fastdl
    ip,game,sync=address(value)
    if not 1<=len(packs)<=32:
        raise ValueError('请选择 1–32 个独立编号角色')
    out.mkdir(parents=True,exist_ok=True)
    dest=out/('BP-Sync-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    with tempfile.TemporaryDirectory(dir=out,prefix='.sync-') as d:
        tmp=Path(d)
        result=tmp/'result'
        base=result/'BP'
        models=base/'models'
        models.mkdir(parents=True)
        inputs=[]
        for i,p in enumerate(packs):
            if p.stat().st_size>256*1024**2:
                raise ValueError('角色包超过 256 MiB')
            inputs.append(Path(shutil.copyfile(p,models/f'input-{i}.vpk')))
        for item,original in zip(inputs,packs):
            key=fastdl.read_pack(item)[0][-2:]
            rigs=original.with_name('BP-Rigs-'+key+'.zip')
            if rigs.exists():shutil.copyfile(rigs,models/rigs.name)
        roles=fastdl.stage(inputs,tmp/'check',voice,notify,compact_fire=compact_fire)
        parts=[]
        for p,original in zip(inputs,packs):
            slot,title,*_=fastdl.read_pack(p)
            part=original.with_name('BP-Hands-'+slot[-2:]+'.zip')
            if part.is_file():
                parts.append(part)
            prefix='BP-'+slot[-2:]+'-'
            # Keep portable English labels when provided. A renamed input may
            # have a misleading number, so always derive it from the roster.
            label=original.stem[len(prefix):] if original.stem.startswith(prefix) else ''
            if not re.fullmatch('[A-Za-z0-9_-]{1,24}',label):
                label=title
            p.rename(models/(prefix+label+'.vpk'))
        for folder,files in [
            ('src','rigs.py fastdl.py stock.py delivery.py worker.py actions.py sync_server.py mapspawn_addon.nut director_base_addon.nut audio_rc17.nut scenes_rc17.nut roster_rc17.nut'),
            ('voice','fire-skills.json pickup-lines.json scenes.json feedback.json'),
            ('fastdl','bp_view.smx view.nut')]:
            (base/folder).mkdir()
            for name in files.split():
                shutil.copyfile(ROOT/folder/name,base/folder/name)
        for name in ['bp_reload','serve.sh','rollback.sh','bp-sync.service']:
            (base/name).write_bytes((ROOT/'sync'/name).read_bytes().replace(b'\r\n',b'\n'))
        (base/'config.json').write_text(json.dumps(dict(port=sync,voice=voice,compact_fire=compact_fire)),encoding='ascii')
        notify('正在创建本服的签名密钥和玩家助手')
        exe=ROOT/'sync/BP-Sync.exe'
        run_tool([str(exe),'--setup'],cwd=base,check=True,timeout=40)
        profile=f'{ip}\n{game}\n{sync}\n'+(base/'public.txt').read_text(encoding='ascii').strip()+'\n'
        with zipfile.ZipFile(result/'BP-Players.zip','w',zipfile.ZIP_DEFLATED) as z:
            z.write(exe,exe.name)
            z.writestr('BP-Server.txt',profile)
            z.write(ROOT/'sync/player.txt','开始使用.txt')
        size=sum(p.stat().st_size for p in (tmp/'check').rglob('*') if p.is_file())
        if size>1900*1024**2:
            raise ValueError('总大小超过 1900 MiB，请减少资源')
        summary=dict(mode='sync',roles=roles,bytes=size,compact_fire=compact_fire)
        (result/'manifest.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
        guide=(ROOT/'sync/host.txt').read_text(encoding='utf8')
        if parts:
            notify('合成单 VPK，校验手臂和状态头像')
            import handpack
            handpack.assemble(Path(os.environ['L4D2_ROOT']),result,tmp/'combined',parts,client=tmp/'check',online=True)
            (tmp/'combined/BP-Hands.data').rename(base/'BP-Hands.data')
            (tmp/'combined/bp-sync.vpk').rename(result/'bp-sync.vpk')
            summary['hands']=len(parts)
            guide+='\n本次含手臂或头像组件。请上传配套的 BP/BP-Hands.data。输出根目录的 bp-sync.vpk 仅供本机测试，请勿转发或与助手包叠装。\n'
            (result/'manifest.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
        (result/'部署步骤.txt').write_text(guide,encoding='utf-8-sig')
        result.rename(dest)
    return dest
