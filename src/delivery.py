"""Assembly helpers for the same-server opt-in modes and Linux static hosting."""
from hashlib import sha256
from html import escape
from ipaddress import IPv4Address
from pathlib import Path
import os
import re
import shutil

HERE=Path(__file__).resolve().parents[1]/'fastdl'


def cloud_url(value):
    host,sep,port=value.strip().partition(':')
    try:
        ip=IPv4Address(host)
        if ip.is_unspecified or ip.is_multicast or ip.is_loopback:
            raise ValueError
        if sep and (not re.fullmatch('[0-9]{1,5}',port) or not 1024<=int(port)<=65535):
            raise ValueError
    except ValueError:
        raise ValueError('请填云服公网 IPv4，可指定单独的网页端口，格式为 IP:网页端口') from None
    return f'http://{ip}:{int(port) if sep else 8080}/'


def linux_files(root,url):
    port=int(url.rstrip('/').rsplit(':',1)[1])
    linux=root/'linux'
    linux.mkdir()
    (linux/'serve.sh').write_bytes(f'''#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
test -d web || {{ echo "Missing web/"; exit 1; }}
command -v caddy >/dev/null || {{ echo "Install Caddy first: https://caddyserver.com/docs/install"; exit 1; }}
exec caddy file-server --root ./web --listen :{port}
'''.encode('ascii'))
    (linux/'bp-downloads.service').write_bytes(f'''[Unit]
Description=BP Studio static downloads
After=network.target

[Service]
Type=simple
DynamicUser=yes
WorkingDirectory=/srv/bp-downloads
ExecStart=/usr/bin/caddy file-server --root /srv/bp-downloads/web --listen :{port}
Restart=on-failure
NoNewPrivileges=yes
ProtectHome=yes
ProtectSystem=strict

[Install]
WantedBy=multi-user.target
'''.encode('ascii'))
    return f'''Linux 同机下载服务
游戏和下载共用云服务器，下载根网址见本机 manifest.json 的 url 字段。游戏端口保持不变。请确认指定的 TCP 下载端口未被占用并按需开放给玩家。此端口提供公开 HTTP 静态文件，没有登录限制，只放有权分发的资源。

1. 在云服创建专用的 /srv/bp-downloads 目录，只把 web 和 linux 两个目录完整上传到这里，两者要并列。绝对不要把游戏目录、server、配置或密钥放进 web。
2. 安装 Caddy，参考 https://caddyserver.com/docs/install 。运行 command -v caddy 核对路径。服务文件按 /usr/bin/caddy 编写，其他安装位置需修改 ExecStart。不要覆盖现有网站配置。
3. 先用普通用户在前台测试
   cd /srv/bp-downloads
   sh linux/serve.sh
   请从玩家电脑打开本机清单中的下载网址测试，成功后按 Ctrl+C 停止前台服务。保持目录可读，systemd 服务账户需要读取 web。
4. 需要开机运行时，在该目录执行以下命令。若已有同名服务请先检查并备份。
   sudo install -m 0644 linux/bp-downloads.service /etc/systemd/system/bp-downloads.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now bp-downloads.service
   systemctl status bp-downloads.service
   以后相同端口只需更新 web 内容。若改端口，重新安装服务文件、重载并重启服务。停用可执行 sudo systemctl disable --now bp-downloads.service 。

'''


def resource_pack(temp,addon,web,assets,flags,write_vpk):
    # Build a client-only add-on, without VScript, configs or native plugins.
    client=temp/'viewer'
    for src in assets+([addon/'sound/sound.cache'] if (addon/'sound/sound.cache').exists() else []):
        dst=client/src.relative_to(addon)
        dst.parent.mkdir(exist_ok=True,parents=True)
        try:
            os.link(src,dst)
        except OSError:
            shutil.copyfile(src,dst)
    web.mkdir(parents=True,exist_ok=True)
    output=web/'bp-view.vpk'
    write_vpk(temp,client,output,'BP Studio - Optional Resources',flags)
    digest=sha256()
    with output.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):
            digest.update(block)
    name='bp-view-'+digest.hexdigest()[:16]+'.vpk'
    output.rename(web/name)
    return dict(name=name,sha256=digest.hexdigest(),bytes=(web/name).stat().st_size)


