"""Streaming projection used by the phase/color-only controls. Not an image observer."""
from pathlib import Path
import sys

from collect_nikon_routes import KEEP, LATER, NEW
from relink_nikon_mode10 import POINTS

EXTRA = {b'102686b6', b'1026857a', b'10320e7e', b'103217f2', b'102d4bdc', b'102d4828'}
SITES = NEW | EXTRA | {b'%x' % pc for row in POINTS for pc in row}
FAMILIES = (b'10319', b'10318', b'10321', b'10322', b'10315', b'10314',
            b'103d2', b'103d3', b'103ce', b'103cd', b'10362', b'10361')


def collect(rows, dest):
    ms = 0
    for line in rows:
        if line.startswith(b'Case: '):
            ms = 0
        if line.startswith(b'TP '):
            ms = int(line.split()[1])//1_000_000
        take = (line.startswith(KEEP+LATER+(b'MC40 ', b'PH40 ', b'LT profile 0 ')) or
                b' fault ' in line[:28] or b'VTIME-ERROR' in line)
        if line.startswith((b'DC36 ', b'DH36 ', b'SC36 ', b'CF36 ')):
            pc = line.split(None, 2)[1]
            take = pc in SITES or pc.startswith(FAMILIES) or 35900 <= ms < 38600 or b' fault ' in line[:28]
        if take:
            dest.write(line)


if __name__ == '__main__':
    with Path(sys.argv[1]).open('xb') as target:
        collect(sys.stdin.buffer, target)
