"""Portable regressions. Run with Python 3.11 and NumPy, no model or game required."""
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from garments import adjust
from motion import intersects
from palette import protect_highlights
from portraits import incap_panel
from source import body_frame, humanoid


class ExportTests(unittest.TestCase):
    def test_uniform_frame(self):
        src = {k: np.array(v, float) for k, v in dict(
            Hips=[0,0,.8], Neck=[0,-.04,1.2], Head=[0,-.05,1.3],
            LeftUpperArm=[.17,0,1.1], RightUpperArm=[-.17,0,1.1]).items()}
        dst = {key: v * 48 for key, v in src.items()}
        dst['Hips'][2] -= 5
        dst['Head'][1] -= 1
        scale, rot, base = body_frame(src, dst)
        np.testing.assert_allclose(rot.T @ rot, np.eye(3), atol=1e-7)
        self.assertGreater(np.linalg.det(rot), .999)
        self.assertAlmostEqual(base[2], scale * src['Hips'][2])
        self.assertTrue(42 < scale < 48)

    def test_wide_sleeve_keeps_area(self):
        names = list(humanoid())
        joints = np.zeros((len(names),3))
        for side, sign in [('Left',1),('Right',-1)]:
            for i, joint in enumerate(['UpperArm','LowerArm','Hand'],1):
                joints[names.index(side+joint)] = (sign*i,0,2)
        # A hanging panel and its mirrored twin, away from the elbow seam.
        x,z = np.meshgrid(np.linspace(2.15,2.9,9), np.linspace(.55,1.95,12))
        left = np.stack([x.ravel(),np.full(x.size,.08),z.ravel()],axis=1)
        xyz = np.concatenate([left,left*[-1,1,1]])
        grid = np.arange(x.size).reshape(x.shape)
        ids = grid[:-1,:-1].ravel()
        n = x.shape[1]
        faces = np.vstack([ids[:,None]+[0,1,n], ids[:,None]+[1,n+1,n]])
        faces = np.vstack([faces,faces[:,::-1]+x.size])
        weights = np.zeros((len(xyz),len(names)))
        weights[:x.size,names.index('LeftLowerArm')]=1
        weights[x.size:,names.index('RightLowerArm')]=1
        data = dict(xyz=xyz, weights=weights, joints=joints, names=names, faces=faces,
                    normals=np.broadcast_to([0.,-1.,0.],(len(faces),3,3)),
                    material_names=['M_CH_bdu_sample'],material_ids=np.zeros(len(faces),int))
        def area(p):
            a,b,c=p[faces].transpose(1,0,2)
            return np.linalg.norm(np.cross(b-a,c-a),axis=1).sum()/2
        result, w, normals = adjust(data)
        self.assertGreater(area(result)/area(xyz),.70)
        self.assertLess(area(result)/area(xyz),1.12)
        np.testing.assert_allclose(w.sum(1),1)
        np.testing.assert_allclose(np.linalg.norm(normals,axis=-1),1)
        np.testing.assert_allclose(result[x.size:],result[:x.size]*[-1,1,1])

    def test_highlights_and_alpha(self):
        px=np.array([[.5,.32,.3,.2],[.95,.8,.65,.9],[1.,1.,1.,1.]])
        ref=px.copy()
        protect_highlights(px,np.array([1.,1.,0.,1.]*len(px)))
        np.testing.assert_array_equal(px[0],ref[0])
        np.testing.assert_array_equal(px[:,3],ref[:,3])
        self.assertTrue(.69<px[1,0]<px[2,0]<.75)
        np.testing.assert_allclose(px[1,:3]/px[1,0],ref[1,:3]/ref[1,0])

    def test_incap_overlay(self):
        panel=incap_panel(np.ones((52,52,4)))[::-1]
        self.assertTrue((panel[6:58,23:75]==1).all())
        self.assertLess(panel[64:80,25:212,:3].max(),.05)
        self.assertFalse(panel[112:,:,3].any())

    def test_cloth_intersections_count_each_source_once(self):
        tri=np.array([[[0,0,0],[2,0,0],[0,2,0]],[[.3,.3,-1],[.3,.3,1],[.9,.5,1]]])
        self.assertEqual(intersects(tri,[0],[1,1]),1)
        self.assertEqual(intersects(tri,[0],[0]),0)


if __name__ == '__main__':
    unittest.main()
