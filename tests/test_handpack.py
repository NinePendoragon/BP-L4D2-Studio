"""Check the RC26 selectors without a running game."""
import re
import numpy as np
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import handpack as hp
import stock


def alpha(vmt,signal,output='$alpha'):
    text=vmt.decode('ascii')
    vars={k:float(v) for k,v in re.findall(r'"(\$\w+)" "([0-9.]+)"',text)}
    for proxy,body in re.findall(r'(\w+) \{ ([^{}]+) \}',text):
        fields=dict(re.findall(r'(\w+) "([^"]+)"',body))
        if proxy=='ConVar':
            assert fields['convar']=='sv_rollspeed'
            value=signal
        elif proxy=='Frac':
            value=vars[fields['srcVar1']]%1
        elif proxy in ('Multiply','Subtract','Divide'):
            a,b=vars[fields['srcVar1']],vars[fields['srcVar2']]
            value={'Multiply':a*b,'Subtract':a-b,'Divide':a/b}[proxy]
        elif proxy=='Equals':
            value=vars[fields['srcVar1']]
        elif proxy=='LessOrEqual':
            low=vars[fields['srcVar1']]<=vars[fields['srcVar2']]
            value=vars[fields['lessEqualVar' if low else 'greaterVar']]
        else:
            raise AssertionError(proxy)
        vars[fields['resultVar']]=np.float32(value)
    return vars[output]


class TestHands(unittest.TestCase):
    def test_local_hands_and_teammate_portraits(self):
        slots=[1,2,3,4]
        layers=[hp.material('original',slots,True,True)]+[hp.material('bp',[n],False,True) for n in slots]
        self.assertTrue(all(b'$alphatest' in x and b'$translucent' not in x for x in layers))
        panels=[hp.panel_material('test',j,4) for j in range(8)]
        for frames in [[0]*8,[4]*8,[4,0,3,1,0,1,2,3],[0,4,1,2,0,1,2,4]]:
            for own in range(5):
                signal=512+own+8*sum(n*5**j for j,n in enumerate(frames))
                self.assertEqual([alpha(x,signal,'$frame') for x in panels],frames)
                self.assertEqual([alpha(x,signal) for x in layers],[int(j==own) for j in range(5)])
        self.assertEqual([alpha(x,200,'$frame') for x in panels],[0]*8)
        self.assertEqual([alpha(x,200) for x in layers],[1,0,0,0,0])

    def test_sparse_roster(self):
        slots=[1,4,32]
        layers=[hp.material('original',slots,True)]+[hp.material('bp',[n],False) for n in slots]
        for number in [-200,0,1,2,3,4,5,31,32,33]:
            expected=slots.index(number)+1 if number in slots else 0
            self.assertEqual([alpha(x,200+number) for x in layers],[int(i==expected) for i in range(4)])

    def test_missing_or_mismatched_roster(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            for src in [{},{2:()},{1:()}]:
                with self.assertRaises(ValueError):
                    hp.build(base,[dict(number=1,model='invalid')],src,base/'dest')
                self.assertFalse((base/'dest').exists())

    def test_local_ranges(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            index=base/'pak01_dir.vpk'
            files={'models/a.mdl':base/'a','models/b.vvd':base/'b'}
            for name,p in files.items():
                p.write_bytes(name.encode()*15)
            hp.sync_server.vpk(index,files)
            loc={}
            data=dict(stock.entries(index,{k.encode():k for k in files},loc))
            self.assertEqual(set(loc),set(files))
            for name,parts in loc.items():
                self.assertEqual(data[name.encode()],b''.join(p.read_bytes()[i:i+n] for p,i,n in parts))
