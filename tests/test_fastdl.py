"""Portable tests with tiny, synthetic single-file VPKs. No game files required."""
import hashlib
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import actions
import fastdl
import delivery


def sample(path,number=9,title='晴岚',color=1,voice=1,extra=None):
    slot=f'bpstudio_{number:02}'
    sound=f'bpstudio/{slot}/pills_all_00.wav'
    manifest=fastdl.MANIFEST+slot+'.nut'
    groups={'pills':[[sound]]}
    wave=struct.pack('<4sI8sIHHIIHH4sIh',b'RIFF',38,b'WAVEfmt ',16,1,1,44100,88200,2,16,b'data',2,voice)
    files={manifest:actions.scripts(slot,groups,title)[Path(manifest)],
           'sound/'+sound:wave,
           fastdl.MATERIAL+slot+'/atlas.vtf':bytes([color]),
           fastdl.MATERIAL+slot+'/body.vmt':f'models/bpl4d2/{slot}/atlas'.encode()}
    for ext in fastdl.EXTS:
        files[fastdl.MODEL+slot+ext]=b'test'
    files[fastdl.MODEL+slot+'.mdl']=f'IDSTsurvivors/{slot}.mdl\0models\\bpl4d2\\{slot}\\\0'.encode()
    files.update(extra or {})
    tree=bytearray()
    payload=bytearray()
    for key,data in files.items():
        folder,name=key.rsplit('/',1)
        stem,ext=name.rsplit('.',1)
        tree.extend(f'{ext}\0{folder}\0{stem}\0'.encode())
        tree.extend(struct.pack('<IHHIIH',zlib.crc32(data),0,32767,len(payload),len(data),65535))
        payload.extend(data)
        tree.extend(b'\0\0')
    tree.append(0)
    path.write_bytes(struct.pack('<III',0x55aa1234,1,len(tree))+tree+payload)


class FastDLTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.a=self.root/'a.vpk'
        self.b=self.root/'b.vpk'
        sample(self.a)
        sample(self.b,10,'星遥')
        self.export=0

    def snapshot(self,packs,audio=True):
        self.export+=1
        folder=self.root/str(self.export)
        fastdl.stage(packs,folder,audio,lambda _:None)
        return {p.relative_to(folder).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                for p in folder.rglob('*') if p.suffix in ('.mdl','.vvd','.vtx','.phy','.vmt','.vtf','.wav')}

    def test_stable_names_and_incremental_update(self):
        first=self.snapshot([self.a,self.b])
        self.assertEqual(13,len(first))  # Two visuals and a shared audio clip.
        self.assertEqual(first,self.snapshot([self.b,self.a]))
        sample(self.a,title='新名字')
        self.assertEqual(first,self.snapshot([self.a,self.b]))
        sample(self.a,voice=2)
        audio=self.snapshot([self.a,self.b])
        self.assertEqual(1,len(audio.keys()-first.keys()))
        self.assertTrue(next(iter(audio.keys()-first.keys())).endswith('.wav'))
        sample(self.a,color=7,voice=2)
        visual=self.snapshot([self.a,self.b])
        self.assertEqual(6,len(visual.keys()-audio.keys()))
        for key in visual.keys() & audio.keys():
            self.assertEqual(visual[key],audio[key])
        self.assertEqual({k:v for k,v in visual.items() if not k.endswith('.wav')},self.snapshot([self.a,self.b],False))

    def test_reject_duplicate_or_untrusted_package(self):
        with self.assertRaisesRegex(ValueError,'重复'):
            self.snapshot([self.a,self.a])
        for bad in [{'../foreign.txt':b'bad'}, {fastdl.MANIFEST+'bpstudio_09.nut':b'not a roster'}]:
            sample(self.a,extra=bad)
            with self.assertRaises(ValueError):
                self.snapshot([self.a])
        sample(self.a)
        self.a.write_bytes(self.a.read_bytes()[:-1])
        with self.assertRaises(ValueError):
            self.snapshot([self.a])

    def test_cloud_host(self):
        self.assertEqual(delivery.cloud_url('203.0.113.10'),'http://203.0.113.10:8080/')
        self.assertEqual(delivery.cloud_url('203.0.113.10:8800'),'http://203.0.113.10:8800/')
        for value in ('0.0.0.0','127.0.0.1','999.0.0.1','1.2.3.4:65536','1.2.3.4:42','1.2.3.4;foo','1.2.3.4:'):
            with self.assertRaises(ValueError):
                delivery.cloud_url(value)

    def test_mixed_uses_private_roster_and_no_global_model_switch(self):
        addon=self.root/'bundle'
        sm=self.root/'server/addons/sourcemod'
        roles=fastdl.stage([self.a,self.b],addon,True,lambda msg:None)
        (self.root/'web').mkdir()
        link=delivery.configure(self.root,addon,sm,roles,'manual','http://203.0.113.10:8080/',
                                {'bytes':12,'sha256':'0'*64,'name':'a.vpk'},True)
        self.assertEqual(link,'http://203.0.113.10:8080/index.html')
        self.assertEqual((sm/'configs/bp_view.txt').read_text().splitlines()[:2],['manual',link])
        self.assertFalse((sm/'configs/bp_fastdl.txt').exists())
        source=(addon/actions.ROSTER_SCRIPT).read_text()
        self.assertIn('bp.viewRole',source)
        self.assertNotIn('.SetModel(',source)
        self.assertNotIn('OnGameEvent_player_say',source)
        self.assertIn('bp-check.html',(self.root/'web/index.html').read_text())
        self.assertFalse(any((self.root/'web').rglob('*.nut')))

    def test_url(self):
        self.assertEqual(fastdl.base_url('https://example.org:8443/assets'),'https://example.org:8443/assets/')
        for value in ['file:///private','http://u:p@example.org','http://a/../','http://a/x?y','http://a/\nfoo','http://x/";echo']:
            with self.assertRaises(ValueError):
                fastdl.base_url(value)

    def test_many_players_keep_first_clip(self):
        groups={'pills':[['first','second']],'heal':[['heal']], 'lines':{'gift':['give',5]}}
        self.assertEqual(fastdl.trim(groups,2),{'pills':[['first']],'heal':[['heal']]})
        self.assertEqual(fastdl.trim(groups,3)['lines'],groups['lines'])


if __name__=='__main__':
    unittest.main()
