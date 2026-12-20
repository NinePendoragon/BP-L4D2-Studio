"""Linux BP Sync. Run as the game owner. Only manifest and approved blobs are served."""
from collections import defaultdict
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import base64
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import zlib
import zipfile

import delivery
import fastdl
from stock import single_entries

ROOT=Path(__file__).resolve().parents[1]
TARGETS=('addons/bp-studio-fastdl.vpk','addons/sourcemod/plugins/bp_fastdl.smx',
         'addons/sourcemod/configs/bp_view.txt','addons/sourcemod/configs/bp_rigs.txt',
         'addons/sourcemod/configs/bp_hands.txt')
LIMIT=1900*1024**2


def digest(path):
    h=sha256()
    with path.open('rb') as src:
        for block in iter(lambda:src.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def vpk(path,files):
    """Write a single-file VPK v1 with no preload or external archive references."""
    table=defaultdict(dict)
    offset=0
    for key,source in sorted(files.items()):
        directory,_,leaf=key.rpartition('/')
        name,ext=leaf.rsplit('.',1)
        data=source.read_bytes()
        table[ext].setdefault(directory or ' ',[]).append((name,zlib.crc32(data),offset,len(data)))
        offset+=len(data)
    tree=bytearray()
    for ext,folders in table.items():
        tree.extend(ext.encode('ascii')+b'\0')
        for folder,entries in folders.items():
            tree.extend(folder.encode('ascii')+b'\0')
            for name,crc,start,length in entries:
                tree.extend(name.encode('ascii')+b'\0')
                tree.extend(struct.pack('<IHHIIH',crc,0,32767,start,length,65535))
            tree.extend(b'\0')
        tree.extend(b'\0')
    tree.extend(b'\0')
    head=struct.pack('<III',0x55aa1234,1,len(tree))+tree
    if len(head)+offset>LIMIT or len(tree)>16*1024**2:
        raise ValueError('资源包过大，请减少角色或语音')
    with path.open('wb') as stream:
        stream.write(head)
        for key,source in sorted(files.items()):
            with source.open('rb') as src:
                shutil.copyfileobj(src,stream)
    seen=set()
    for key,data in single_entries(path):
        if data!=files[key].read_bytes():
            raise ValueError('打包校验失败 '+key)
        seen.add(key)
    if seen!=set(files):
        raise ValueError('VPK 缺少文件')
    return head


def build(root,temp,voice,*,compact_fire=False):
    packs=sorted(p for p in (root/'models').iterdir() if p.suffix.lower()=='.vpk')
    if not 1<=len(packs)<=32 or any(p.is_symlink() or not p.is_file() for p in packs):
        raise ValueError('models 目录需有 1–32 个独立角色 VPK 文件')
    folder=temp/'assets'
    roles=fastdl.stage(packs,folder,voice,compact_fire=compact_fire)
    server=temp/'build'
    sm=server/'addons/sourcemod'
    delivery.prepare_view(folder,sm,roles,'sync','BP Sync - 请退出游戏，从 BP-Sync.exe 同步后进入。')
    fastdl.put(server,TARGETS[1],(root/'fastdl/bp_view.smx').read_bytes())
    files={p.relative_to(folder).as_posix():p for p in folder.rglob('*') if p.is_file()}
    info='"AddonInfo"\n{\n "addonSteamAppID" "550"\n "addonTitle" "BP Sync - %s"\n "addonVersion" "1"\n "addonContent_Survivor" "1"\n'
    if any(r['clips'] for r in roles):
        info+=' "addonContent_Sound" "1"\n'
    info+='}\n'
    for name in ('Server','Player'):
        path=temp/(name+'.txt')
        path.write_text(info%name,encoding='ascii')
        files['addoninfo.txt']=path
        if name=='Server':
            vpk(server/TARGETS[0],files)
        else:
            files={k:v for k,v in files.items() if not k.startswith('scripts/')}
            header=vpk(temp/'client.vpk',files)
    (temp/'header').write_bytes(header)
    blobs=root/'blobs'
    blobs.mkdir(exist_ok=True)
    parts=[]
    recipe=root/'BP-Hands.data'
    version=1
    checksum=digest(temp/'client.vpk')
    if recipe.is_file():
        version=2
        del files['addoninfo.txt']
        with zipfile.ZipFile(recipe) as z:
            if json.loads(z.read('assets.json'))!={k:digest(v) for k,v in files.items()}:
                raise ValueError('角色已变化，请重新生成配套的手臂、头像与动作组件。原分发保持不变。')
            checksum=z.read('sha256.txt').decode().strip()
            fastdl.put(server,TARGETS[4],z.read('bp_hands.txt'))
        shutil.copyfile(recipe,temp/'header')
    for p in [temp/'header']+[files[k] for k in sorted(files)]:
        code=digest(p)
        target=blobs/code
        if target.is_symlink() or not target.exists() or digest(target)!=code:
            p.replace(target)
        parts.append([code,target.stat().st_size])
    manifest=dict(format=version,roles=[f"{r['number']:02}  {r['name']}" for r in roles],
                  sha256=checksum,parts=parts)
    raw=json.dumps(manifest,ensure_ascii=False,separators=(',',':')).encode()
    if len(parts)>8192 or len(raw)>1000000:
        raise ValueError('分发清单过大')
    key=root/'private.pem'
    key.chmod(0o600)
    public=subprocess.check_output(['openssl','rsa','-in',str(key),'-modulus','-noout'])
    if public.decode().strip().split('=')[-1].lower()!=(root/'public.txt').read_text().strip().lower():
        raise ValueError('本服签名密钥与玩家端不匹配')
    sig=subprocess.run(['openssl','dgst','-sha256','-sign',str(key)],input=raw,stdout=subprocess.PIPE,check=True).stdout
    (server/'manifest').write_bytes(base64.b64encode(sig)+b'\n'+raw)
    return server


def switch(root,game,stage):
    # All game targets are published before the signed manifest. Preserve one rollback point.
    old=stage.parent/'saved'
    old.mkdir()
    entries=[(stage/k,game/k,k) for k in TARGETS]+[(stage/'manifest',root/'manifest','manifest')]
    for src,dst,k in entries:
        if dst.is_symlink() or (dst.exists() and not dst.is_file()):
            raise ValueError('拒绝替换 '+str(dst))
        if dst.exists():
            (old/k).parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(dst,old/k)
        dst.parent.mkdir(parents=True,exist_ok=True)
    def replace(src,dst):
        if src.exists():
            with tempfile.NamedTemporaryFile(dir=dst.parent,delete=False) as f:
                tmp=Path(f.name)
            try:
                shutil.copyfile(src,tmp)
                tmp.replace(dst)
            finally:
                tmp.unlink(missing_ok=True)
        else:
            dst.unlink(missing_ok=True)
    done=[]
    previous=root/'previous'
    try:
        for src,dst,k in entries:
            replace(src,dst)
            done.append((old/k,dst))
        if previous.exists():
            previous.rename(stage.parent/'retired')
        old.rename(previous)
    except Exception:
        for src,dst in reversed(done):
            replace(src,dst)
        if not previous.exists() and (stage.parent/'retired').exists():
            (stage.parent/'retired').rename(previous)
        raise


def active(path):
    if not path.is_file():
        return set()
    raw=path.read_bytes().split(b'\n',1)[1]
    return {row[0] for row in json.loads(raw)['parts']}


def update(root,game,rollback=False):
    import fcntl
    if not (game/'addons/sourcemod/plugins').is_dir():
        raise ValueError('请将 BP 与 left4dead2 并排放置并先安装 SourceMod 和 SafeProxy')
    with (root/'.lock').open('w') as lock,tempfile.TemporaryDirectory(dir=root) as tmp:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        temp=Path(tmp)
        if rollback:
            if not (root/'previous').is_dir():
                raise ValueError('没有可恢复的上一版')
            stage=Path(shutil.copytree(root/'previous',temp/'build'))
        else:
            config=json.loads((root/'config.json').read_text())
            stage=build(root,temp,config['voice'],compact_fire=config.get('compact_fire',False))
        switch(root,game,stage)
        keep=active(root/'manifest')|active(root/'previous/manifest')
        for p in (root/'blobs').iterdir():
            if re.fullmatch('[a-f0-9]{64}',p.name) and p.name not in keep:
                p.unlink()
    print('已更新专服和下载清单。请启动或重启游戏专服。')


class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    disable_nagle_algorithm=True

    def setup(self):
        self.request.settimeout(20)
        super().setup()

    def handle(self):
        try:
            super().handle()
        except (ConnectionError,TimeoutError):
            self.close_connection=True

    def log_message(self,*args):
        pass

    def do_GET(self):
        root=self.server.root
        if self.path=='/manifest':
            path=root/'manifest'
        elif re.fullmatch('/[a-f0-9]{64}',self.path) and self.path[1:] in self.server.allowed():
            path=root/'blobs'/self.path[1:]
        else:
            self.send_error(404)
            return
        try:
            if path.is_symlink():
                raise FileNotFoundError
            with path.open('rb') as f:
                self.send_response(200)
                self.send_header('Content-Type','application/octet-stream')
                self.send_header('Cache-Control','no-store')
                self.send_header('Content-Length',str(os.fstat(f.fileno()).st_size))
                self.end_headers()
                shutil.copyfileobj(f,self.wfile)
        except FileNotFoundError:
            self.send_error(404)
        except (ConnectionError,TimeoutError):
            self.close_connection=True


class Service(ThreadingHTTPServer):
    request_queue_size=64

    def __init__(self,root,addr):
        self.root=root
        self.gate=threading.BoundedSemaphore(48)
        self.guard=threading.Lock()
        self.version=None
        super().__init__(addr,Handler)

    def allowed(self):
        with self.guard:
            p=self.root/'manifest'
            if not p.is_file():
                return set()
            stat=p.stat()
            stamp=stat.st_ino,stat.st_mtime_ns
            if stamp!=self.version:
                self.codes=active(p)
                self.version=stamp
            return self.codes

    def process_request(self,request,address):
        if not self.gate.acquire(False):
            self.shutdown_request(request)
            return
        super().process_request(request,address)

    def process_request_thread(self,*args):
        try:
            super().process_request_thread(*args)
        finally:
            self.gate.release()


if __name__=='__main__':
    try:
        action=sys.argv[1]
        if action=='serve':
            port=json.loads((ROOT/'config.json').read_text())['port']
            if not (ROOT/'manifest').is_file():
                raise ValueError('请先执行 sh bp_reload')
            with Service(ROOT,('',port)) as server:
                print('BP Sync TCP',port,flush=True)
                server.serve_forever()
        elif action in ('reload','rollback'):
            update(ROOT,ROOT.parent/'left4dead2',action=='rollback')
        else:
            raise ValueError('需要 reload、rollback 或 serve')
    except KeyboardInterrupt:
        print('已停止')
    except Exception as exc:
        sys.exit('BP Sync 操作失败 · '+str(exc))
