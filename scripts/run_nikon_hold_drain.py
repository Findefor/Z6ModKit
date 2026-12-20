"""Replay a private early-REC hold using the pinned #71 offline board."""

import argparse
import json
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

import run_nikon_ddc as ddc
from run_nikon_lane_delay import checksum


RATE = {25: 5, 30: 4}  # 30 denotes 30000/1001, not exact 30.
KEYS = 'v@20,r@25,r@38'
END = 48
BINARY = 'dc0555efd60b72efe4e0d96ab67347013202137ec721f0895576c47f24e187da'
GATES_BINARY = '75af7a581ae747da08a229d96087f7fa27724ec2e5f1620cd58e49a291a028ca'
CTA_BINARIES = {
    34: 'f3ae1c2dad85151cde2d7814191d20804e5b4d3312354801ef8b3c951f5de3f1',
    33: '559ba0dc142aaf3d3d8703a81a2d8398e9e3d1e09e6575327bcc5ababa2f1961',
}


def capture(build, master, upstream, output, factory, rate, depth, hpd_ms, gates, cta=None,
            *, keys=KEYS, observer_elf=None, stop_link=False, timed_pushes=None, timer_grid=None):
    binary = Path(os.environ['QEMU'])
    binary_sha = (observer_elf or GATES_BINARY) if gates else BINARY
    if cta is not None:
        if (build, rate, depth, hpd_ms, gates) != ('C1.70', 25, 10, 22000, False):
            raise ValueError('relinked CTA controls are 25p C1.70 only')
        binary_sha = CTA_BINARIES[cta]
    if checksum(binary) != binary_sha:
        raise ValueError('wrong lane-delay ELF')
    if any(key.startswith('LAB_') for key in os.environ):
        raise ValueError('start without inherited LAB_ options')
    if factory.stat().st_size != 0x6c000:
        raise ValueError('wrong factory capture size')
    settings = [(key, RATE[rate] if key == 0xc02 else value)
                for key, value in ddc.request(1, depth, 'off')]
    prepare = ddc.full.prepare

    def witnessed_prepare(*args):
        drive, *fixture = prepare(*args)
        original_main = drive.main

        def main():
            if Path.cwd().name == 'defaults':
                shutil.copyfile(factory, 'factory.bin')
                return 0
            settle = sys.argv.index('--settle') + 1
            if sys.argv[settle] != '24' or os.environ['Z6II_KEYS'] != keys:
                raise ValueError('unexpected pinned hold fixture')
            sys.argv[settle] = str(END - 10)
            if stop_link:
                original = '                print(json.dumps([self.tag, r0, state]), file=log)'
                if drive.MASTER_GDB.count(original) != 1:
                    raise ValueError('unexpected state observer source')
                drive.MASTER_GDB = drive.MASTER_GDB.replace(original, '\n'.join([
                    "                if self.tag == 'finished':",
                    "                    state['lr'] = reg(14)",
                    "                    state['sp'] = reg(13)",
                    original,
                ]))
            inputs = [Path('flash.img'), Path('card.img'), Path('../scene.bin'),
                      Path('../defaults/factory.bin'), *sorted(Path('exmcu').glob('*'))]
            manifest = {
                'build': build, 'master': ddc.full.MASTERS[build], 'binary': binary_sha,
                'pin': ddc.full.PIN, 'settings': settings, 'keys': keys,
                'hpd_ms': hpd_ms, 'end_at': END,
                'files': {str(f): checksum(f) for f in inputs}
            }
            ledger = Path('../hold-drain-inputs.json')
            if timed_pushes is None:
                ledger.write_text(json.dumps(manifest, indent=2) + '\n')
                return original_main()
            popen = drive.subprocess.Popen

            def observed_launch(cmd, *args, **kwargs):
                if cmd[0] == drive.QEMU:
                    env = kwargs['env']
                    env['Z6II_EXMCU_PUSH'], manifest['timed_exmcu'] = timed_pushes(env['Z6II_EXMCU_PUSH'])
                    if timer_grid is not None:
                        manifest['timer_grid'] = dict(timer_grid,
                            icount=cmd[cmd.index('-icount')+1],
                            quantum=env.get('QEMU_ICOUNT_RR_QUANTUM'),
                            watch=env.get('Z6_GRID_WATCH'))
                    ledger.write_text(json.dumps(manifest, indent=2) + '\n')
                return popen(cmd, *args, **kwargs)

            with patch.object(drive.subprocess, 'Popen', observed_launch):
                return original_main()

        drive.main = main
        return drive, *fixture

    code = build.removeprefix('C').replace('.', '')
    with (
        patch.object(ddc.full, 'prepare', witnessed_prepare),
        patch.dict(ddc.SCHEDULES, normal=keys),
        patch.dict(os.environ, LAB_LANE=code, LAB_LANE_DELAY=code, LAB_LANE_HPD_MS=str(hpd_ms)),
    ):
        config = ddc.launch(build, master, upstream, output, 'late', 'record',
                            settings, observer='state')

    outputs = {str(f.relative_to(output)): checksum(f)
               for f in sorted((output / 'record').iterdir())
               if f.suffix in ('.MOV', '.json', '.jsonl')}
    outputs['fixture.json'] = checksum(output / 'fixture.json')
    (output / 'hold-drain-outputs.json').write_text(json.dumps(outputs, indent=2) + '\n')
    print(json.dumps(config, sort_keys=True))
    if config['quit_resets']:
        raise SystemExit('host FAIL: QMP quit reset (guest status reported separately)')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=ddc.full.MASTERS)
    for name in ('master', 'upstream', 'output', 'factory'):
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    parser.add_argument('--rate', choices=RATE, type=int, default=30)
    parser.add_argument('--depth', choices=(8, 10), type=int, default=10)
    parser.add_argument('--hpd-ms', choices=range(21980, 22021), metavar='21980..22020',
                        type=int, default=22000)
    parser.add_argument('--gates', action='store_true', help='use the read-only IIP gate observer ELF')
    parser.add_argument('--cta', choices=CTA_BINARIES, type=int, help='relinked 25p CTA control ELF')
    capture(**vars(parser.parse_args()))


if __name__ == '__main__':
    main()
