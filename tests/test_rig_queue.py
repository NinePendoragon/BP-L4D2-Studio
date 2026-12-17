"""Exercise independent-model scheduling without a local game or Windows SDK."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import rigs


class RigQueueTests(unittest.TestCase):
    def run_queue(self,paired):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            for n in range(3):
                (folder/f'mesh{n}.npz').write_bytes(bytes([n]))
            completed=[]
            progress=[]
            def worker(args,env,capture_output):
                work,name,clothing,slot=args[-4:]
                self.assertEqual((Path(work).name,clothing,slot),(name,'0','bpstudio_09'))
                self.assertEqual(env['OPENBLAS_NUM_THREADS'],'1')
                if name=='Bill':
                    (Path(work)/'partial').touch()
                    return SimpleNamespace(returncode=1)
                completed.append(name)
                return SimpleNamespace(returncode=0)

            def serial(work,name,clothing,slot):
                self.assertFalse(clothing)
                self.assertFalse((work/'partial').exists())
                self.assertEqual((work/'mesh2.npz').read_bytes(),bytes([2]))
                completed.append(name)

            modules=dict(build=SimpleNamespace(progress=lambda n,msg:progress.append(n)),
                         source=SimpleNamespace(ROLES=['Zoey','Bill','Ellis','Coach']),
                         fastdl=SimpleNamespace(read_pack=lambda p:['bpstudio_09']),
                         worker=SimpleNamespace(run_tool=worker))
            with patch.dict(sys.modules,modules), patch.object(rigs,'_can_pair',return_value=paired), \
                    patch.object(rigs,'_compile_one',side_effect=serial) as fallback, \
                    patch.object(rigs,'bundle',return_value='ready') as bundle:
                self.assertEqual(rigs.compile_set(None,folder,'Zoey',False,folder),'ready')
                self.assertCountEqual(completed,['Bill','Ellis','Coach'])
                self.assertEqual(fallback.call_count,1 if paired else 3)
                self.assertEqual(progress,sorted(progress))
                bundle.assert_called_once()

    def test_isolated_workers_and_serial_retry(self):
        self.run_queue(True)

    def test_serial_on_limited_hosts(self):
        self.run_queue(False)
