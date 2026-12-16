"""Stage survivor-specific silence, action voice banks and a shared event listener."""
from pathlib import Path
from collections import defaultdict
import json
import re
from worker import run_tool
import wave
import struct

CACHE=Path('sound/sound.cache')
LOADER=Path('scripts/vscripts/mapspawn_addon.nut')
DIRECTOR=LOADER.with_name('director_base_addon.nut')
AUDIO=LOADER.parent/'bpstudio/audio_rc17.nut'
SCENE_SCRIPT=AUDIO.with_name('scenes_rc17.nut')
ROSTER_SCRIPT=AUDIO.with_name('roster_rc17.nut')
CHARACTERS=tuple(f'bpstudio_{i:02}' for i in range(1,33))


def display_name(value):
    name=' '.join(value.split())
    if name and (len(name)>24 or not re.fullmatch(r'[\w .·\-]+',name) or name.isdecimal()):
        raise ValueError('角色名限 1–24 字，支持中英文、数字、空格和 _ . · -，不能全为数字')
    return name


def filename_label(name,english='',encoding=None):
    """Keep the in-game name separate from the optional portable file label."""
    if english:
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,24}',english) or not re.search(r'[A-Za-z]',english):
            raise ValueError('文件英文名限 1–24 位，请输入英文字母，可带数字、下划线或短横线。例如 QingLan')
        return english
    name=display_name(name)
    if encoding:
        try:
            if name.encode(encoding).decode(encoding)==name:
                return name
        except UnicodeError:
            pass
        raise ValueError('本机 VPK 工具无法读取该角色名，请勾选「英文文件名」并填写英文名，或使用 --english-name QingLan')
    return name


def vpk_filename(role,label,number=None,*,server=False):
    if number:
        if not label:
            raise ValueError('独立角色需要填写角色名')
        return f'BP-{number:02}-{label}.vpk'
    if server:
        return f'BP-Server-{role}-{label}.vpk' if label else f'bp-server-{role.lower()}.vpk'
    return f'BP-{role}-{label}.vpk' if label else f'BP-{role}.vpk'


SCENES=json.loads((Path(__file__).resolve().parents[1]/'voice/scenes.json').read_text(encoding='utf8'))
ROLES=('teenangst','namvet','biker','manager','producer','mechanic','gambler','coach')
PICKUP_LINES=json.loads((Path(__file__).resolve().parents[1]/'voice/pickup-lines.json').read_text(encoding='utf8'))
PICKUP_EVENTS={event for lines in PICKUP_LINES.values() for pair in lines for event in pair}
# PlayerSkillVoiceList mappings. Exclude common attack grunts and Ultmax.
FIRE_SKILLS=json.loads((Path(__file__).resolve().parents[1]/'voice/fire-skills.json').read_text(encoding='utf8'))
FIRE_EVENTS={f'{prefix}_{take:02d}':skill for skill,(prefix,count) in FIRE_SKILLS.items()
             for take in range(1,count+1)}
# Long-press Imagine possession (SummonsArts20b_End), not the short summon call.
ACTION_EVENTS={'Versatile_Heal':'heal', 'possess_01':'adrenaline', 'throw':'toss',
               'etc_Waiting':'idle', 'Gesture_Butler02':'defib'}  # BowServant greeting, not the idle gesture.
# Empty filters are single takes for every voice. Shared Wwise events need
# a voice-specific media ID, as the other takes can have unrelated meanings.
FEEDBACK=json.loads((Path(__file__).resolve().parents[1]/'voice/feedback.json').read_text(encoding='utf8'))
FEEDBACK_EVENTS={cue for cues in FEEDBACK.values() for cue in cues}
PILL_EVENTS=('etc_Drink','etc_FinishedDrink')
MAX_HELP_SECONDS=1.8
ACTIONS=('pills','heal','shove','fire','adrenaline','toss','defib','idle',*FEEDBACK)
for job in ('bls','bsk','mgc','rbl'):
    ACTION_EVENTS[job+'_Attack_S']='shove'
ACTION_EVENTS.update(dict.fromkeys(FIRE_EVENTS,'fire'))

def originals_all(game,slot):
    if slot not in ROLES:
        raise ValueError('未知角色')
    speaker='teengirl' if slot=='teenangst' else slot
    base=Path('sound/player/survivor/voice')/speaker
    found={}
    for layer in ['update','left4dead2_dlc3','left4dead2_dlc2','left4dead2_dlc1','left4dead2']:
        for path in (game/layer/base).glob('*.wav'):
            key=path.name.lower()
            if not re.fullmatch(r'[a-z0-9_ -]+(?:\.w)?\.wav',key):
                raise ValueError('不支持的语音路径 '+key)
            found.setdefault(base/key,path)
    return found


