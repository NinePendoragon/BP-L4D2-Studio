"""Audit the complete set of stock slots and the scripts in two local trial outputs."""
from pathlib import Path
import sys,os,json,hashlib,struct,io,wave,tempfile
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from actions import SCENES,PICKUP_LINES,FIRE_SKILLS,originals_all,allowed_actions,scripts,LOADER,CACHE
from stock import entries
from audio import reaction,fmt


def names(vpk):
    with vpk.open('rb') as f:
        sig,version,size=struct.unpack('<III',f.read(12))
        assert sig==0x55aa1234 and version in [1,2]
        if version==2:
            f.read(16)
        tree=f.read(size)
    pos=0
    def word():
        nonlocal pos
        end=tree.index(b'\0',pos)
        name=tree[pos:end]
        pos=end+1
        return name
    paths=set()
    while ext:=word():
        while folder:=word():
            while stem:=word():
                path=((folder+b'/' if folder!=b' ' else b'')+stem+b'.'+ext).lower()
                assert path not in paths
                paths.add(path)
                pos+=18+struct.unpack_from('<H',tree,pos+4)[0]
    assert pos==size
    return paths


def audit(folder,game,fixture):
    report=json.loads((folder/'report.json').read_text(encoding='utf8'))
    slot=report['slot']
    voice=report['audio']
    assert report['version'] in ('1.0.0-rc.17','1.0.0-rc.18','1.0.0-rc.19','1.0.0-rc.20','1.0.0-rc.21','1.0.0-rc.22','1.0.0-rc.23') and voice['integrated'] and not voice['kept_original']
    groups=voice['actions']
    assert 'ult' not in groups and 'ult_jobs' not in voice
    assert voice['fire_skills']=={key:count*3 for key,(_,count) in FIRE_SKILLS.items()}
    assert len(groups['fire'])==len(FIRE_SKILLS)
    for job,group in zip(FIRE_SKILLS,groups['fire']):
        assert len(group)==voice['fire_skills'][job] and all(path.startswith(f'bpstudio/{slot}/fire_{job}_') for path in group)
    assert len(groups['heal'][0])>0 and len(groups['shove'][0])>0
    assert groups['adrenaline']==[[f'bpstudio/{slot}/adrenaline_all_00.wav']]
    assert groups['idle']==[[f'bpstudio/{slot}/idle_all_{i:02}.wav' for i in range(3)]]
    feedback={'tank':2,'witch':1,'special':2,'victory':1,'help':1,'thanks':3,'apology':1,'pills':1}
    if voice['voice']=='AVF04':
        feedback.update(tank=3,witch=2,victory=3)
    for action,count in feedback.items():
        assert groups[action]==[[f'bpstudio/{slot}/{action}_all_{i:02}.wav' for i in range(count)]]
    assert groups['defib']==[[f'bpstudio/{slot}/defib_all_00.wav']]
    assert groups['toss']==[[f'bpstudio/{slot}/toss_all_00.wav']]
    assert 'action_warning' not in voice
    assert {k:len(v) for k,v in groups['pickup'].items()}=={k:len(v) for k,v in PICKUP_LINES.items()}
    pickup_frames={Path('sound')/p:n for lines in groups['pickup'].values() for p,n in lines}
    assert len(pickup_frames)==7
    assert groups['lines'].keys()==SCENES.keys()
    pickup_frames.update({Path('sound')/p:n for p,n in groups['lines'].values()})
    files=list(folder.glob('*.vpk'))
    assert len(files)==1
    path=files[0]
    assert report['sha256']=={path.name:hashlib.sha256(path.read_bytes()).hexdigest()}
    keys=names(path)
    slot_names=originals_all(game,slot)
    actions=allowed_actions(slot,groups)
    approved=scripts(slot,groups)
    server=report['server']
    role=report['role']
    label=(report.get('english_name') or report.get('display_name')) if report['version']!='1.0.0-rc.17' else ''
    assert path.name==(f'BP-{role}-{label}.vpk' if label else f'BP-{role}.vpk')
    host_name=f'BP-Server-{role}-{label}.vpk' if label else f'bp-server-{role.lower()}.vpk'
    assert server['path']=='server/left4dead2/addons/'+host_name
    host=folder/server['path']
    assert host.stat().st_size==server['bytes'] and server['clips']==len(actions)
    assert hashlib.sha256(host.read_bytes()).hexdigest()==server['sha256']
    server_files=names(host)
    shared=actions|set(approved)|{CACHE}
    assert server_files=={x.as_posix().encode() for x in shared}|{b'addoninfo.txt'}
    server_data={Path(k.decode()):data for k,data in entries(host,server_files-{b'addoninfo.txt'})}
    required=set(slot_names)|actions|set(approved)|{CACHE}
    cache=None
    pcm_sizes={}
    panel_path=Path(f'materials/vgui/s_panel_{slot}_incap.vtf')
    required.add(panel_path)
    muted=spoken=extra=0
    for key,blob in entries(path,keys.copy()):
        keys.remove(key)
        rel=Path(key.decode())
        if rel in shared:
            assert server_data.pop(rel)==blob,rel
        if rel in required:
            required.remove(rel)
            if rel==CACHE:
                cache=blob
                continue
            if rel==panel_path:
                # Read back the full-size BGRA mip. Check the areas used by
                # the stock downed health overlay, not just the preview PNG.
                assert blob[:4]==b'VTF\0' and struct.unpack_from('<HH',blob,16)==(256,128)
                assert struct.unpack_from('<I',blob,52)[0]==12
                panel=np.frombuffer(blob[-128*256*4:],np.uint8).reshape(128,256,4)
                assert np.all(panel[3:61,20:78,3]==255)
                assert np.min(panel[3:6,20:78,2])>210
                bar=panel[64:80,25:212]
                assert bar[:,:,:3].max()<20 and bar[:,:,3].min()==255
                assert not panel[:,220:,3].any() and not panel[112:,:,3].any()
                continue
            if rel in approved:
                assert approved[rel]==blob
                target=fixture/rel.relative_to(LOADER.parent)
                target.parent.mkdir(exist_ok=True,parents=True)
                assert not target.exists() or target.read_bytes()==blob
                target.write_bytes(blob)
                continue
            with wave.open(io.BytesIO(blob),'rb') as stream:
                shape=stream.getframerate(),stream.getnchannels(),stream.getsampwidth(),stream.getnframes()
                samples=np.frombuffer(stream.readframes(shape[-1]),'<i2')
                assert len(samples)==shape[-1] and shape[1:3]==(1,2)
                peak=max(abs(int(samples.min())),abs(int(samples.max())))
            if rel in actions:
                assert shape[0]==44100 and 0<peak<=30000
                if rel.name.startswith('help_'):
                    assert shape[-1]<=1.8*shape[0], 'Long help line'
                if rel.name.startswith('adrenaline_'):
                    assert shape[-1]>shape[0], 'Truncated possession cry'
                if rel in pickup_frames:
                    assert shape[-1]==pickup_frames[rel]
                pcm_sizes[rel]=(len(blob),shape[-1])
                extra+=1
            else:
                assert fmt(slot_names[rel])==shape
                if peak:
                    assert reaction(rel.name,True) and peak<=30000
                    spoken+=1
                else:
                    muted+=1
        else:
            assert rel.parts[0] in ('models','materials','addoninfo.txt'),rel
    assert not required and not keys and not server_data
    print(host.name,'server payload matches player VPK, no models or stock replacements')
    assert struct.unpack_from('<4I',cache)==(2,3,0,len(actions))
    pos=16
    for rel in sorted(actions,key=lambda k:k.as_posix()):
        size,=struct.unpack_from('<I',cache,pos)
        pos+=4
        name,record=cache[pos:pos+size].split(b'\0',1)
        pos+=size
        assert name.decode().replace('\\','/')==rel.as_posix()
        length,count=pcm_sizes[rel]
        assert record[4:9]==bytes.fromhex('c114112b00')
        assert struct.unpack_from('<I',record)[0]==length
        assert struct.unpack('<4I',record[9:])==(44,2*count,0xffffffff,count)
    assert pos==len(cache)
    print(len(actions),'action cache records matched VPK audio')
    assert muted==voice['muted'] and spoken==voice['files']
    assert spoken+muted==len(slot_names)==voice['original_slots'] and extra==len(actions)
    print(path.name,spoken,'BP reactions',muted,'muted',extra,'BP action clips',
          len(groups['fire']),'fire skills, 7 joined pickup lines, HUD, CRC, SHA256 and WAV lengths OK, no music',flush=True)


if __name__=='__main__':
    game=Path(os.environ['L4D2_ROOT'])
    fixture=Path(os.environ.get('BP_L4D2_FIXTURE',ROOT/'work/rc18/fixture'))
    for role in ('Zoey','Coach'):
        for report in sorted((ROOT/'output').glob('*-'+role+'/report.json'),reverse=True):
            r=json.loads(report.read_text(encoding='utf8'))
            if r.get('version') in ('1.0.0-rc.17','1.0.0-rc.18','1.0.0-rc.19','1.0.0-rc.20','1.0.0-rc.21','1.0.0-rc.22','1.0.0-rc.23') and (r.get('audio') or {}).get('actions'):
                audit(report.parent,game,fixture)
                break
        else:
            raise ValueError('Missing trial output '+role)
