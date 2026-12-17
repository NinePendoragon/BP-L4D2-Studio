"""RC27 per-survivor rigs. The Linux publisher needs only the standard library."""
import base64
import hashlib
import json
from pathlib import Path
import zipfile

SLOTS=('teenangst','namvet','biker','manager','producer','mechanic','gambler','coach')
EXTS=('.mdl','.vvd','.dx90.vtx','.phy')


def bundle(package,role,compiled,out):
    import fastdl
    from source import ROLES
    slot,_,visual,*_=fastdl.read_pack(package)
    asset,_=fastdl.version_model(slot,visual)
    target=out/('BP-Rigs-'+slot[-2:]+'.zip')
    with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        z.writestr('rigs.json',json.dumps(dict(asset=asset,base=ROLES[role])))
        for name in ROLES:
            if name!=role:
                for ext in EXTS:
                    z.write(compiled/name/'game/models/survivors'/(slot+ext),ROLES[name]+ext)
    return target.name


def _compile_one(folder,name,clothing,slot):
    import build
    build.compile_model(folder,name,clothing,slot,variant=True)
    build.check_role(build.GAME,name,(folder/'game/models/survivors'/(slot+'.mdl')).read_bytes())


def _can_pair():
    import os
    if os.name!='nt' or (os.cpu_count() or 1)<4 or os.getenv('BP_RIG_WORKERS')=='1':
        return False
    # MEMORYSTATUSEX has two DWORDs followed by seven DWORDLONGs.
    import ctypes
    status=(ctypes.c_ulonglong*8)()
    status[0]=ctypes.sizeof(status)
    return bool(ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) and status[2]>=4*1024**3)


