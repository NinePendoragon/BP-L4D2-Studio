"""Resolve the local Character Studio exporter and its exact, digest-bound slot order."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys


def studio_scripts():
    root = Path(__file__).resolve().parents[1]
    configured = os.getenv('BP_STUDIO_HOME')
    candidates = [Path(configured)] if configured else [
        root.parent.parent if root.parent.name.lower() == 'plugins' else root.parent / 'bp-character-studio',
        root.parent / 'BP Character Studio']
    for home in candidates:
        updates = home / '.bp-updates'
        pointer = updates / 'active.txt'
        scripts = home
        if pointer.is_file():
            key = pointer.read_text(encoding='utf-8-sig').strip()
            if re.fullmatch(r'[0-9a-f]{10}|[0-9a-f]{32}', key) and (updates / key / 'VERSION').is_file():
                scripts = updates / key
        if all((scripts / name).is_file() for name in ('character.py', 'save_input.py')):
            os.environ['BP_STUDIO_HOME'] = str(home)
            return scripts
    raise ValueError('找不到 BP Character Studio，请在路径设置中选择包含 character.py 的工坊主目录。')


def records(path, expected=None):
    scripts = studio_scripts()
    sys.path.insert(0, str(scripts))
    try:
        from save_input import character_records
        digest = expected or hashlib.sha256(path.read_bytes()).hexdigest()
        rows = character_records(path, digest)
    finally:
        sys.path.pop(0)
    if not rows:
        raise ValueError('存档中没有可导出的角色外观')
    return digest, rows


def selected(path, slot, expected):
    digest, rows = records(path, expected)
    if slot is None and len(rows) > 1:
        raise ValueError(f'存档含 {len(rows)} 个角色，请用 --character 指定编号')
    slot = 1 if slot is None else slot
    if not 1 <= slot <= len(rows):
        raise ValueError(f'角色编号必须在 1–{len(rows)} 范围内')
    return digest, rows[slot-1]


def prepare_environment():
    scripts = studio_scripts()
    local = os.getenv('LOCALAPPDATA')
    home = Path(os.environ['BP_STUDIO_HOME'])
    settings = {}
    if local:
        config = Path(local) / 'BP Character Studio'
        if (config/'paths.json').is_file():
            settings = json.loads((config/'paths.json').read_text(encoding='utf-8-sig'))
        if (config/'mods.txt').is_file():
            os.environ.setdefault('BP_USE_MODS', (config/'mods.txt').read_text(encoding='utf-8-sig').strip())
    for name, key, default in [('BP_ACCESSORIES','accessories',False), ('BP_OUTLINE','outlines',True),
                               ('BP_CREATION_DAYLIGHT','daylight',True)]:
        os.environ.setdefault(name, '1' if settings.get(key, default) else '0')
    for name, options in [('BP_PAK_DIR',[settings.get('paks'), home.parent/'BLUEPROTOCOL/Content/Paks']),
                          ('BP_UMODEL',[settings.get('umodel'), home/'umodel_64.exe',
                                        home/'umodel_win32/umodel_64.exe',home.parent/'umodel_win32/umodel_64.exe'])]:
        for value in options:
            if value and Path(value).exists():
                os.environ.setdefault(name, str(value))
                break
    if not os.getenv('BP_PAK_DIR') or not Path(os.environ['BP_PAK_DIR']).is_dir():
        raise ValueError('从存档生成需要选择蓝色协议 Paks 目录。')
    os.environ.update(BP_GAME_ACTIONS='0', BP_EXPORT_VRC='0')
    return scripts


def convert(stage, scripts, path, slot, digest):
    # Only redirect character.py's model destination. paths.py keeps the shared resource cache.
    sys.path.insert(0, str(scripts))
    import character
    character.STUDIO_HOME = stage
    try:
        _, (appearance, identity) = selected(path, slot, digest)
        model = character.export_character(appearance, 'bp', identity=identity)
        model.replace(stage/'input.blend')
    finally:
        character.MODS.close()


if __name__ == '__main__':
    if '--' in sys.argv:
        folder, studio, save, index, sha = sys.argv[sys.argv.index('--') + 1:]
        convert(Path(folder), Path(studio), Path(save), int(index), sha)
    else:
        result = []
        for filename in sys.argv[1:]:
            try:
                digest, rows = records(Path(filename))
                result.append(dict(path=filename, digest=digest,
                                   slots=[dict(index=i, name=n) for _, (i,n) in rows]))
            except Exception as exc:
                result.append(dict(path=filename, error=str(exc)))
        print(json.dumps(result))
