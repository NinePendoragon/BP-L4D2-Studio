"""Regression tests for mixed-mode audio assembly, including rigs without a jaw."""
from pathlib import Path
import sys
import tempfile
import unittest
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
import delivery


class MixedAudioTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.scripts = self.root/'scripts/vscripts/bpstudio'
        self.scripts.mkdir(parents=True)
        self.bank = self.root/'sound/bpstudio/fastdl'
        self.bank.mkdir(parents=True)
        (self.scripts/'roster_rc17.nut').write_text('bp.tell <- function() {}')
        for f in ('audio_rc17.nut', 'scenes_rc17.nut'):
            (self.scripts/f).write_text('EmitSoundOn(sound,p)')

    def clip(self, rate=44100):
        with wave.open(str(self.bank/'test.wav'), 'wb') as w:
            w.setparams((1, 2, rate, 0, 'NONE', ''))
            w.writeframes(bytes(12345 * 2))

    def test_exact_duration_without_jaw_rig(self):
        self.clip()
        delivery.prepare_view(self.root, self.root/'sm', [], 'manual', '')
        s = (self.scripts/'roster_rc17.nut').read_text()
        self.assertIn('["bpstudio/fastdl/test.wav"]=12345', s)
        self.assertNotIn('bp.jawSlots <-', s)
        for f in ('audio_rc17.nut', 'scenes_rc17.nut'):
            self.assertEqual((self.scripts/f).read_text(), '::BPStudioAudioRC17.emitVoice(sound,p)')

    def test_muted_roster(self):
        delivery.prepare_view(self.root, self.root/'sm', [], 'manual', '')
        self.assertIn('bp.voiceTimes <- {\n}', (self.scripts/'roster_rc17.nut').read_text())

    def test_unexpected_rate_rejected(self):
        self.clip(22050)
        with self.assertRaises(ValueError):
            delivery.stage_voice_timing(self.root)
