"""Check all VGUI targets against the local game's installed texture headers."""
import os
from pathlib import Path
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from source import ROLES
from portraits import SIZES, names
from stock import read_files


def main():
    game=Path(os.environ['L4D2_ROOT'])
    wanted={'materials/vgui/'+stem+'.vtf':SIZES[kind] for role,slot in ROLES.items()
            for kind,stem in names(role,slot).items()}
    assert len(wanted)==24
    found=read_files(game,wanted)
    for key,expected in sorted(wanted.items()):
        assert found[key][:4]==b'VTF\0'
        actual=struct.unpack_from('<HH',found[key],16)
        assert actual==expected,(key,expected,actual)
        print(key,expected)
    print('Passed 24 VGUI texture paths and dimensions for all 8 survivors.')


if __name__=='__main__':
    main()
