"""Streaming stage-39 observation filter. No RAW, W1, input or MOV payloads."""
import json
import sys
from hashlib import sha256
from pathlib import Path

from relink_nikon_routes import EXTRA, SOURCE

NEW = {b'%x' % pc for sites in EXTRA+SOURCE for pc in sites}
COMMON = (b'DC36 ', b'DH36 ', b'EV37 ', b'SC35 ', b'IN35 ', b'VC35 ', b'IF35 ')
KEEP = (b'Case: ', b'LAB-HPD ', b'  VTIME-', b'{"arm"', b'RC39 ', b'DS39 ', b'TP ', b'PX ')
LATER = (b'RGB33 ', b'LN api ', b'LN callback ', b'LN packet ', b'LN update ', b'LN template ',
         b'LN stored ', b'LN copy ', b'LN copied ', b'LN snapshot ')
PREFIX = (b'1063', b'1065', b'1054', b'1053', b'106b', b'106c', b'10355', b'10354', b'10356',
          b'1031fc', b'1031f2', b'103f04', b'103f1b')


def collect(rows, dest=None, pilot=False):
    """Hash the shared subset in original order, separately from retained rows."""
    digest, count, time = sha256(), 0, 0
    for line in rows:
        if line.startswith(COMMON):
            tag, pc = line.split(None, 2)[:2]
            if tag not in (b'DC36', b'DH36') or pc not in NEW:
                digest.update(line)
                count += 1
        if dest is None:
            continue
        if line.startswith(b'TP '):
            time = int(line.split()[1])
        if line.startswith(b'Case: '):
            time = 0
        take = (line.startswith(KEEP) or not pilot and line.startswith(LATER)
                or b' fault ' in line[:28] or b'VTIME-ERROR' in line)
        if line.startswith((b'DC36 ', b'DH36 ', b'SC36 ', b'CF36 ')):
            pc = line.split(None, 2)[1]
            take = pc in NEW or pc.startswith(PREFIX) or 35900 <= time//1000000 < 37800
        if take:
            dest.write(line)
    return [count, digest.hexdigest()]


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    with (folder/'points.log').open('xb') as out:
        result = collect(sys.stdin.buffer, out, folder.name == '170F34')
    with (folder/'common.json').open('x') as out:
        json.dump(result, out)
