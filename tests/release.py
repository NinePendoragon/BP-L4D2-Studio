"""Bundle the GUI launcher and source. Exclude local paths, assets and cached builds."""
import hashlib
from pathlib import Path
import re
import zipfile

ROOT=Path(__file__).resolve().parents[1]
VERSION=re.search(r"^VERSION='([^']+)'",(ROOT/'src/build.py').read_text(encoding='utf8'),re.M)[1]
FILES=[
    'src/roster_rc17.nut',
    'BP-L4D2-Studio.exe','launcher/Studio.cs',
    'launcher/build.cmd',
    'BP-L4D2-Studio.cmd','build.cmd','build.ps1','settings.ps1','settings.xaml',
    'studio.ps1','studio.xaml','poses.xaml','LICENSE','NOTICE.txt','TRIAL.md',
    'setup-voice.cmd','setup-voice.ps1','voice/Program.cs','voice/BPVoice.csproj',
    'voice/packages.lock.json','voice/scenes.json','voice/feedback.json','voice/fire-skills.json','voice/pickup-lines.json','src/mapspawn_addon.nut','src/director_base_addon.nut','src/audio_rc17.nut','src/scenes_rc17.nut',
]
MODULES='actions arms audio bake blend_input build garments motion palette portraits preview source stock worker'


def main():
    out=ROOT/'release'
    out.mkdir(exist_ok=True)
    archive=out/f'BP-L4D2-Studio-{VERSION}-trial.zip'
    files=FILES+[f'src/{module}.py' for module in MODULES.split()]
    env=(ROOT/'env.cmd').read_text(encoding='utf8')
    env=re.sub(r'(?m)^set "(BP_BLENDER|BP_PAK_DIR|L4D2_ROOT)=.*$',r'set "\1="',env)
    env=env.replace(';%L4D2_ROOT%\\bin','').replace(';%~dp0tools\\Crowbar','')
    env=env.replace('set "BLENDER_USER_SCRIPTS=%~dp0tools\\blender\\scripts"','set "BLENDER_USER_SCRIPTS="')
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name in files:
            z.write(ROOT/name,name)
        z.writestr('env.cmd',env.replace('\n','\r\n'))
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for name in z.namelist():
            data=z.read(name).lower()
            if name.endswith('.exe'):
                header=int.from_bytes(data[60:64],'little')
                if data[:2]!=b'mz' or data[header+92:header+94]!=b'\x02\x00':
                    raise ValueError('Expected a Windows GUI launcher')
                data += b'\n'+data.replace(b'\x00',b'')
            if re.search(rb'(?<![a-z0-9_])(?:[a-z]:[\\/]|/mnt/[a-z]/)',data):
                raise ValueError('Local drive path in '+name)
    digest=hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix('.sha256').write_text(f'{digest}  {archive.name}\n',encoding='ascii')
    print(archive.name,len(files)+1,'files',archive.stat().st_size,'bytes',digest)


if __name__=='__main__':
    main()