def compile_set(package,stage,role,clothing,out):
    import build
    from source import ROLES
    import shutil
    import fastdl
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from worker import run_tool
    import os,sys
    slot=fastdl.read_pack(package)[0]
    folder=stage/'rigs'
    names=[name for name in ROLES if name!=role]
    def prepare(name):
        d=folder/name
        d.mkdir(parents=True)
        for j in range(3):
            shutil.copyfile(stage/f'mesh{j}.npz',d/f'mesh{j}.npz')

    for name in names:
        prepare(name)

    def report(i,name):
        build.progress(90+9*i//len(names),f'制作幸存者动作 {i}/{len(names)}  {name}')

    if _can_pair():
        # Isolate NumPy, the SDK compiler and their working files per survivor.
        env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
        def worker(name):
            return run_tool([sys.executable,'-B',__file__,str(folder/name),name,str(int(clothing)),slot],
                            env=env,capture_output=True).returncode
        report(0,'')
        retry=[]
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs={pool.submit(worker,name):name for name in names}
            for i,job in enumerate(as_completed(jobs),1):
                name=jobs[job]
                try:
                    failed=job.result()
                except OSError:
                    failed=True
                if failed:
                    retry.append(name)
                else:
                    report(i-len(retry),name)
        # Retry failed subprocesses alone, surfacing the original compiler diagnostics.
        for i,name in enumerate(retry,len(names)-len(retry)+1):
            shutil.rmtree(folder/name)
            prepare(name)
            report(i,'重试 '+name)
            _compile_one(folder/name,name,clothing,slot)
    else:
        for i,name in enumerate(names,1):
            report(i,name)
            _compile_one(folder/name,name,clothing,slot)
    return bundle(package,role,folder,out)


def stage(package,slot,asset,dest):
    import fastdl
    source=package.with_name('BP-Rigs-'+slot[-2:]+'.zip')
    if not source.is_file():return []
    with zipfile.ZipFile(source) as z:
        if z.getinfo('rigs.json').file_size>512:raise ValueError('动作清单异常')
        info=json.loads(z.read('rigs.json'))
        if info['asset']!=asset or info['base'] not in SLOTS:
            raise ValueError('请使用同次导出的动作组件 '+source.name)
        tags=[]
        for name in SLOTS:
            if name==info['base']:
                tags.append(asset)
                continue
            if any(z.getinfo(name+e).file_size>16*1024**2 for e in EXTS):
                raise ValueError('动作模型过大')
            m,v,t,p=[z.read(name+e) for e in EXTS]
            family='biker' if name=='manager' else name
            if not (m[:4]==b'IDST' and v[:4]==b'IDSV' and m[8:12]==v[8:12]==t[16:20]==p[12:16]
                    and all((stem+family+'.mdl').encode() in m.lower() for stem in ('anim_','gestures_'))
                    and m.count(slot.encode())==2 and ('survivors/'+slot+'.mdl').encode() in m):
                raise ValueError('动作或校验码不匹配 '+name)
            digest=hashlib.sha256(asset.encode()+m+v+t+p).digest()
            tag='bp'+base64.b32encode(digest).decode().lower()[:9]
            m=m.replace(('survivors/'+slot+'.mdl').encode(),('survivors/'+tag+'.mdl').encode())
            m=m.replace(slot.encode(),asset.encode())
            for ext,data in zip(EXTS,(m,v,t,p)):
                fastdl.put(dest,fastdl.MODEL+tag+ext,data)
            tags.append(tag)
    return tags


def align_attachments(model, reference):
    """Rebuild the BP attachment table against the installed survivor's network indices.

    Include files in the starter kit omit the per-character item attachments.
    Preserve duplicate names and order. The reference and BP bone indices differ.
    """
    import struct
    def integer(buf, pos):
        return struct.unpack_from('<i', buf, pos)[0]

    def table(buf, header, stride, maximum):
        if buf[:4] != b'IDST' or integer(buf, 4) != 49 or integer(buf, 76) != len(buf):
            raise ValueError('不支持的 L4D2 模型格式')
        count, start = struct.unpack_from('<ii', buf, header)
        if not 0 < count <= maximum or start < 408 or start+count*stride > len(buf):
            raise ValueError('无效的骨骼或挂点表')
        return range(start, start+count*stride, stride)

    def label(buf, row):
        begin = row+integer(buf, row)
        if not 0 < begin < len(buf):
            raise ValueError('模型名称偏移异常')
        return buf[begin:buf.index(b'\0', begin, begin+128)]

    def bindings(buf):
        names=[label(buf, o).lower() for o in table(buf, 156, 216, 128)]
        result=[]
        for row in table(buf, 240, 92, 128):
            index=integer(buf,row+8)
            if not 0 <= index < len(names):
                raise ValueError('挂点引用未知骨骼')
            result.append((label(buf,row),names[index],integer(buf,row+4),buf[row+12:row+60]))
        return result

    slots = bindings(reference)
    if bindings(model) == slots:
        return model
    rows = list(table(model,156,216,128))
    ids = {label(model,row).lower():i for i,row in enumerate(rows)}
    result=bytearray(model)
    result.extend(bytes(-len(result)%4))
    start=len(result)
    result.extend(bytes(92*len(slots)))
    struct.pack_into('<ii',result,240,len(slots),start)
    for i,(name,parent,flags,transform) in enumerate(slots):
        if parent not in ids:
            raise ValueError('缺少挂点骨骼 '+parent.decode('ascii'))
        bone=ids[parent]
        row=start+i*92
        struct.pack_into('<iii',result,row,len(result)-row,flags,bone)
        result[row+12:row+60]=transform
        result.extend(name+b'\0')
        # Evaluate the socket's whole parent chain even at a reduced LOD.
        while bone >= 0:
            offset=rows[bone]
            struct.pack_into('<i',result,offset+160,integer(result,offset+160)|0x200)
            parent_index=integer(result,offset+4)
            if not -1 <= parent_index < bone:
                raise ValueError('骨骼父子顺序错误')
            bone=parent_index
    result.extend(bytes(-len(result)%4))
    struct.pack_into('<i',result,76,len(result))
    if bindings(result) != slots:
        raise ValueError('模型挂点复核失败')
    return bytes(result)


def sequence_labels(model):
    import struct
    count,start=struct.unpack_from('<ii',model,188)
    if model[:4]!=b'IDST' or not 0<count<=4096 or start<408 or start+212*count>len(model):
        raise ValueError('角色动作表无效')
    keys=[]
    for i in range(count):
        row=start+i*212
        p=row+struct.unpack_from('<i',model,row+4)[0]
        if not 0<p<len(model):
            raise ValueError('角色动作名偏移异常')
        keys.append(model[p:model.index(b'\0',p,p+128)].decode('ascii'))
    return keys


def declare_sequences(qc, reference, shared):
    """Keep the DLC1 survivor sequence IDs used by the server and existing scripts.

    The SDK ragdoll include emits its own sequence. Place shared declarations
    on either side of it. Keep unshared local slots from shifting later IDs.
    """
    import re
    shared_names={k.lower() for b in shared for k in sequence_labels(b)}
    early,late=[],[]
    block=early
    names=sequence_labels(reference)
    if names.count('ragdoll')!=1 or not shared_names.issubset({n.lower() for n in names}):
        raise ValueError('缺少匹配的动作库')
    for name in names:
        if not re.fullmatch(r'[A-Za-z0-9_ .-]+',name):
            raise ValueError('无效动作名')
        if name=='ragdoll':
            block=late
        elif name.lower() in shared_names:
            block.append('$declaresequence "'+name+'"')
        elif name.lower() in ('biker','manager','animhack','francis_aimmatrix_rifle_running','idle_axe_mdl'):
            block.append('$sequence "'+name+'" "model0.smd" fps 1 hidden')
        else:
            raise ValueError('未识别的角色专用动作 '+name)
    text=qc.read_text(encoding='ascii')
    if text.count('$sequence reference "model0.smd" fps 1')!=1 or text.count('$lod 15')!=1:
        raise ValueError('动作模板版本不匹配')
    text=text.replace('$sequence reference "model0.smd" fps 1','\n'.join(early))
    qc.write_text(text.replace('$lod 15','\n'.join(late)+'\n$lod 15'),encoding='ascii')


if __name__=='__main__':
    import sys
    folder,name,clothing,slot=sys.argv[1:]
    _compile_one(Path(folder),name,clothing=='1',slot)
