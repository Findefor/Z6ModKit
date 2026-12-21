"""Run one independently scheduled early REC arm on the offline observer ELF."""

import argparse
from hashlib import sha256
from pathlib import Path

import run_nikon_hold_drain as hold


ARMS = {
    'reference': (hold.KEYS, 22000, 31600),
    'rec-late': ('v@20,r@25.500,r@38', 22000, 31600),
    'hpd-early': (hold.KEYS, 21500, 31600),
    'hpd-late': (hold.KEYS, 22500, 31600),
    'hpd-late-318': (hold.KEYS, 22500, 31800),
    'hpd-late-319': (hold.KEYS, 22500, 31900),
    'hpd-late-push-late': (hold.KEYS, 22500, 32100),
    'push-late': (hold.KEYS, 22000, 32100),
}
# Kept separate from the #80 ELF. Verified by the replay runner and analyzer.
OBSERVER_ELF = 'e068f2fd995ba6d848ac1a165dafd5474740fe670a78ec37f80765745904ea53'
PHASE_ELF = 'fdcbd17495f340ff638976cfa02aa262a06ae3dcc5eb397f87603df7ed4992ad'
DEPTH_ELF = 'a017a644451b038d03274cadab3cc43782c6885733922ac6f0cac89a630dc79e'
PROBES = {'control': OBSERVER_ELF, 'phase': PHASE_ELF, 'depth': DEPTH_ELF}
PUSH_ID = (9, 2, 3)  # command, class, subtype in a 256-byte Ex MCU block


def block_id(path):
    data = Path(path).read_bytes()
    if len(data) != 256 or sum(data) & 0xff != 0xff:
        raise ValueError('unexpected timed Ex MCU block')
    return (data[0], data[1], data[8]), sha256(data).hexdigest()


def time_push(spec, deadline_ms=None, *, timers=(), deadline_us=None):
    """Change only the 31.6 s 09:03 push; preserve all other due times and bytes."""
    micro = deadline_us is not None
    if micro == (deadline_ms is not None):
        raise ValueError('specify exactly one deadline unit')
    deadline = deadline_us if micro else deadline_ms
    if micro and (not timers or type(deadline) is not int or any(type(t) is not int for t in timers)):
        raise ValueError('microsecond intervention needs a fixed integer grid')
    scale = 1000 if micro else 1

    def stamp(t):
        rate = scale * 1000
        value = f'{t//rate}.{t%rate:06d}' if micro else f'{t//rate}.{t%rate:03d}'
        if int(float(value)*10**9) != t * (10**9//rate):
            raise ValueError('timer not exactly representable by board parser')
        return value

    scenarios = []
    observed = []
    match = 0
    for token in spec.split(';'):
        path, time = token.rsplit('@', 1)
        tag, digest = block_id(path)
        schedule = [time]
        if tag == PUSH_ID:
            if time != '11.6+2':
                raise ValueError('unexpected pinned 09:03 schedule')
            match += 1
            if deadline != 31600 or micro:
                schedule = [f'{t/1000:.1f}' for t in range(11600, 31600, 2000)]
                if timers and (tuple(sorted(set(timers))) != timers or deadline not in timers
                               or not all(31800*scale <= t <= 31900*scale for t in timers)):
                    raise ValueError('bad probe timer order')
                # Preserve the exact old CLI for #86/#90 tenths. Grid keys
                # and arbitrary new deadlines are integer milliseconds.
                if not timers and deadline_ms % 100 == 0:
                    schedule += [f'{deadline_ms/1000:.1f}']
                else:
                    schedule += [stamp(t) for t in (timers or (deadline,))]
                schedule += ['33.6+2']
        for item in schedule:
            if timers and tag == PUSH_ID and item in {
                    stamp(t) for t in timers if t != deadline}:
                scenarios.append(f'grid-empty@{item}')
                continue
            scenarios.append(f'{path}@{item}')
            start, _, period = item.partition('+')
            # Match the model's atof→ns conversion, then integer timer increments.
            due = int(float(start)*10**9)
            step = int(float(period)*10**9) if period else (hold.END+1)*10**9
            observed.extend([at, list(tag), digest] for at in range(due, hold.END*10**9+1, step))
    if match != 1:
        raise ValueError('missing or competing timed 09:03 packet')
    return ';'.join(scenarios), sorted(observed, key=lambda row: row[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=hold.ddc.full.MASTERS)
    for name in ('master', 'upstream', 'output', 'factory'):
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    parser.add_argument('arm', choices=ARMS)
    parser.add_argument('--probe', choices=PROBES, default='control')
    args = parser.parse_args()
    if args.probe != 'control' and not args.arm.startswith('hpd-late'):
        parser.error('Ex MCU probes require HPD 22500')
    keys, hpd, deadline = ARMS[args.arm]
    hold.capture(args.build, args.master, args.upstream, args.output, args.factory,
                 30, 10, hpd, True, keys=keys, observer_elf=PROBES[args.probe], stop_link=True,
                 timed_pushes=lambda spec: time_push(spec, deadline))


if __name__ == '__main__':
    main()
