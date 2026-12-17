"""Voice timing and per-survivor controller regression tests with synthetic data."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import wave

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import delivery


class JawTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_voice_is_unchanged_and_silence_stays_closed(self):
        p=self.root/'test.wav'
        with wave.open(str(p),'wb') as f:
            f.setparams((1,2,44100,0,'NONE',''))
            f.writeframes(b'\x00\x00'*2940+b'\x00\x20'*2940+b'\x00\x00'*2940)
        before=p.read_bytes()
        self.assertEqual(delivery.voice_envelope(p),'090')
        self.assertEqual(p.read_bytes(),before)
        p.write_bytes(b'broken')
        self.assertEqual(delivery.voice_envelope(p),'')

    def test_jaw_index_comes_from_model(self):
        p=self.root/'test.mdl'
        for slot in (40,42):
            mdl=bytearray(2048)
            mdl[:4]=b'IDST'
            struct.pack_into('<iii',mdl,268,slot+8,300,2)
            pointer=300+slot*20
            struct.pack_into('<i',mdl,pointer+4,1800-pointer)
            mdl[1800:1809]=b'jaw_drop\0'
            p.write_bytes(mdl)
            self.assertEqual(delivery.jaw_index(p),slot)
            p.write_bytes(mdl[:600])
            self.assertEqual(delivery.jaw_index(p),-1)

    def test_only_verified_slots_are_driven(self):
        scripts=self.root/'scripts/vscripts/bpstudio'
        scripts.mkdir(parents=True)
        for name in ('audio_rc17.nut','scenes_rc17.nut'):
            (scripts/name).write_text('EmitSoundOn(clip,p)')
        (scripts/'roster_rc17.nut').write_text('')
        bank=self.root/'sound/bpstudio/fastdl'
        bank.mkdir(parents=True)
        with wave.open(str(bank/'test.wav'),'wb') as f:
            f.setparams((1,2,44100,0,'NONE',''))
            f.writeframes(b'\x00\x20'*2940)
        models=self.root/'models/survivors'
        models.mkdir(parents=True)
        slots=[f'tag{i}' for i in range(8)]
        roster=[dict(model='valid',rigs=slots)]
        delivery.stage_jaws(self.root,roster)
        self.assertEqual((scripts/'roster_rc17.nut').read_text(),'')
        for i in (0,6):
            mdl=bytearray(2048)
            mdl[:4]=b'IDST'
            struct.pack_into('<iii',mdl,268,52,300,2)
            pointer=300+(40 if i==0 else 42)*20
            struct.pack_into('<i',mdl,pointer+4,1800-pointer)
            mdl[1800:1809]=b'jaw_drop\0'
            (models/(slots[i]+'.mdl')).write_bytes(mdl)
        delivery.stage_jaws(self.root,roster)
        source=(scripts/'roster_rc17.nut').read_text()
        self.assertIn('[42, -1, -1, -1, -1, 40, -1, -1]',source)
        self.assertIn('["bpstudio/fastdl/test.wav"]="9"',source)
        for name in ('audio_rc17.nut','scenes_rc17.nut'):
            self.assertEqual((scripts/name).read_text(),'::BPStudioAudioRC17.emitVoice(clip,p)')
