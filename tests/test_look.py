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

    def test_keep_complete_face_across_lods(self):
        def sample(materials,offset):
            count=3*len(materials)
            return dict(xyz=np.arange(count*3).reshape(-1,3)+offset,
                        faces=np.arange(count).reshape(-1,3),
                        uv=np.full((len(materials),3,2),offset),
                        normals=np.ones((len(materials),3,3)),
                        slots=np.repeat('body',len(materials)),
                        weights=np.ones((count,1)),controls=np.full((count,4),offset),
                        material_ids=np.array(materials),
                        material_names=np.array(['m_eye_l','m_brw_x','m_nose_x','m_bdu_x','m_bdl_x']))
        near=sample([0,1,2,3,3,4,4,4,4,4],50)
        near['material_names']=np.append(near['material_names'],'BP_ink')
        far=sample([0,3,4],0)
        result=look.reuse_detail(near,far,shoulders=True)
        np.testing.assert_array_equal(result['material_ids'],[4,0,1,2,3,3])
        np.testing.assert_array_equal(result['xyz'][result['eye_vertices']],near['xyz'][:3])
        np.testing.assert_array_equal(result['uv'][1:],near['uv'][:5])
        np.testing.assert_array_equal(result['controls'][result['faces'][0]],0)
        self.assertEqual(len(far['faces']),3)

    def test_no_ink_inside_eye_socket(self):
        xyz=np.array([[-1.,0,0],[1.,0,0],[0,0,.1],
                      [-.1,0,0],[.1,0,0],[0,0,.1],
                      [-.5,0,-2],[.5,0,-2],[0,0,-1.8]])
        result=look.silhouette(xyz,np.arange(9).reshape(-1,3),np.ones((9,1)),
                               ['m_eye_R','m_fac_skin','m_fac_skin'],['Head'])
        np.testing.assert_array_equal(result[-1],[6,7,8])

    def test_neutral_shape_comes_from_smd(self):
        import struct
        ref=bytearray(512)
        struct.pack_into('<ii',ref,268,3,288)
        for i,name in enumerate((b'jaw_drop',b'left_mouth_drop',b'right_mouth_drop')):
            base=288+20*i
            start=380+i*32
            struct.pack_into('<iiiff',ref,base,360-base,start-base,0,0.,1.)
            ref[start:start+len(name)]=name
        ref[360:365]=b'mouth'
        xyz=np.array([[0.,0,60],[0,0,57],[.18,0,57],[2,0,57]])
        data=dict(eye_vertices=[0],controls=np.zeros((4,4)),faces=np.array([[1,2,3]]))
        data['controls'][1,0]=1.
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            qc=root/'survivor.qc'
            qc.write_text('$body character "model0.smd"')
            look.write_face(root,ref,data,(xyz,np.zeros((1,3,3))),[])
            self.assertNotIn('defaultflex',qc.read_text())
            self.assertIn('flex "bp_open" frame 1',qc.read_text())
            text=(root/'face.vta').read_text()
            self.assertEqual(text.count('0.180000 0.000000 57.000000'),2)
            self.assertNotIn('2.000000 0.000000 57.000000',text)

    def test_closed_mouth_profiles_and_flexes(self):
        # A skin band around an open mouth. Each half has five lip vertices.
        x=np.array([-.09,-.05,0.,.05,.09])
        ring=np.column_stack([np.r_[x,x[::-1]],np.full(10,-.08),
                              np.repeat([-.54,-.56],5)])
        outer=ring.copy()
        outer[:,0]*=2.4
        outer[:,2]=np.repeat([-.34,-.80],5)
        points=np.vstack([ring,outer,[-.5,0,0],[.5,0,0]])
        edges=np.arange(10)
        after=(edges+1)%10
        faces=np.vstack([np.column_stack([edges,after,after+10]),
                         np.column_stack([edges,after+10,edges+10])])
        controls=np.zeros((len(points),4))
        controls[5:10,0]=1.
        controls[[0,4],1]=1.
        def sample(profile,outline=True):
            data=dict(xyz=points.copy(),controls=controls.copy(),eye_vertices=[20,21],
                      faces=faces.copy(),normals=np.zeros((20,3,3)),uv=np.zeros((20,3,2)),
                      slots=np.full(20,'body'),material_names=np.array(['bp_fac_skin']),
                      material_ids=np.zeros(20,int),weights=np.ones((22,1)),
                      mouth_mesh='SK_CH_F100_mou_01_'+profile)
            look.neutral_mouth(data,outline)
            return data
        profiles=[]
        for profile in ('101','502','001'):
            data=sample(profile)
            p=data['xyz']
            np.testing.assert_array_equal(p[10:22],points[10:22])
            np.testing.assert_array_equal(p[:10,:2],points[:10,:2])
            self.assertLess(abs(p[:5,2]-p[9:4:-1,2]).max(),.001)
            ink=data['slots']=='ink'
            self.assertEqual(ink.sum(),8)
            self.assertTrue((data['uv'][ink,:,0]>.8).all())
            moves=look.expressions(data,p*100)
            self.assertLess(moves['open'][7,2],-.1)
            self.assertTrue((moves['open'][22:]==0).all())
            self.assertGreater(moves['smile'][22,2],0.)
            profiles.append(p[2,2]-p[0,2])
        self.assertLess(profiles[0],0.)
        self.assertGreater(profiles[1],profiles[2])
        compact=sample('101',False)
        self.assertEqual(len(compact['xyz']),22)
        np.testing.assert_allclose(compact['xyz'][:5,2],compact['xyz'][9:4:-1,2])
        pixels=np.frombuffer(look.ink_pixels(),np.uint8).reshape(16,16,3)
        self.assertGreater(pixels[8,14,2],pixels[8,8,2])

    def test_only_smooth_connected_shoulder_surfaces(self):
        import garments
        names=['Hips','LeftUpperLeg','LeftLowerLeg','RightUpperLeg','RightLowerLeg',
               'LeftUpperArm','LeftLowerArm']
        joints=np.array([[0,0,0],[1,0,0],[1,0,-1],[-1,0,0],[-1,0,-1],
                         [1,0,1],[2,0,1]],float)
        points=np.array([[1,0,1],[1.1,0,1],[1,.1,1],[1.1,.1,1],[1.2,.1,1],[1.1,.2,1]])
        weights=np.eye(len(names))[[5,0,0,5,0,0]]
        data=dict(xyz=points,names=names,joints=joints,faces=np.arange(6).reshape(2,3),
                  material_names=['bp_skin_bdu_000','accessory'],material_ids=[0,1])
        np.testing.assert_array_equal(garments.bend_weights(data,weights),weights)
        updated=garments.bend_weights(dict(data,rest_axes=np.eye(3)[:2]),weights)
        self.assertLess(updated[0,5],1.)
        self.assertGreater(updated[1,5],0.)
        np.testing.assert_array_equal(updated[3:],weights[3:])
        np.testing.assert_allclose(updated.sum(1),1.)
        self.assertTrue((updated>=0).all())

        # Stitch a separate sleeve island to the skin. Its seam weights
        # must match even if the two adjoining triangles differ.
        points[3]=points[0]
        data['material_names'][1]='bp_bdu_cloth'
        stitched=garments.bend_weights(dict(data,rest_axes=np.eye(3)[:2]),weights)
        np.testing.assert_array_equal(stitched[[0,3]],weights[[0,3]])
        self.assertTrue((stitched[[1,4],5]>0).all())

    def test_native_transfer_does_not_move_eyes_or_unrelated_materials(self):
        xyz=np.array([[-.5,0,0],[.5,0,0],[0,0,-.1],
                      [-.1,0,-.55],[.1,0,-.55],[0,.01,-.57],[0,0,-.55]])
        faces=np.array([[0,1,2],[3,4,5],[3,4,6]])
        materials=['M_mouth','M_mouth','M_har_front']
        sample=dict(base=xyz[:6],M_shout_03=np.tile([.02,0,-.1],(6,1)),
                    M_smile_01=np.tile([.01,0,.02],(6,1)))
        def transfer():
            return look.mouth_deltas(sample,xyz,faces,materials,[0,1])
        result=transfer()
        np.testing.assert_allclose(result['M_shout_03'][3:6],sample['M_shout_03'][3:6])
        for delta in result.values():
            np.testing.assert_array_equal(delta[[0,1,2,6]],0)
        sample['base']=sample['base']+.02
        self.assertEqual(transfer(),{})

    def test_native_targets_relative_to_closed_bind(self):
        x=np.linspace(-.09,.09,5)
        ring=np.column_stack([np.r_[x,x[::-1]],np.full(10,-.08),np.repeat([-.54,-.56],5)])
        outer=ring.copy()
        outer[:,2]=np.repeat([-.34,-.8],5)
        p=np.vstack([ring,outer,[-.5,0,0],[.5,0,0]])
        edges=np.arange(10)
        after=(edges+1)%10
        faces=np.vstack([np.column_stack([edges,after,after+10]),
                         np.column_stack([edges,after+10,edges+10])])
        controls=np.zeros((len(p),4))
        controls[5:10,0]=1.
        opened=np.zeros_like(p)
        opened[:5,2]=.07
        opened[5:10,2]=-.1
        smile=np.zeros_like(p)
        smile[[0,4],0]=[-.01,.01]
        d=dict(xyz=p.copy(),controls=controls,eye_vertices=[20,21],faces=faces,
               normals=np.zeros((20,3,3)),uv=np.zeros((20,3,2)),
               slots=np.full(20,'body'),material_names=np.array(['bp_fac_skin']),
               material_ids=np.zeros(20,int),weights=np.ones((22,1)),
               mouth_mesh='SK_CH_F100_mou_01_101',M_shout_03=opened,M_smile_01=smile)
        look.neutral_mouth(d,True)
        frame=np.array([[2.,0,0],[0,0,2.],[0,-2.,0]])
        bind=d['xyz']@frame
        self.assertFalse(np.allclose(bind[:10],p[:10]@frame))
        moves=look.expressions(d,bind,frame)
        for key,target in [('open',opened),('smile',smile)]:
            self.assertEqual(moves[key].shape,bind.shape)
            np.testing.assert_allclose((bind+moves[key])[:len(p)],(p+target)@frame)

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