def prepare_view(addon,sm,roster,mode,link):
    # Reuse the stable model/voice roster, but never ship the global SetModel
    # implementation in a mixed server VPK, even if SourceMod fails to load.
    script=addon/'scripts/vscripts/bpstudio/roster_rc17.nut'
    common,cut,_=script.read_text(encoding='utf8').partition('bp.tell <- function')
    if not cut or '.SetModel(' in common:
        raise ValueError('无法分离原版换模脚本，请检查工坊版本')
    script.write_bytes(common.encode('utf8')+(HERE/'view.nut').read_bytes())
    stage_voice_timing(addon)
    stage_jaws(addon,roster)
    rigs=[f"{r['number']}\t{r['model']}\t{j}\t{tag}\n" for r in roster for j,tag in enumerate(r.get('rigs',[]))]
    rows=[mode,link]+[f"{r['number']}\t{r['model']}\t{r['name']}" for r in roster]
    (sm/'configs').mkdir(exist_ok=True,parents=True)
    (sm/'configs/bp_rigs.txt').write_bytes(''.join(rigs).encode('ascii'))
    (sm/'configs/bp_view.txt').write_bytes(('\n'.join(rows)+'\n').encode())


def configure(result,addon,sm,roster,mode,url,client,cloud):
    link=url+('index.html' if cloud else 'bp.html')
    prepare_view(addon,sm,roster,mode,link)
    page=(HERE/'view.html').read_text(encoding='utf8')
    if mode=='manual':
        stock='<p>直接进服即可。无需下载 BP 角色，也不用安装插件。</p>'
        name=client['name']
        install=f'''<p>退出游戏，下载这一个资源包。服务器更新后，请先移走旧的 bp-view-*.vpk。</p>
<a href="{name}" download>下载资源包 · {client["bytes"]/1048576:.1f} MiB</a>
<p>从 Steam 库右键游戏 → 管理 → 浏览本地文件。把 <code>{name}</code> 放进 <code>left4dead2/addons</code>。在「附加内容」启用，重启游戏再连接。</p>
<details><summary>核对 SHA-256</summary><small>{client["sha256"]}</small></details>'''
        if client.get('combined'):
            install=(f'<p>请退出游戏。完整解压后双击 BP-Combine.exe，选择 left4dead2.exe。移走旧 BP 包，'
                     f'只将生成的 bp-sync.vpk 放进 left4dead2/addons。</p><a href="{name}" download>下载离线合成包</a>'
                     f'<p>SHA-256 {client["sha256"]}</p>')
    else:
        stock='<p>本服使用 FastDL，进服时会请求下载缺失的资源。想跳过下载，请在连接前关闭游戏的自定义内容下载。这会影响其他服务器，之后可恢复。</p>'
        install='<p>连接之前先允许从信任的服务器下载自定义内容和声音，连接时等待资源下载完成。若之前禁止过下载，请先断开并重新连接。</p>'
    roles=''.join(f"<li><code>!bp {r['number']}</code> {escape(r['name'])}</li>" for r in roster)
    page=page.replace('{{stock}}',stock).replace('{{install}}',install).replace('{{roles}}',roles)
    (result/'web'/link.rsplit('/',1)[1]).write_bytes(page.encode('utf8'))
    shutil.copyfile(HERE/'bp-check.html',result/'web/bp-check.html')
    return link


