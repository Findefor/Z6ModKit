"""One cold guest, optional matched no-op deadlines. Never add a reply."""
import argparse
import os
from pathlib import Path

from run_nikon_hold_origin import time_push, hold

GRID_ELF = '28fd90553f625c60c250cac3f4533e7cfb75d1c1692b202889d7377cfa3976b0'
WAIT_ELF = 'ab85d9460a46cf0f4503b5e59db52d4c8a0229bb99e6ecf40ff2d6f93f2d9304'
SOURCE_ELF = '4ff0c6785265fd55b390a6aa8895ce8245fec1da9f70deb752b36daf8d854bbe'
MASK_ELF = '6ca202ea63427d91d51071a037df04cda84b7c85b07ac9b571e73573e6216b72'
ELF = dict(mask=MASK_ELF, minimal=GRID_ELF, tasks=GRID_ELF, waits=WAIT_ELF, source=SOURCE_ELF)
PAIR = (31800, 31900)
FINE = tuple(range(31800, 31901, 25))
ARMS = {'A': (31800, (31800,)), 'B': (31900, (31900,)),
        'C': (31800, PAIR), 'D': (31900, PAIR),
        **{str(t): (t, FINE) for t in FINE}}


WINDOW = (31800, 31801, 31802, 31825, 31900)
ARMS.update({f"W{t}": (t, WINDOW) for t in WINDOW})


MICRO = (31801000, 31801025, 31801050, 31801075, 31802000)
US_ARMS = {f'U{t}': (t, MICRO) for t in MICRO}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=hold.ddc.full.MASTERS)
    for name in ('master', 'upstream', 'output', 'factory'):
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    parser.add_argument('arm', choices=(*ARMS, *US_ARMS))
    parser.add_argument('level', choices=ELF)
    args = parser.parse_args()
    if 'QEMU_ICOUNT_RR_QUANTUM' in os.environ or 'Z6_GRID_WATCH' in os.environ:
        parser.error('unexpected scheduling or observer override')
    if args.level != 'minimal':
        os.environ['Z6_GRID_WATCH'] = '1'
    micro = args.arm in US_ARMS
    due, timers = (US_ARMS if micro else ARMS)[args.arm]
    if (micro and args.level not in ('mask', 'waits')) or (
            args.level == 'mask' and not micro and not args.arm.startswith('W')):
        parser.error('unpaired mask / micro grid')
    unit = 'us' if micro else 'ms'
    deadline = {'deadline_'+unit: due}
    hold.capture(args.build, args.master, args.upstream, args.output, args.factory,
                 30, 10, 22500, True, keys=hold.KEYS, observer_elf=ELF[args.level], stop_link=True,
                 timed_pushes=lambda spec: time_push(spec, timers=timers, **deadline),
                 timer_grid={**deadline, 'slots_'+unit: timers, 'arm': args.arm})


if __name__ == '__main__':
    main()
