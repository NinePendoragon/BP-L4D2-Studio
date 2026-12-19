"""Portable cache regressions. Use generated data, never real user outputs."""
from pathlib import Path
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import reuse


class CacheTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.dest=self.root/'job'
        self.dest.mkdir()
        self.source=self.root/'source'
        self.source.mkdir()
        self.file=self.source/'test.vpk'
        self.file.write_bytes(b'original')
        self.store=reuse.Cache(self.root/'cache')
        self.token=reuse.key('test')
        self.store.save('result',self.token,self.source,[self.file],{'version':1})
        self.path=next(self.store.root.glob('*.zip'))

    def test_verified_independent_copies_and_refresh(self):
        self.file.write_bytes(b'edited')
        self.assertIsNone(self.store.load('visual',self.token,self.dest))
        self.assertIsNone(self.store.load('result',reuse.key('changed'),self.dest))
        self.assertEqual(self.store.load('result',self.token,self.dest),{'version':1})
        out=self.dest/self.file.name
        self.assertEqual(out.read_bytes(),b'original')
        out.unlink()
        fresh=reuse.Cache(self.store.root,refresh=True)
        self.assertIsNone(fresh.load('result',self.token,self.dest))
        fresh.save('result',self.token,self.source,[self.file],{'version':2})
        self.assertEqual(self.store.load('result',self.token,self.dest),{'version':2})
        self.assertEqual(out.read_bytes(),b'edited')

    def test_incomplete_corrupt_or_misplaced_entries_are_misses(self):
        with zipfile.ZipFile(self.path) as z:
            manifest=z.read('_cache.json')
        for name in (self.file.name,'../outside','C:/outside'):
            with zipfile.ZipFile(self.path,'w') as z:
                info=json.loads(manifest)
                info['files']={name:reuse.digest(self.file)}
                z.writestr('_cache.json',json.dumps(info))
                z.writestr(name,b'corrupt' if name==self.file.name else b'original')
            self.assertIsNone(self.store.load('result',self.token,self.dest))
            self.assertFalse(list(self.dest.iterdir()))
            self.assertFalse((self.root/'outside').exists())
        self.path.write_bytes(b'truncated')
        self.assertIsNone(self.store.load('result',self.token,self.dest))
        self.assertEqual(self.store.hits,[])

    def test_trim_respects_other_files_and_most_recent_use(self):
        other=self.store.root/'user.zip'
        other.write_bytes(b'preserve')
        os.utime(self.path,(1,1))
        self.store.save('body',self.token,self.source,[self.file],{})
        newest=next(self.store.root.glob('body-*.zip'))
        self.store.trim(newest.stat().st_size)
        self.assertTrue(newest.exists())
        self.assertFalse(self.path.exists())
        self.assertEqual(other.read_bytes(),b'preserve')

    def test_audio_and_model_dependencies(self):
        (self.root/'voice').mkdir()
        (self.root/'src').mkdir()
        test=self.root/'src/tool.py'
        test.write_text('one')
        def inputs():
            return reuse.inputs(self.root,self.root,[],None,'auto',None)
        with patch.dict(os.environ,{},clear=True):
            original=inputs()
            (self.root/'voice/lines.json').write_text('[]')
            changed=inputs()
            self.assertEqual(original[0],changed[0])
            self.assertNotEqual(original[1],changed[1])
            os.environ['BP_ACCESSORIES']='1'
            self.assertNotEqual(inputs()[0],original[0])
            del os.environ['BP_ACCESSORIES']
            test.write_text('two')
            self.assertNotEqual(inputs()[0],original[0])

    def test_unwritable_cache_does_not_block_export(self):
        blocked=reuse.Cache(self.file)
        blocked.save('result',self.token,self.source,[self.file],{})
        self.assertFalse(blocked.enabled)
        self.assertEqual(self.file.read_bytes(),b'original')
