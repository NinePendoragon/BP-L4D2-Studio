"""Offline checks for the Studio to Source surface and expression transfer."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import arms
import look
from source import humanoid


class SurfaceTests(unittest.TestCase):
    def test_outline_tracks_scene_light(self):
        material=look.outline_material('slot')
        self.assertTrue(material.startswith('"VertexLitGeneric"'))
        self.assertIn('"models/bpl4d2/slot/ink"', material)
        self.assertIn('"$halflambert" "1"', material)
        for flag in ('$nocull','$selfillum','$translucent','$additive'):
            self.assertNotIn(flag,material)

    def test_warp(self):
        data=look.warp_tga()
        pixels=np.frombuffer(data,dtype='u1',offset=18).reshape(16,256,3)
        self.assertTrue((pixels[0]==pixels[-1]).all())
        self.assertTrue((np.diff(pixels.astype(int),axis=1)>=0).all())
        self.assertTrue(pixels[0,0,0]>pixels[0,0,2])
        self.assertTrue(pixels.max()<=128)
        self.assertTrue(pixels.min()>0)
        np.testing.assert_allclose(pixels[0,::-1,::-1]/127.5,
                                   look.diffuse(np.linspace(1,0,256)),atol=.004)

    def test_pad_keeps_transparency(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)
            size=64
            header=bytearray(18)
            header[2],header[12],header[14],header[16],header[17]=2,size,size,32,8
            img=np.zeros((size,size,4),np.uint8)
            img[8,8]=[47,52,100,255]
            img[9,9]=[2,4,8,0]
            (p/'atlas.tga').write_bytes(header+img.tobytes())
            for level in range(3):
                uv=np.array([[[8,8],[14,8],[8,14]],[[22,22],[24,22],[22,24]]])/size
                np.savez(p/f'mesh{level}.npz',uv=uv,slots=['body','cutout'])
            self.assertGreater(look.pad_atlas(p),0)
            out=np.fromfile(p/'atlas.tga',np.uint8,offset=18).reshape(img.shape)
            np.testing.assert_array_equal(out[:,:,3],img[:,:,3])
            np.testing.assert_array_equal(out[10,10,:3],img[8,8,:3])
            np.testing.assert_array_equal(out[9,9],img[9,9])
            self.assertFalse(out[22,22].any())

    def test_clean(self):
        data=dict(xyz=np.eye(3),faces=np.array([[0,1,2],[1,1,1]]),
                  normals=np.zeros((2,3,3)),uv=np.zeros((2,3,2)),
                  material_ids=np.array([5,6]),slots=np.array(['body','glass']))
        look.clean(data)
        self.assertEqual(data['material_ids'].tolist(),[5])
        self.assertEqual(data['slots'].tolist(),['body'])
        np.testing.assert_allclose(np.linalg.norm(data['normals'],axis=2),1.)

    def test_hull_keeps_bind_and_reverses_winding(self):
        xyz=np.array([[0.,0,0],[1.,0,0],[0.,1,0],[0.,0,1]])
        w=np.ones((4,1))
        p,n,f,m,ids=look.silhouette(xyz,np.array([[0,1,2],[0,2,3]]),w,
                                    ['A_har_0','A_eye_0'],['Head'])
        self.assertEqual(f.tolist(),[[2,1,0]])
        np.testing.assert_allclose(m,w[ids])
        self.assertTrue((p[:,2]>0).all() and (n[:,2]<0).all())

    def test_face_mask(self):
        data=dict(eye_vertices=[1],controls=np.ones((4,4)))
        xyz=np.array([[0,0,0],[0,0,60],[1,0,57],[1,0,66]],float)
        moves=look.expressions(data,xyz)
        self.assertLess(moves['open'][2,2],0)
        self.assertGreater(moves['smile'][2,2],0)
        for value in moves.values():
            self.assertFalse(value[1].any() or value[3].any())

    def test_secondary(self):
        xyz=np.zeros((40,3))
        xyz[:,2]=np.linspace(0,3,40)
        data=dict(xyz=xyz,controls=np.tile([0.,0,1,0],(40,1)))
        bones={humanoid()['Head']:(0,'head',-1,np.eye(4),())}
        ids=np.zeros((40,3),int)
        w=np.tile([1.,0,0],(40,1))
        plans=[]
        for level in range(3):
            _,_,indices,result=look.secondary(data,bones,(xyz,None,ids,w),level,plans)
            self.assertEqual(len(plans),1)
            self.assertTrue(indices[0,2]==1 and indices[-1,2]==0)
            np.testing.assert_allclose(result.sum(1),1)
            self.assertLessEqual(result.max(0)[2],.62)
        self.assertFalse(w[:,2].any())

    def test_wrist_boundary(self):
        xyz=np.array([[0.,0,0],[1.,0,0],[1.,1,0],[0.,1,0],[.6,.6,.12]])
        start=xyz.copy()
        f=np.array([[0,1,4],[1,2,4],[2,3,4],[3,0,4]])
        w=np.zeros((len(xyz),18))
        w[:,2]=1
        arms.relax_palm(xyz,f,w,False)
        np.testing.assert_array_equal(xyz[:4],start[:4])
        self.assertLessEqual(np.linalg.norm(xyz[4]-start[4]),.045001)
        self.assertGreater(np.linalg.norm(xyz[4]-start[4]),.01)


if __name__=='__main__':
    unittest.main()
