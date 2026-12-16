"""Run all voice profiles against all survivor slots in a Squirrel event harness."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'src'))
import actions


def check_roster(sq):
    preamble=(HERE/'events.nut').read_text(encoding='utf8').split('dofile("mapspawn_addon.nut")',1)[0]
    case=(HERE/'scene_matrix.nut').read_text(encoding='utf8').split('// Independent roster test',1)[1]
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        for i,slot in enumerate(actions.CHARACTERS,1):
            groups={'pills':[[f'bpstudio/{slot}/pills_all_00.wav']]} if i!=32 else {}
            title='同名' if i in (1,2) else f'角色 {i}'
            for path,content in actions.scripts(slot,groups,title).items():
                dest=root/path.relative_to(actions.LOADER.parent)
                dest.parent.mkdir(exist_ok=True,parents=True)
                dest.write_bytes(content)
        (root/'roster_test.nut').write_text(preamble+case,encoding='utf8')
        r=subprocess.run([sq,'roster_test.nut'],cwd=root,stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT,text=True,encoding='utf8',timeout=25)
        if r.returncode or 'ERROR' in r.stdout or 'failed' in r.stdout or not r.stdout.strip().endswith('PASS'):
            raise RuntimeError(r.stdout)
        print('PASS 32 independent models, 31 voice banks, duplicate names, chat, spawn and restore')


def check(sq,code,audit):
    spec=list(actions.scene_sources(code))
    assert len(spec)==len(actions.SCENES)==46
    if audit:
        data=json.loads((audit/code/'lines.json').read_text(encoding='utf8'))
        assert set(data)==set(actions.SCENES)
        for k,event,media in spec:
            assert data[k][0]==event and (media is None or int(data[k][1])==media)
    preamble=(HERE/'events.nut').read_text(encoding='utf8').split('dofile("mapspawn_addon.nut")',1)[0]
    case=(HERE/'scene_matrix.nut').read_text(encoding='utf8').split('// Independent roster test',1)[0]
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        for slot in actions.ROLES:
            prefix=f'bpstudio/{slot}/'
            groups={key:[[prefix+key+'_all_00.wav']] for key in
                    ('idle','defib','thanks','tank','help','pills','heal','apology','special','victory')}
            groups['lines']=({k:[d[2].replace('teenangst',slot),d[3]] for k,d in data.items()}
                if audit else {k:[prefix+'scene_'+k+'.wav',44100] for k in actions.SCENES})
            actions.allowed_actions(slot,groups)
            for path,content in actions.scripts(slot,groups).items():
                dest=root/path.relative_to(actions.LOADER.parent)
                dest.parent.mkdir(exist_ok=True,parents=True)
                dest.write_bytes(content)
        (root/'matrix.nut').write_text(preamble+'\nplayers='+json.dumps(['',*actions.ROLES])+'\n'+case,encoding='utf8')
        r=subprocess.run([sq,'matrix.nut'],cwd=root,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                         text=True,timeout=25)
        if r.returncode or 'ERROR' in r.stdout or 'failed' in r.stdout or not r.stdout.strip().endswith('PASS'):
            raise RuntimeError(code+'\n'+r.stdout[-2100:])
    print('PASS',code,len(actions.ROLES),'roles, 16 survivors,',len(spec),'selectors')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('sq',type=Path)
    parser.add_argument('--audit',type=Path,help='Optional local directory of measured scene timings')
    args=parser.parse_args()
    check_roster(args.sq.resolve())
    for sex in 'FM':
        for i in range(1,7):
            check(args.sq.resolve(),f'AV{sex}{i:02}',args.audit)
