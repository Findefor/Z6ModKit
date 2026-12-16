"""Replay or check the bounded W3/W6 lifecycle evidence. No hardware interface."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from avc_producer_stream import CARD, SIZE
from avc_w8_prepared import _numbers
from check_safety_frame_chain import execute
from check_safety_late_event import BASE, BUILDS, MODEL, ipcu, library, load_master
from movie_iip_model import PIN
from safety_ring import ENDS, ZERO, Ring


TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/safety-ring.json'
# Observed fixture allocations, not a 30-frame modulo rule.
SLOTS = (*range(30), *range(5), *range(30, 40), *range(5, 13), *range(40, 50), *range(13, 18))


def check_case(name, case, end):
    rows, cards = case['turns'], case['cards']
    assert [r[0] for r in rows] == list(range(3, end+1))
    assert len(bytes.fromhex(case['proof'])) == 32
    zero = name in ZERO
    late = name in ('late', 'late_new', 'zero_late', 'zero_new')
    assert len(cards) == (end if late else end+4) + int(zero)
    assert [y for _, y in cards] == [CARD+SIZE*i for i in SLOTS[:len(cards)]]
    objects = {}
    for card, y in cards:
        assert objects.setdefault(y, card) == card
    assert len(set(objects.values())) == len(objects)
    addresses = [a for _, a in cards]
    # The first four entries are installed before T1. Apply only published banks,
    # after selection, never 'predict' current destination from current frame.
    ring = addresses[:4]+[0]*4
    next_card, armed = 4, False
    written = {addr: (1, 0) for addr in addresses[:2]}
    epoch = 1
    damaged = set()
    for (tick, src, dest, generation, fe_io, status, transfers, code, counts,
         old, tag, changed, alias, effects, refill, published, owners, gate, balances) in rows:
        frame = tick+10+int(zero)
        assert balances == [0, int(not zero)]
        fresh = name not in ('late', 'fixed', 'zero_late') and not (name == 'freeze' and tick > 10)
        epoch += fresh
        assert generation == epoch and fe_io == (4524 if fresh else 0)
        assert status == (0x7fc if tick % 4 == 0 else 0x73c)
        assert dest == ring[(tick-1) % 8]
        assert src == ((0xedb82c00 if tick % 2 else 0xef5a6a00) if dest else 0)
        armed = armed or tick % 4 == 0
        if armed:
            # F12..F15 initially published. Count issued assignments not
            # published yet, including the newest one, not the ready FIFO.
            issued = max(18, frame+1) if late else frame+5
            if name == 'defer' and frame == 14:
                issued -= 1
            available = issued-(12+next_card)+1
            assert refill == [1, available, 4, int(available >= 4)]
            if available >= 4:
                assert published == addresses[next_card:next_card+4] and len(published) == 4
                i = next_card % 8
                ring[i:i+4] = published
                next_card += 4
                armed = False
            else:
                assert not published
        else:
            assert refill == [0] and not published

        prior_generation, previous = written.get(dest, (None, None))
        assert old == previous
        hit = prior_generation == epoch
        if not dest:
            assert code == -2 and tag is changed is None and not any(counts)
        else:
            assert code == int(hit)
            assert counts[0] == (0 if hit else 1620)
            assert tag == (0 if epoch == 1 else 3 if name == 'twin' and tick == 33 else epoch+1)
            assert changed is (not hit and tag != old)
            if not hit:
                written[dest] = (epoch, tag)
                damaged.discard(dest)
        # Repeated W3 backing in later factory assignments is different from
        # selecting a still-programmed old row with no such new assignment.
        if not late and dest and old is not None:
            earlier = addresses.index(dest)+12
            assert alias == [earlier, 1, earlier != 12]
        else:
            assert alias is None
        assert len(counts) == 4 and counts[1] in (0, 1620)
        assert all(v in (0, 1020) for v in counts[2:])
        if fresh and dest:
            assert counts == [1620, 1620, 1020, 1020]
        if hit:
            assert not any(counts)
        # Includes non-pixel model traffic, not a byte or success count.
        totals = {(0, 0, 0, 0): 819 if dest else 574, (1620, 0, 0, 0): 4075,
                  (1620, 1620, 1020, 0): 9814 if tick <= 4 else 10058,
                  (1620, 1620, 1020, 1020): 12540 if tick <= 4 else 12784}
        assert transfers == totals.get(tuple(counts))
        assert owners == ([7, 5] if late and frame in (17, 21, 25) else [3, 1])

        # W6 crosses only the two measured active W3 spans. These differences
        # are against the last isolated W3 payload, not a count of bus writes.
        overlapping = (tick >= 10 and name not in ('late', 'late_new', 'fixed') and
                       (name != 'freeze' or tick <= 12))
        if overlapping:
            phase = (tick-10) % 3
            targets = (addresses[9:10], addresses[9:11], addresses[10:11])[phase]
            assert counts[3] and [e[0] for e in effects] == targets
        else:
            assert not effects
        for base, writer, dy, dc in effects:
            assert writer == (0xcfdd2200, 0xcff54400, 0xd00d6600)[phase]
            assert base in addresses[9:11] and base in written
            assert 0 <= dy <= 1920*1080 and 0 <= dc <= 1920*540 and dy+dc > 0
            damaged.add(base)
        current = addresses[frame-12]
        if current not in written:
            assert gate is None
        else:
            stamp = written[current][1]
            missing = tick == 12 or (name == 'freeze' and tick == 52)
            assert gate == [stamp, current not in damaged,
                            None if current in damaged and missing else stamp]
    if not zero and name not in ('fixed', 'late', 'late_new'):
        assert rows[7][13] == [[0xcfd05800, 0xcfdd2200, 1031941, 0]]
        assert rows[8][17] == [10, False, 10] and rows[9][17][1:] == [False, None]
    if name == 'freeze':
        assert rows[8][13] == [[0xcfd05800, 0xcff54400, 1031941, 693728],
                               [0xd003f000, 0xcff54400, 176536, 0]]
        assert rows[9][13] == [[0xd003f000, 0xd00d6600, 1208530, 0]]
        assert rows[47][8:12] == [4*[0], 10, 10, False]
        assert rows[48][17] == [10, False, 10] and rows[49][17] == [10, False, None]
    if name == 'twin':
        assert rows[30][8:12] == [[1620, 1620, 1020, 1020], 3, 3, False]


def validate(encoded, selected=None):
    data = _numbers(encoded)
    build, cases = data['build'], data['cases']
    assert (data['sha256'], data['load_base'], data['pin']) == (BUILDS[build][0], BASE, PIN)
    assert set(cases) == set(selected or ENDS[build])
    for name, case in cases.items():
        check_case(name, case, ENDS[build][name])
    if set(ZERO) <= cases.keys():
        stale, wrong, right = (cases[k]['turns'][-1] for k in ZERO)
        assert stale[8] == [0]*4 and stale[2] == wrong[2] == CARD
        assert wrong[8] == right[8] and wrong[10] == right[10] == 9
        assert stale[17] is wrong[17] is None
        assert right[2] == CARD+8*SIZE and right[17] == [9, True, 9]
    if {'fixed', 'early'} <= cases.keys():
        a, b = (cases[k] for k in ('fixed', 'early'))
        assert a['cards'] == b['cards']
        assert all(x[:3] == y[:3] and x[14:17] == y[14:17] and x[12] == y[12]
                   for x, y in zip(a['turns'], b['turns']))
        assert a['proof'] != b['proof']
    if {'twin', 'early'} <= cases.keys():
        assert cases['twin']['turns'][:-1] == cases['early']['turns'][:30]


def evidence(build, cases):
    return dict(build=build, sha256=BUILDS[build][0], load_base=hex(BASE), pin=PIN, cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=ENDS)
    parser.add_argument('master', type=Path)
    parser.add_argument('--schedule', help='replay just this schedule')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--trace', action='store_true')
    modes.add_argument('--check-trace', action='store_true')
    args = parser.parse_args()
    build = args.build
    if not __debug__:
        parser.error('run with assertions enabled')
    if args.schedule is not None and args.schedule not in ENDS[build]:
        parser.error('choose from: '+', '.join(ENDS[build]))
    names = [args.schedule] if args.schedule else list(ENDS[build])
    data = load_master(args.master, build)
    assert sha256(data).hexdigest() == BUILDS[build][0]
    with library(MODEL/'expeed6_h264.c') as h264, ipcu.library(MODEL/'expeed6_dsp.c') as peer:
        result = evidence(build, {name: execute(data, build, Ring, name, h264, peer) for name in names})
    validate(result, names)
    if args.check_trace:
        ref = json.loads(TRACE.read_text())[build]
        if args.schedule:
            ref['cases'] = {args.schedule: ref['cases'][args.schedule]}
        if result != ref:
            raise SystemExit('changed evidence: inspect --trace before updating')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f'{build} PASS: {len(names)} ring schedules; no AVC submit, movie or device')


if __name__ == '__main__':
    main()
