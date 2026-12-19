"""Portable regressions. Run with Python 3.11 and NumPy, no model or game required."""
from pathlib import Path
import sys
import unittest
import wave
import tempfile
import struct

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
import actions
import audio
from arms import smooth_skin, split_corners, cuff_falloff
from garments import adjust
from motion import intersects
from palette import protect_highlights
from portraits import incap_panel
from source import body_frame, humanoid, rotation, shoulder_rotation, exposed_shoulders


class ExportTests(unittest.TestCase):
    def test_default_voice_gain_and_limiter(self):
        self.assertEqual(audio.DEFAULT_GAIN_DB,12)
        source=np.repeat([1000,-1000,20000,-32768,12000],441).astype('<i2')
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'voice.wav'
            for db,expected in [(0,1000),(8,2512),(audio.DEFAULT_GAIN_DB,3981)]:
                with wave.open(str(path),'wb') as stream:
                    stream.setparams((1,2,44100,len(source),'NONE','not compressed'))
                    stream.writeframes(source.tobytes())
                audio.amplify(path,db)
                with wave.open(str(path)) as stream:
                    self.assertEqual(stream.getnframes(),len(source))
                    samples=np.frombuffer(stream.readframes(len(source)),'<i2').astype(int)
                self.assertEqual(samples[0],expected)
                if db:
                    self.assertLessEqual(np.abs(samples).max(),30000)
                else:
                    np.testing.assert_array_equal(samples,source)

    def test_vpk_filenames(self):
        filename=actions.vpk_filename
        name=actions.filename_label('  晴岚  ',encoding='gbk')
        self.assertEqual(filename('Zoey',name,9),'BP-09-晴岚.vpk')
        self.assertEqual(filename('Zoey','星遥',10,server=True),'BP-10-星遥.vpk')
        self.assertEqual(filename('Zoey',name),'BP-Zoey-晴岚.vpk')
        self.assertEqual(filename('Zoey',name,server=True),'BP-Server-Zoey-晴岚.vpk')
        self.assertEqual(filename('Zoey',''),'BP-Zoey.vpk')
        self.assertEqual(filename('Zoey','',server=True),'bp-server-zoey.vpk')
        self.assertEqual(len({filename('Zoey',name,i) for i in range(1,33)}),32)
        with self.assertRaises(ValueError):
            filename('Zoey','',1)

    def test_english_filename_fallback(self):
        for name,encoding in [('晴岚','cp1252'),('𠀋','gbk')]:
            with self.assertRaisesRegex(ValueError,'英文文件名'):
                actions.filename_label(name,encoding=encoding)
            label=actions.filename_label(name,'QingLan',encoding=encoding)
            self.assertEqual(actions.vpk_filename('Zoey',label,9),'BP-09-QingLan.vpk')
            self.assertEqual(actions.vpk_filename('Zoey',label,server=True),'BP-Server-Zoey-QingLan.vpk')
        for invalid in ('a/b','a\\b','a.vpk','晴岚','123','A'*25,'-_-','A B'):
            with self.assertRaises(ValueError):
                actions.filename_label('晴岚',invalid)

    def test_numbered_names_and_model_only(self):
        self.assertEqual(actions.display_name('  晴岚   Moon  '),'晴岚 Moon')
        for invalid in ('9','../x','a"b','a\\b','x'*25,'!bp'):
            with self.assertRaises(ValueError):
                actions.display_name(invalid)
        self.assertEqual(len(set(actions.CHARACTERS)),32)
        for slot in actions.CHARACTERS:
            manifest=actions.LOADER.parent/'bpstudio'/(slot+'.nut')
            raw=actions.scripts(slot,{},'晴岚')[manifest].decode('utf8')
            self.assertIn('displayName <- "晴岚"',raw)
            self.assertIn('clips <- {',raw)
            self.assertNotIn('survivor_',raw)

    def test_numbered_audio_isolation(self):
        files={'help':[['bpstudio/bpstudio_09/help_all_00.wav']]}
        self.assertEqual(actions.allowed_actions('bpstudio_09',files),
                         {Path('sound/bpstudio/bpstudio_09/help_all_00.wav')})
        for slot in ['bpstudio_10','bpstudio_00','bpstudio_33','teenangst']:
            with self.assertRaises(ValueError):
                actions.allowed_actions(slot,files)

    def test_custom_sound_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            rel=Path('sound/bpstudio/coach/heal_all_00.wav')
            path=base/rel
            path.parent.mkdir(parents=True)
            with wave.open(str(path),'wb') as clip:
                clip.setparams((1,2,44100,0,'NONE','not compressed'))
                clip.writeframes(b'\x10\x00'*512)
            raw=actions.sound_cache(base,{rel})
            self.assertEqual(struct.unpack_from('<5I',raw),(2,3,0,1,len(raw)-20))
            name,body=raw[20:].split(b'\0',1)
            self.assertEqual(name,br'sound\bpstudio\coach\heal_all_00.wav')
            self.assertEqual(body,bytes.fromhex('2c040000 c114112b 00 2c000000 00040000 ffffffff 00020000'))
            path.write_bytes(path.read_bytes()[:-2])
            with self.assertRaises(ValueError):
                actions.sound_cache(base,{rel})

    def test_fire_skill_coverage(self):
        expected={
            'fireball':('mgc_TacticalSkill03_01',4),
            'firespark':('mgc_TacticalSkill02_03',4),
            'fireburner':('mgc_TacticalSkill01_02',1),
            'scarletblow':('bsk_TacticalSkill01_03',4),
            'flameimpact':('bsk_TacticalSkill02_03',4),
            'volcanicrush':('bsk_TacticalSkill03_03',4),
        }
        self.assertEqual(actions.FIRE_EVENTS,
                         {f'{prefix}_{i:02d}':skill for skill,(prefix,n) in expected.items()
                          for i in range(1,n+1)})
        self.assertEqual({k for k,v in actions.ACTION_EVENTS.items() if v=='fire'},
                         set(actions.FIRE_EVENTS))
        self.assertFalse(any('ult' in k.lower() for k in actions.ACTION_EVENTS))
        slot='teenangst'
        clips=[[f'bpstudio/{slot}/fire_{skill}_00.wav'] for skill in expected]
        self.assertEqual(len(actions.allowed_actions(slot,{'fire':clips})),6)
        for invalid in ('fire_meteor','fire_ice','ult_bsk','fire_all','fire_../unknown'):
            with self.assertRaises(ValueError):
                actions.allowed_actions(slot,{'fire':[[f'bpstudio/{slot}/{invalid}_00.wav']]})
        with self.assertRaises(ValueError):
            actions.allowed_actions(slot,{'ult':clips})

    def test_feedback_selection_per_voice(self):
        def selections(code):
            return {(cue,action):media for cue,action,media in actions.action_sources(code)
                    if action in actions.FEEDBACK}
        female=selections("AVF04")
        self.assertEqual(female["Fishing_Result_Maximum","tank"],650148983)
        self.assertEqual(female["Fishing_Result_Maximum","witch"],992623146)
        self.assertEqual(female["Fishing_Result_Normal","victory"],223516955)
        self.assertEqual(female["Fishing_Result_Rare","victory"],720152026)
        self.assertIn(("etc_Revive","thanks"),female)
        self.assertNotIn(("etc_Revival","thanks"),female)
        for actor in ("AVM04","AVF01"):
            selected=selections(actor)
            self.assertFalse(any(cue.startswith("Fishing_") for cue,action in selected))
            self.assertEqual({action for cue,action in selected},set(actions.FEEDBACK))
            self.assertTrue(all(value is None for value in selected.values()))

    def test_feedback_manifest_scope(self):
        for slot in actions.ROLES:
            groups={key:[[f'bpstudio/{slot}/{key}_all_00.wav']] for key in actions.FEEDBACK}
            self.assertEqual(len(actions.allowed_actions(slot,groups)),7)
            manifest=actions.LOADER.parent/'bpstudio'/(slot+'.nut')
            data=actions.scripts(slot,groups)[manifest]
            for name in groups:
                self.assertIn(groups[name][0][0].encode(),data)
            with self.assertRaises(ValueError):
                actions.allowed_actions(slot,{'witch':groups['tank']})

    def test_pill_pair_order_and_missing_takes(self):
        self.assertEqual(actions.PILL_EVENTS,('etc_Drink','etc_FinishedDrink'))
        for cue in actions.PILL_EVENTS:
            entries={cue:[(1.0,Path('one.wav'),1.0)]}
            self.assertIsNone(actions.join_pair(None,entries,actions.PILL_EVENTS,8,None,None,None))
        self.assertNotIn('etc_Drink',actions.ACTION_EVENTS)

    def test_short_help_and_apology(self):
        self.assertEqual(actions.FEEDBACK['help'],{'Gesture_Please':{}})
        self.assertEqual(actions.FEEDBACK['apology'],{'Gesture_65408':{}})
        self.assertNotIn('Gesture_65481',actions.FEEDBACK_EVENTS)
        self.assertLessEqual(actions.MAX_HELP_SECONDS,1.8)
        # Oversized takes must not reach ffmpeg, even if included in a future bank.
        from unittest.mock import patch
        entries={'Gesture_Please':[(2.55,Path('test_560867850.wav'),2.55)]}
        with patch.object(actions,'run_tool') as run:
            with self.assertRaisesRegex(ValueError,'动作语音库不完整'):
                actions.action_banks(None,'teenangst',entries,8,None,None,None,'AVF04')
            run.assert_not_called()

    def test_waiting_voice_bank(self):
        self.assertEqual(actions.ACTION_EVENTS['etc_Waiting'],'idle')
        for slot in actions.ROLES:
            names=[f'bpstudio/{slot}/idle_all_{i:02d}.wav' for i in range(3)]
            groups={'idle':[names]}
            self.assertEqual(actions.allowed_actions(slot,groups),{Path('sound')/name for name in names})
            manifest=actions.LOADER.parent/'bpstudio'/(slot+'.nut')
            self.assertIn(b'idle =',actions.scripts(slot,groups)[manifest])
            self.assertNotIn(b'idle =',actions.scripts(slot,{})[manifest])

    def test_defib_greeting_is_separate_from_healing(self):
        self.assertEqual([name for name,action in actions.ACTION_EVENTS.items() if action=='defib'],
                         ['Gesture_Butler02'])
        self.assertNotIn('Gesture_Butler01',actions.ACTION_EVENTS)
        self.assertEqual(actions.ACTION_EVENTS['Versatile_Heal'],'heal')
        for slot in actions.ROLES:
            path=f'bpstudio/{slot}/defib_all_00.wav'
            groups={'defib':[[path]]}
            self.assertEqual(actions.allowed_actions(slot,groups),{Path('sound')/path})
            manifest=actions.LOADER.parent/'bpstudio'/(slot+'.nut')
            self.assertIn(path.encode(),actions.scripts(slot,groups)[manifest])
            self.assertNotIn(b'defib',actions.scripts(slot,{})[manifest])

    def test_pickup_pairing_and_missing_halves(self):
        lines=actions.PICKUP_LINES
        self.assertEqual(lines['bls'],[['Ult_MultiAttack_01_01','Ult_MultiAttack_01_02']])
        self.assertEqual(lines['rbl'],[['Ult_Buff_01_01','Ult_Buff_01_02']])
        self.assertEqual(lines['pfm'],[['Ult_MultiAttack_03_01','Ult_MultiAttack_02_02']])
        self.assertEqual(lines['lan'],[['Ult_SingleAttack_03_01','Ult_SingleAttack_03_02']])
        self.assertEqual(len(lines['common']),3)
        self.assertEqual(len(actions.PICKUP_EVENTS),14)
        self.assertFalse(actions.PICKUP_EVENTS.intersection(actions.ACTION_EVENTS))
        incomplete={a:[(1.0,Path('unpaired.wav'),1.0)] for group in lines.values() for a,_ in group}
        self.assertEqual(actions.pickup_bank(Path('.'),'teenangst',incomplete,8,None,None,None),{})
        name='bpstudio/teenangst/pickup_bls_00.wav'
        good={'pickup':{'bls':[[name,44100]]}}
        self.assertEqual(actions.allowed_actions('teenangst',good),{Path('sound')/name})
        for bad in ({'lan':[[name,44100]]},{'bls':[[name,0]]},{'bls':[[name,1],[name,1]]}):
            with self.assertRaises(ValueError):
                actions.allowed_actions('teenangst',{'pickup':bad})

    def test_scene_selection_and_aliases(self):
        for sex in 'FM':
            for i in range(1,7):
                spec={k:(event,media) for k,event,media in actions.scene_sources(f'AV{sex}{i:02}')}
                self.assertEqual(set(spec),set(actions.SCENES))
                self.assertNotEqual(spec['assist'],spec['plea'])
                self.assertNotEqual(spec['wake'],spec['sleepy'])
        self.assertEqual(dict((k,m) for k,_,m in actions.scene_sources('AVF04'))['praise'],223477190)
        self.assertEqual(dict((k,m) for k,_,m in actions.scene_sources('AVF01'))['praise'],1048537913)
        name='bpstudio/coach/scene_gift.wav'
        groups={'lines':{'gift':[name,18000],'agree':[name,18000]}}
        self.assertEqual(actions.allowed_actions('coach',groups),{Path('sound')/name})
        for bad in ({'gift':[name,0]}, {'agree':[name,100]}, {'gift':[name.replace('coach','biker'),100]},
                    {'gift':[name,100],'agree':[name,99]}):
            with self.assertRaises(ValueError):
                actions.allowed_actions('coach',{'lines':bad})
        entries={'etc_Itemuse02':[(1,Path('unused_1.wav'),1)],
                 'Gesture_HoldHand':[(1,Path('one.wav'),1),(2,Path('two.wav'),2)]}
        self.assertEqual(actions.scene_bank(None,'coach',entries,8,None,None,None,'AVF04'),{})

    def test_shared_action_hooks_across_all_roles(self):
        common={actions.LOADER,actions.DIRECTOR,actions.AUDIO,actions.SCENE_SCRIPT,actions.ROSTER_SCRIPT}
        shared=actions.scripts('teenangst',{})
        for slot in actions.ROLES:
            files=actions.scripts(slot,{})
            self.assertEqual(set(files),common|{actions.LOADER.parent/'bpstudio'/(slot+'.nut')})
            for path in common:
                self.assertEqual(files[path],shared[path])
        self.assertIn(b'__CollectGameEventCallbacks',shared[actions.DIRECTOR])
        self.assertNotIn(b'__CollectGameEventCallbacks',shared[actions.LOADER])

    def test_adrenaline_action_is_role_specific(self):
        self.assertEqual(actions.ACTION_EVENTS['possess_01'], 'adrenaline')
        slot='teenangst'
        path='bpstudio/teenangst/adrenaline_all_00.wav'
        old={k:[[f'bpstudio/{slot}/{k}_all_00.wav']] for k in ('heal','shove')}
        groups=dict(old,adrenaline=[[path]])
        manifest=actions.LOADER.parent/'bpstudio'/(slot+'.nut')
        self.assertNotIn(b'adrenaline',actions.scripts(slot,old)[manifest])
        self.assertIn(path.encode(),actions.scripts(slot,groups)[manifest])
        self.assertEqual(actions.allowed_actions(slot,groups)-actions.allowed_actions(slot,old),
                         {Path('sound')/path})
        with self.assertRaises(ValueError):
            actions.allowed_actions('coach',{'adrenaline':[[path]]})

    def test_short_cuff_preserves_pleats_but_long_panels_gather(self):
        offset=np.array([.08,-.08,-.32,-.62,.05])
        drop=np.array([.35,.36,.38,.32,.67])
        amount=cuff_falloff(offset,drop,1.)
        np.testing.assert_array_equal(amount[[0,1,3,4]],[0.,0.,1.,1.])
        self.assertTrue(0.<amount[2]<1.)
        np.testing.assert_allclose(amount,cuff_falloff(offset*.19,drop,.19))

    def test_glove_edge_patterns(self):
        active=(np.arange(8)[:,None] & (1<<np.arange(3)))>0
        parent,indices=split_corners(active)
        np.testing.assert_array_equal(np.bincount(parent),1+active.sum(1))
        corners=np.array([[0.,0.],[1.,0.],[0.,1.],[.5,0.],[.5,.5],[0.,.5]])
        a,b,c=corners[indices].transpose(1,0,2)
        area=(b-a)[:,0]*(c-a)[:,1]-(b-a)[:,1]*(c-a)[:,0]
        self.assertTrue((area>0).all())
        np.testing.assert_allclose(np.bincount(parent,weights=area),1.)
        for i,enabled in enumerate(active):
            mids=indices[parent==i]
            np.testing.assert_array_equal(np.unique(mids[mids>=3])-3,np.flatnonzero(enabled))

    def test_first_person_shared_edge_and_separate_uvs(self):
        # The diagonal crosses two UV charts but must have just one bone mix.
        xyz=np.array([[0,0,0],[1,0,0],[1,1,0],[0,1,0]],float)
        faces=np.array([[0,1,2],[2,3,0]])
        uv=xyz[faces,:2]*.4
        uv[1]+=.6
        slots=np.array(['body','body'])
        weights=np.array([[1.,0.],[1.,0.],[0.,1.],[0.,1.]])
        normals=np.zeros((2,3,3))
        out=smooth_skin(xyz,faces,uv,slots,weights,normals,np.array([True,True]))
        p,f,tex,kinds,w,n=out
        self.assertEqual((len(p),len(f),len(kinds)),(9,8,8))
        np.testing.assert_allclose(p[:4],xyz)
        np.testing.assert_allclose(n[:,:,2],1.)
        np.testing.assert_allclose(w.sum(1),1.)
        diag=np.flatnonzero((p==[.5,.5,0.]).all(1))
        self.assertEqual(len(diag),1)
        np.testing.assert_allclose(w[diag[0]],[.5,.5])
        np.testing.assert_allclose(np.unique(tex[f==diag[0]],axis=0),[[.2,.2],[.8,.8]])
        # Material boundaries must not grow unmatched midpoints.
        out=smooth_skin(xyz,faces,uv,slots,weights,normals,np.array([True,False]))
        np.testing.assert_array_equal(out[1],faces)

    def test_shoulder_recovers_original_rest_pose(self):
        from source import fit_shoulder
        t=np.linspace(0.,1.,11)
        original=np.tile([.04,.02,.03],(len(t),1))
        for sign in (-1,1):
            axis=np.array([sign,0.,0.])
            native=np.array([sign*.7,0.,-.7])
            straight=rotation(native,axis)
            local=original+t[:,None]*(original@straight.T-original)
            bent=local+t[:,None]*(local@straight-local)
            delta,_=fit_shoulder(native,axis,straight.T,np.eye(3),local,t,np.zeros(3),1.)
            np.testing.assert_allclose(bent+delta,original,atol=1e-8)
            end=np.array([axis])
            delta,_=fit_shoulder(native,axis,straight.T,np.eye(3),end,np.ones(1),np.ones(3),1.)
            np.testing.assert_allclose(delta,0.,atol=1e-8)

    def test_shoulder_frame_preserves_arm_radius(self):
        torso=rotation(np.array([0,0,1]),np.array([0,.07,1]))
        for sign in (-1,1):
            arm=rotation(np.array([sign,0,0]),np.array([sign*.31,-.05,-.95]))
            frames=shoulder_rotation(torso,arm,np.linspace(0,1,21))
            np.testing.assert_allclose(frames[0],torso,atol=1e-7)
            np.testing.assert_allclose(frames[-1],arm,atol=1e-7)
            np.testing.assert_allclose(np.linalg.det(frames),1,atol=1e-7)
            for axis in np.eye(3):
                np.testing.assert_allclose(np.linalg.norm(frames@axis,axis=1),1,atol=1e-7)

    def test_upper_arm_skin_excludes_sleeves_and_forearms(self):
        data=dict(names=['LeftUpperArm','LeftLowerArm','RightUpperArm','RightLowerArm'],
                  joints=np.array([[1.,0,1],[2.,0,1],[-1.,0,1],[-2.,0,1]]),
                  material_names=['M_CH_skin_F000_bdu_000','M_CH_F000_bdu_jpn_002'],
                  faces=np.arange(9).reshape(3,3),material_ids=np.array([0,1,0]),
                  xyz=np.repeat([[1.2,0,1],[-1.2,0,1],[-1.8,0,1]],3,axis=0),
                  weights=np.repeat(np.eye(4)[[0,2,2]],3,axis=0))
        self.assertEqual(exposed_shoulders(data),{'Left'})
        data['material_ids'][0]=1
        self.assertEqual(exposed_shoulders(data),set())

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