def silence_rest(game,slot,addon):
    stock=originals_all(game,slot)
    muted=0
    for rel,src in stock.items():
        dest=addon/rel
        if dest.is_file():
            continue
        with wave.open(str(src),'rb') as original:
            params=original.getparams()
        if params.sampwidth!=2 or params.nchannels!=1 or params.nframes<1:
            raise ValueError('不支持的原声格式 '+src.name)
        dest.parent.mkdir(parents=True,exist_ok=True)
        with wave.open(str(dest),'wb') as wav:
            wav.setparams(params)
            wav.writeframes(bytes(params.nframes*2))
        muted+=1
    return len(stock),muted


def scripts(slot,groups,name=''):
    lines=[name+' = '+json.dumps(groups[name],separators=(',',':'))
           for name in ACTIONS if groups.get(name)]
    if groups.get('pickup'):
        fields=[key+' = '+json.dumps(clips,separators=(',',':'))
                for key,clips in groups['pickup'].items()]
        lines.append('pickup = {'+', '.join(fields)+'}')
    if groups.get('lines'):
        fields=[key+' = '+json.dumps(clip,separators=(',',':'))
                for key,clip in groups['lines'].items()]
        lines.append('lines = {'+', '.join(fields)+'}')
    config='clips <- {\n'+''.join('    '+line+',\n' for line in lines)+'}\n'
    if slot in CHARACTERS and name:
        config='displayName <- "' + display_name(name) + '"\n' + config
    return {LOADER:Path(__file__).with_name(LOADER.name).read_bytes(),
            DIRECTOR:Path(__file__).with_name(DIRECTOR.name).read_bytes(),
            SCENE_SCRIPT:Path(__file__).with_name(SCENE_SCRIPT.name).read_bytes(),
            ROSTER_SCRIPT:Path(__file__).with_name(ROSTER_SCRIPT.name).read_bytes(),
            AUDIO:Path(__file__).with_name(AUDIO.name).read_bytes(),
            LOADER.parent/'bpstudio'/(slot+'.nut'):config.encode('utf8')}