def voice_envelope(path):
    """Quantise short PCM clips at 15 Hz without modifying audio or its timing."""
    from array import array
    import math
    import sys
    import wave
    try:
        with wave.open(str(path),'rb') as f:
            rate=f.getframerate()
            if (f.getnchannels(),f.getsampwidth())!=(1,2) or not 0<f.getnframes()<=rate*12:
                return ''
            levels=[]
            while True:
                data=array('h',f.readframes(max(1,rate//15)))
                if not data:
                    break
                if sys.byteorder=='big':
                    data.byteswap()
                levels.append(math.sqrt(sum(v*v for v in data)/len(data)))
    except (wave.Error,EOFError,OSError,ValueError):
        return ''
    if not levels or max(levels)<160:
        return ''
    ref=max(320,sorted(levels)[int(len(levels)*.90)])
    return ''.join(str(min(9,max(0,round(9*(v-120)/(ref-120))))) for v in levels)


def jaw_index(path):
    """Read the compiled per-slot local index, including L4D1's shorter table."""
    import struct
    if not path.is_file():
        return -1
    with path.open('rb') as f:
        head=f.read(284)
        if len(head)<284 or head[:4]!=b'IDST':
            return -1
        count,start,rules=struct.unpack_from('<iii',head,268)
        if not 0<count<=96 or start<284 or rules<=0:
            return -1
        f.seek(start)
        table=f.read(count*20)
        if len(table)!=count*20:
            return -1
        for j in range(count):
            v=struct.unpack_from('<i',table,j*20+4)[0]
            if v>0:
                f.seek(start+j*20+v)
                if f.read(9)==b'jaw_drop\0':
                    return j
    return -1


def stage_voice_timing(addon):
    """Use the PCM frame count for all mixed rooms, even without face animation."""
    import wave
    scripts=addon/'scripts/vscripts/bpstudio'
    table=['bp.voiceTimes <- {']
    for p in sorted((addon/'sound/bpstudio/fastdl').glob('*.wav')):
        if not re.fullmatch('[a-z0-9_]+[.]wav',p.name):
            continue
        with wave.open(str(p),'rb') as w:
            if w.getframerate()!=44100 or not w.getnframes():
                raise ValueError('动作音频采样率或时长异常 '+p.name)
            table.append(f'    ["bpstudio/fastdl/{p.name}"]={w.getnframes()},')
    table.append('}')
    with (scripts/'roster_rc17.nut').open('ab') as f:
        f.write(('\n'+'\n'.join(table)+'\n').encode('ascii'))
    hook_voice_calls(scripts)


def hook_voice_calls(scripts):
    for name in ('audio_rc17.nut','scenes_rc17.nut'):
        path=scripts/name
        path.write_bytes(path.read_bytes().replace(b'EmitSoundOn(',b'::BPStudioAudioRC17.emitVoice('))


def stage_jaws(addon,roster):
    models={}
    for r in roster:
        tags=r.get('rigs',[])
        if len(tags)!=8 or not all(re.fullmatch('[a-z0-9_]+',s) for s in [r['model'],*tags]):
            continue
        indices=[jaw_index(addon/'models/survivors'/(tags[i]+'.mdl')) for i in (6,4,7,5,1,0,3,2)]
        if any(i>=0 for i in indices):
            models['models/survivors/'+r['model']+'.mdl']=indices
    if not models:
        return
    sounds={}
    for p in sorted((addon/'sound/bpstudio/fastdl').glob('*.wav')):
        if re.fullmatch('[a-z0-9_]+[.]wav',p.name):
            line=voice_envelope(p)
            if line:
                sounds['bpstudio/fastdl/'+p.name]=line
    if not sounds:
        return
    scripts=addon/'scripts/vscripts/bpstudio'
    table='bp.jawSlots <- {\n'+''.join(f'    ["{k}"]={v},\n' for k,v in models.items())+'}\n'
    table+='bp.envelopes <- {\n'+''.join(f'    ["{k}"]="{v}",\n' for k,v in sounds.items())+'}\n'
    with (scripts/'roster_rc17.nut').open('ab') as f:
        f.write(('\n'+table).encode('ascii'))
    hook_voice_calls(scripts)
