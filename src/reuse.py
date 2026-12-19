"""Private, disposable export snapshots. Never cache server folders or player profiles."""
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import tempfile
import zipfile
import zlib

LIMIT = 4 * 1024**3
ENTRY = re.compile(r'(body|visual|voice|rigs|result)-[0-9a-f]{64}\.zip')


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024**2), b''):
            h.update(chunk)
    return h.hexdigest()


def key(*values):
    return hashlib.sha256(json.dumps(values,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def stamps(paths):
    result = []
    for path in sorted(paths):
        if path.is_file():
            info = path.stat()
            result.append((str(path),info.st_size,info.st_mtime_ns))
    return result


def inputs(root, game, tools, scripts, voice, stock_speaker):
    # The actual save entry or packed blend is hashed separately. Large SDK and
    # game archives use their installation path, size and modification time.
    env = {name: os.getenv(name) for name in (
        'BP_PAK_DIR','BP_UMODEL','BP_USE_MODS','BP_ACCESSORIES','BP_OUTLINE',
        'BP_CREATION_DAYLIGHT','BP_ASSET_CACHE','BP_STUDIO_HOME','BLENDER_USER_SCRIPTS')}
    files = sorted((root/'src').glob('*.py')) + sorted((root/'src').glob('*.nut'))
    if scripts:
        files += sorted(scripts.glob('*.py'))
    home = Path(env['BP_STUDIO_HOME']) if env['BP_STUDIO_HOME'] else root.parent/'bp-character-studio'
    files += sorted((home/'vrc').glob('*.py'))
    archive = []
    if env['BP_PAK_DIR']:
        pak = Path(env['BP_PAK_DIR'])
        archive = stamps(pak.rglob('*.pak'))
        # User-installed overlays may have preserved timestamps.
        archive += [(str(p),digest(p)) for p in sorted((pak/'~mods').rglob('*.pak'))]
    poses = [home/'.c',home/'character-cache/pak-versions']
    if env['BP_ASSET_CACHE']:
        poses.append(Path(env['BP_ASSET_CACHE'])/'pak-versions')
    motion = stamps(p for d in poses for p in d.glob('*/body-shape/UmodelSaved/Game/Facial/*/Mouth/PO_*'))
    sources = [(f.name,digest(f)) for f in files]
    deps = stamps([*tools, *game.glob('*/pak01*.vpk')])
    body = key(env,archive,sources,deps,motion)
    if voice == 'off':
        return body, None
    helper = root/'voice/bin/Release/net10.0'
    audio = stamps([*helper.glob('*.dll'),*(root/'voice').glob('*.json'),
                    *(Path(f) for n in ('vgmstream-cli.exe','ffmpeg.exe','dotnet.exe') if (f:=shutil.which(n)))])
    if stock_speaker:
        audio += stamps(game.glob('*/sound/player/survivor/voice/'+stock_speaker+'/*.wav'))
    return body, key(sources,archive,env['BP_PAK_DIR'],audio)


class Cache:
    def __init__(self, root, refresh=False):
        self.root = root
        self.refresh = refresh
        self.hits = []
        self.enabled = True

    def load(self, part, token, dest):
        if self.refresh or not self.enabled:
            return None
        path = self.root/f'{part}-{token}.zip'
        if not path.is_file() or path.is_symlink():
            return None
        try:
            # Validate before merging anything into the current job. ZIP reads
            # verify CRCs. The manifest also binds every file to this snapshot.
            with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
                stage = Path(tmp)
                with zipfile.ZipFile(path) as z:
                    meta = json.loads(z.read('_cache.json'))
                    if meta['id'] != path.name or len(z.infolist()) != len(meta['files'])+1:
                        return None
                    for name,checksum in meta['files'].items():
                        p = stage/name
                        if not name or ':' in name or '\\' in name or '..' in p.parts or not p.is_relative_to(stage):
                            return None
                        p.parent.mkdir(exist_ok=True,parents=True)
                        with z.open(name) as src, p.open('xb') as out:
                            shutil.copyfileobj(src,out,1024**2)
                        if digest(p) != checksum:
                            return None
                data = meta['data']
                if not isinstance(data,dict) or any((dest/p.name).exists() for p in stage.iterdir()):
                    return None
                path.touch(exist_ok=True)
                moved = []
                try:
                    for p in list(stage.iterdir()):
                        p.rename(dest/p.name)
                        moved.append(p)
                except OSError:
                    for p in reversed(moved):
                        (dest/p.name).rename(p)
                    raise
            self.hits.append(part)
            return data
        except (OSError,ValueError,KeyError,TypeError,EOFError,RuntimeError,zipfile.BadZipFile,zlib.error):
            return None

    def save(self, part, token, folder, paths, data):
        if not self.enabled:
            return
        try:
            self.root.mkdir(parents=True,exist_ok=True)
            path = self.root/f'{part}-{token}.zip'
            # Only compress the large raw bake files. Compiled archives and
            # previews are already compressed and are faster to copy as-is.
            mode = zipfile.ZIP_DEFLATED if part=='body' else zipfile.ZIP_STORED
            with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                pending = Path(tmp)/'pending.zip'
                checks = {}
                with zipfile.ZipFile(pending,'w',mode,compresslevel=1) as z:
                    for item in paths:
                        for p in sorted(item.rglob('*')) if item.is_dir() else [item]:
                            if not p.is_file():
                                continue
                            name = p.relative_to(folder).as_posix()
                            checks[name] = digest(p)
                            z.write(p,name)
                    z.writestr('_cache.json',json.dumps(dict(id=path.name,files=checks,data=data)))
                pending.replace(path)
        except (OSError,ValueError,TypeError,zipfile.BadZipFile):
            # A locked or read-only cache must never prevent an export.
            self.enabled = False

    def trim(self, limit=LIMIT):
        try:
            entries = [(p.stat().st_mtime_ns,p.stat().st_size,p) for p in self.root.glob('*.zip')
                       if ENTRY.fullmatch(p.name) and not p.is_symlink()]
            total = sum(size for _,size,_ in entries)
            for _,size,path in sorted(entries):
                if total <= limit:
                    break
                path.unlink()
                total -= size
        except OSError:
            pass
