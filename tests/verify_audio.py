"""Test local reaction packs for all eight survivors. Never retain the extracted audio."""
import sys
import tempfile
import wave
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from audio import build_voice,originals,fmt,check_pcm,EVENTS,trim_padding
from build import GAME,ROLES,validate_payload


def invalid_audio(folder):
    path=folder/'silent.wav'
    with wave.open(str(path),'wb') as stream:
        stream.setparams((1,2,22050,0,'NONE','not compressed'))
        stream.writeframes(b'\0'*2000)
    assert trim_padding(path) is None
    for size in (2044,200):
        path.write_bytes(path.read_bytes()[:size])
        try:
            check_pcm(path,(22050,1,2,1000))
        except ValueError:
            continue
        raise AssertionError('invalid audio accepted')


def padding(folder):
    path=folder/'padded.wav'
    with wave.open(str(path),'wb') as stream:
        stream.setparams((1,2,1000,0,'NONE','not compressed'))
        stream.writeframes(bytes(400)+b'\x00\x80'*100+bytes(400))
    assert trim_padding(path)==(.19,.5)
    assert check_pcm(path,(1000,1,2,190))==32768


def test_rejections(folder):
    for path in ('sound/music/intro.wav','scripts/game_sounds_teengirl.txt',
                 'sound/player/survivor/voice/coach/hurtminor01.wav','sound/sound.cache'):
        p=folder/path
        p.parent.mkdir(parents=True,exist_ok=True)
        p.touch()
        for voice in (False,True):
            try:
                validate_payload(folder,'Zoey',voice)
            except ValueError:
                continue
            raise AssertionError('Unexpected file accepted '+path)
        p.unlink()


def main():
    (ROOT/'work').mkdir(exist_ok=True)
    total=0
    for i,(role,slot) in enumerate(ROLES.items()):
        with tempfile.TemporaryDirectory(dir=ROOT/'work') as tmp:
            folder=Path(tmp)
            if i==0:
                invalid_audio(folder)
                padding(folder)
                test_rejections(folder/'unexpected')
            addon=folder/'audio'
            code='AVF04' if role in ('Rochelle','Zoey') else 'AVM02'
            stats=build_voice(GAME,slot,folder/'bank',addon,code,full=False)
            jobs={path:(src,event) for src,path,event in originals(GAME,slot)}
            outputs={p.relative_to(addon) for p in addon.rglob('*.wav')}
            assert not stats['friendly_fire'] and 'friendlyfire' not in stats['coverage']
            assert sum(c['replaced'] for c in stats['coverage'].values())==len(outputs)
            assert all(name.startswith(('hurt','incapacitatedinjury')) for name in stats['shortened_hits'])
            assert outputs <= jobs.keys() and len(outputs)==stats['files']>0
            assert set(stats['kept_original'])=={k.name for k in jobs.keys()-outputs}
            assert sorted(sum(stats['kept_by_reason'].values(),[]))==sorted(stats['kept_original'])
            assert 0<=stats['recovered_by_trim']<=len(outputs)
            assert set(stats['events']) <= set(EVENTS.values())
            for key in outputs:
                assert 0<check_pcm(addon/key,fmt(jobs[key][0]))<=30000
            validate_payload(addon,role,True)
            assert stats["gain_db"]==12
            print(role,code,stats['files'],'replacements',len(stats['kept_original']),'kept',stats['recovered_by_trim'],'recovered',flush=True)
            total+=stats['files']
    print('Passed 8 sets of reactions,',total,'non-silent PCM files; silence and truncation rejected.')


if __name__=='__main__':
    main()
