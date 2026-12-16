"""Opt-in integration test using the local installation; discard media after each voice."""
import sys
import tempfile
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from actions import SCENES,scene_sources,FIRE_EVENTS,PICKUP_EVENTS,FEEDBACK,action_sources
from audio import extract, voice_code, EVENTS

(ROOT/'work').mkdir(exist_ok=True)
for gender in (0,1):
    for i in range(6):
        code=voice_code({'gender':gender,'voice_id':i},'auto')
        with tempfile.TemporaryDirectory(dir=ROOT/'work') as d:
            extract(Path(d),code)
            counts=Counter(p.stem.rsplit('_',1)[0] for p in Path(d).glob('*.wem'))
            print(code,dict(counts),flush=True)
            assert set(EVENTS.values()) <= set(counts) and counts['Versatile_Heal']>0
            assert counts['Gesture_Butler02']==1 and not counts['Gesture_Butler01'],code
            assert counts['etc_Waiting']==3,(code,counts['etc_Waiting'])
            assert counts['etc_Drink']==counts['etc_FinishedDrink']==counts['Gesture_65408']==1,code
            assert counts['Gesture_Please']==1 and not counts['Gesture_65481'],code
            if code=='AVF04':
                for cue,media in [('Gesture_Please',980730565),('Gesture_65408',964862861),
                                  ('etc_Drink',357634519),('etc_FinishedDrink',479234205)]:
                    assert (Path(d)/f'{cue}_{media}.wem').is_file(),(code,cue)
            assert counts['possess_01']==counts['throw']==1, (code, counts)
            assert sum('_Attack_S' in k for k in counts)>0
            assert set(FIRE_EVENTS)<=counts.keys(),code
            assert {k for k in counts if k.startswith('Ult_')}==PICKUP_EVENTS,code
            assert all(counts[k]==1 for k in PICKUP_EVENTS),code
            for cue,action,media in action_sources(code):
                if action not in FEEDBACK:
                    continue
                assert counts[cue],(code,cue)
                if media is not None:
                    assert (Path(d)/f'{cue}_{media}.wem').is_file(),(code,cue,media)
            if code=='AVF04':
                requested={'tank':{650148983,145942071,433198061},'witch':{666601147,992623146},
                           'special':{815462499,883607273},'victory':{53338025,223516955,720152026}}
                for group,wanted in requested.items():
                    actual=set()
                    for cue,action,media in action_sources(code):
                        if action==group:
                            actual.update(int(p.stem.rsplit('_',1)[1]) for p in Path(d).glob(cue+'_*.wem')
                                          if media is None or p.stem.endswith('_'+str(media)))
                    assert actual==wanted,(group,actual)
            selected=list(scene_sources(code))
            assert len(selected)==len(SCENES)
            for key,event,media in selected:
                if media is None:
                    assert counts[event]==1,(code,key,event)
                else:
                    assert (Path(d)/f'{event}_{media}.wem').exists(),(code,key,media)
