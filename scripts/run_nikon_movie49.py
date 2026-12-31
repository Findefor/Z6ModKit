"""Private container entry for the guest-only menu/REC preview experiment."""
from hashlib import sha256
import os
from pathlib import Path
import sys
from unittest.mock import patch

import run_nikon_avc46 as take

menu = take.menu
ddc = menu.stream.producer.ddc

SNAPS = (
    ('receipt', 0xd100f000, 3200),
    ('witness', 0xd1007000, 0x6f00),
    ('completion', 0xd1010000, 0x9000),
    ('ui', 0xd1020000, 0x4040),
)


def preview(choice):
    keys = take.schedule(choice)[0].split(',r@')[0]
    if choice != 'On' or 'r@' in keys or not keys.endswith('m@31.6'):
        raise ValueError('unknown menu schedule')
    keys += ',r@35,r@39.12' if os.getenv('LAB_LONG49') == '1' else ',r@35.4,r@35.56,r@36.8,r@37.92'
    keys += ',m@39.5,left@40.1,right@40.7,right@41.3,down@41.9,ret@42.5,left@43.1,m@43.7'
    return keys, (30.3, 30.9, 33.0, 35.8, 36.5, 38.2, 39.2, 42.9, 44.5), 46


def request(*args, original=ddc.request):
    return [(k, 5 if k == 0xc02 else v) for k, v in original(*args)]


def setup(drive, times, original=menu.panel):
    original(drive, times)
    old = drive.main

    def main():
        if Path.cwd().name == 'record':
            for name, start, span in SNAPS:
                sys.argv.extend(['--snap', f'45.41:{start:#x}:{span}:/out/{name}.bin'])
        return old()
    drive.main = main


class Registers(ddc.ProcessWitness):
    def Popen(self, cmd, *args, **kwargs):
        if isinstance(cmd, list) and '-qmp' in cmd and Path.cwd().name == 'record':
            lane = os.environ['LAB_LANE']
            if lane not in ('170', '162'):
                raise ValueError('unknown build')
            digest = sha256()
            with open('card.img', 'rb') as f:
                for block in iter(lambda: f.read(1 << 20), b''):
                    digest.update(block)
            print('CARD49', digest.hexdigest(), flush=True)
            cmd = [cmd[0], '-plugin', f'/observer.so,build=C1.{lane[1:]}', *cmd[1:]]
        return super().Popen(cmd, *args, **kwargs)


if __name__ == '__main__':
    with patch.object(ddc, 'request', request), patch.object(menu, 'schedule', preview), \
         patch.object(menu, 'panel', setup), patch.object(ddc, 'ProcessWitness', Registers):
        menu.main()
