"""Relink the diagnostic XDMAC object alongside the existing #83 observers."""
import argparse
from pathlib import Path
import shutil
import subprocess

import relink_nikon_inputs as parent

DIAGNOSTIC = 'd6b2d17f7eddceede6c17dfb0a19fd8b4e56f2b5b540d77d99b271644bb9e80d'
MODE_ONLY = '3956b562192045856aaeff7a8014c6df0b7b6778e69b0b4fdc95c5821507e82d'
UNIT = 'hw/arm/expeed6_xdmac.c'


if __name__ == '__main__':
    parent.pinned(parent.__file__, 'c34b8f863ae045e9fc5a96c033b4560196de8666aa3cff76522903f9d5264745')
    parent.pinned(Path('..') / UNIT, 'edb43f81b0244580faf334eeed8bc2e2a20ff8d0ba6281588077a81ea61f8bee')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode-only', action='store_true', help='use #78 directly, no #83 objects')
    if parser.parse_args().mode_only:
        parent.pinned('qemu-system-arm', parent.CONTROL)
        if any(parent.OUT.iterdir()):
            raise ValueError('use a fresh /out')
        parent.FILES = (UNIT,)
        parent.EXPECTED = MODE_ONLY
        out = parent.OUT / UNIT
        out.parent.mkdir(parents=True)
        shutil.copyfile(Path('..') / UNIT, out)
        name = 'nikon-xdmac-mode.patch'
    else:
        parent.FILES += (UNIT,)
        parent.EXPECTED = DIAGNOSTIC
        parent.prepare()
        name = 'nikon-xdmac-repeat.patch'
    patch = Path(__file__).resolve().parents[1] / 'patches' / name
    subprocess.run(['patch', '-p1', '-F0'], cwd=parent.OUT, input=patch.read_bytes(), check=True)
    parent.relink()