def sound_cache(addon,paths):
    """L4D2 v2/3 cache for new, non-looping mono PCM16 44.1 kHz clips only."""
    records=bytearray(struct.pack('<4I',2,3,0,len(paths)))
    for rel in sorted(paths,key=lambda p:p.as_posix()):
        path=addon/rel
        size=path.stat().st_size
        with path.open('rb') as f:
            header=f.read(44)
        if (size<=44 or size%2 or header[:4]!=b'RIFF' or
                header[8:36]!=struct.pack('<8sIHHIIHH',b'WAVEfmt ',16,1,1,44100,88200,2,16) or
                header[36:]!=struct.pack('<4sI',b'data',size-44) or
                struct.unpack_from('<I',header,4)[0]!=size-8):
            raise ValueError('动作语音不是标准单声道 PCM '+rel.name)
        # Cache key includes sound\, unlike the path used by EmitSoundOn.
        key=rel.as_posix().replace('/','\\').encode('ascii')+b'\0'
        # File size, packed WAV description, no optional data, data offset,
        # PCM byte count, loop start (-1), sample count.
        body=struct.pack('<IIBIIiI',size,0x2B1114C1,0,44,size-44,-1,(size-44)//2)
        records.extend(struct.pack('<I',len(key)+len(body))+key+body)
    return bytes(records)


def join_pair(dest,entries,cues,gain,amplify,check_pcm,fmt):
    # Both trimmed takes include their natural onset/release margins. One WAV
    # prevents the second take from cutting off the first or being scheduled late.
    if any(len(entries.get(cue,()))!=1 for cue in cues):
        return None
    first,second=(entries[cue][0][1] for cue in cues)
    dest.parent.mkdir(parents=True,exist_ok=True)
    run_tool(['ffmpeg','-nostdin','-v','error','-y','-i',first,'-i',second,
              '-filter_complex','[0:a][1:a]concat=n=2:v=0:a=1',
              '-ar','44100','-ac','1','-c:a','pcm_s16le','-bitexact',dest],
             check=True,timeout=20)
    frames=fmt(dest)[3]
    expected=sum(round(entries[k][0][0]*44100) for k in cues)
    if abs(frames-expected)>3:
        raise ValueError('动作语音合并长度不一致 '+dest.name)
    amplify(dest,gain)
    check_pcm(dest,(44100,1,2,frames))
    return frames


def pickup_bank(addon,slot,entries,gain,amplify,check_pcm,fmt):
    bank=defaultdict(list)
    for key,pairs in PICKUP_LINES.items():
        for index,cues in enumerate(pairs):
            name=f'bpstudio/{slot}/pickup_{key}_{index:02d}.wav'
            frames=join_pair(addon/'sound'/name,entries,cues,gain,amplify,check_pcm,fmt)
            if frames is not None:
                bank[key].append([name,frames])
    return dict(bank)


def action_sources(code):
    for cue,action in ACTION_EVENTS.items():
        yield cue,action,None
    for action,cues in FEEDBACK.items():
        for cue,ids in cues.items():
            if not ids or code in ids:
                yield cue,action,ids.get(code)


def scene_sources(code):
    for key,spec in SCENES.items():
        if isinstance(spec,str):
            yield key,spec,None
        elif code in spec:
            yield key,*spec[code]


def scene_bank(addon,slot,entries,gain,amplify,check_pcm,fmt,code):
    result={}
    encoded={}
    for key,event,selected in scene_sources(code):
        takes=[wav for _,wav,_ in entries.get(event,())
               if selected is None or wav.stem.endswith('_'+str(selected))]
        # Do not substitute a random take when a selector is missing or ambiguous.
        if len(takes)!=1:
            continue
        wav=takes[0]
        if wav not in encoded:
            name=f'bpstudio/{slot}/scene_{key}.wav'
            dest=addon/'sound'/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            run_tool(['ffmpeg','-nostdin','-v','error','-y','-i',wav,'-ar','44100','-ac','1',
                      '-c:a','pcm_s16le','-bitexact',dest],check=True,timeout=20)
            frames=fmt(dest)[3]
            amplify(dest,gain)
            check_pcm(dest,(44100,1,2,frames))
            encoded[wav]=[name,frames]
        result[key]=encoded[wav]
    return result


def action_banks(addon,slot,entries,gain,amplify,check_pcm,fmt,code):
    banks=defaultdict(lambda:defaultdict(list))
    seen=set()
    for event,action,selected in action_sources(code):
        group=FIRE_EVENTS.get(event,'all')
        for duration,wav,_ in entries.get(event,()):
            if action=='help' and duration>MAX_HELP_SECONDS:
                continue
            media=wav.stem.rsplit('_',1)[1]
            if selected is not None and media!=str(selected):
                continue
            if (action,media) in seen:
                continue
            seen.add((action,media))
            clips=banks[action][group]
            name=f'bpstudio/{slot}/{action}_{group}_{len(clips):02d}.wav'
            dest=addon/'sound'/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            run_tool(['ffmpeg','-nostdin','-v','error','-y','-i',wav,'-ar','44100','-ac','1',
                            '-c:a','pcm_s16le','-bitexact',dest],check=True,timeout=20)
            amplify(dest,gain)
            check_pcm(dest,(44100,1,2,fmt(dest)[3]))
            clips.append(name)
    if not banks['heal'] or not banks['shove']:
        raise ValueError('动作语音库不完整，请更新本地语音组件')
    groups={key:list(bank.values()) for key,bank in banks.items()}
    groups['fire']=[banks['fire'][skill] for skill in FIRE_SKILLS if skill in banks['fire']]
    pills=f'bpstudio/{slot}/pills_all_00.wav'
    if join_pair(addon/'sound'/pills,entries,PILL_EVENTS,gain,amplify,check_pcm,fmt) is not None:
        groups['pills']=[[pills]]
    pickup=pickup_bank(addon,slot,entries,gain,amplify,check_pcm,fmt)
    if pickup:
        groups['pickup']=pickup
    dialogue=scene_bank(addon,slot,entries,gain,amplify,check_pcm,fmt,code)
    if dialogue:
        groups['lines']=dialogue
    (addon/CACHE).write_bytes(sound_cache(addon,allowed_actions(slot,groups)))
    for path,content in scripts(slot,groups).items():
        (addon/path).parent.mkdir(parents=True,exist_ok=True)
        (addon/path).write_bytes(content)
    return groups


def allowed_actions(slot,groups):
    if slot not in ROLES+CHARACTERS or set(groups).difference(ACTIONS,{'pickup','lines'}):
        raise ValueError('非法角色或动作语音组')
    paths=set()
    scenes=groups.get('lines',{})
    for key,(name,frames) in scenes.items():
        if (key not in SCENES or type(frames)!=int or frames<=0 or
                not re.fullmatch(r'bpstudio/'+slot+r'/scene_[a-z]+\.wav',name) or
                scenes.get(Path(name).stem[6:])!=[name,frames]):
            raise ValueError('非法场景语音')
        paths.add(Path('sound')/name)
    for key,lines in groups.get('pickup',{}).items():
        valid={f'bpstudio/{slot}/pickup_{key}_{i:02d}.wav'
               for i in range(len(PICKUP_LINES.get(key,())))}
        for name,frames in lines:
            if name not in valid or type(frames)!=int or frames<=0:
                raise ValueError('非法拾取语音')
            valid.remove(name)
            paths.add(Path('sound')/name)
    for action in ACTIONS:
        labels='|'.join(map(re.escape,FIRE_SKILLS)) if action=='fire' else 'all'
        for group in groups.get(action,()):
            for name in group:
                if not re.fullmatch(r'bpstudio/'+slot+'/'+action+rf'_(?:{labels})_\d{{2}}\.wav',name):
                    raise ValueError('非法动作语音路径')
                paths.add(Path('sound')/name)
    return paths
