"""L1: follow the existing mode-6 FIFO. Never join image reports and IPCU replies."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from avc_producer_stream import frame_addresses
from avc_w8_lane import BIT, MASK
from avc_w8_port import FOLLOW, NEXT_WAIT
from avc_w8_prepared import _numbers
import check_safety_late_event as late
from check_safety_late_event import (BASE, BUILDS, MODEL, PreparedProbe, PreparedSession, encode,
                                     ipcu, library, load_master, run_case)

from safety_frame_chain import (BURST, EXTEND, IMAGE, LANE4_COMPARE, LAST, REALIGN, RELEASE,
                                REPLY, STREAM, Image, Reply)

TRACE = late.TRACE.with_name('safety-frame-chain.json')


def execute(data, build, cls, case, h264, device):
    class Probe(PreparedProbe):
        producer_type = cls

    class Session(PreparedSession):
        probe_type = Probe

        def connect(self, *args):
            probe = super().connect(*args)
            probe.r.peer_device = ipcu.Peer(device)
            return probe

    with TemporaryDirectory() as folder:
        return encode(run_case(data, build, case, h264, Path(folder), session=Session, events=55))


def replay(data, build, names):
    assert sha256(data).hexdigest() == BUILDS[build][0]
    with library(MODEL/'expeed6_h264.c') as h264, ipcu.library(MODEL/'expeed6_dsp.c') as device:
        return {name: execute(data, build, Reply if name in REPLY else Image, name, h264, device)
                for name in names}


CONFIRM = ('after_clear', 'after_store', 'timeout_first', 'resume18', 'current',
           'change', 'shift', 'overlap', 'gap', 'four', 'five', 'silent',
           'delay16', 'pipeline', 'drain')
SCHEDULES = {'C1.70': IMAGE + REPLY, 'C1.62': CONFIRM}
# Original Thumb return PCs after the wait wrapper: 4.2, 0.2; IPCU result store.
PC = {'C1.70': (0x1026a3a4, 0x10269ee0, 0x102447b6),
      'C1.62': (0x1026a268, 0x10269da4, 0x1024467a)}


def check_descriptors(case, end):
    rows = case['descriptors']
    assert [r[0] for r in rows] == list(range(12, end+2))
    for index, period in ((1, 4), (2, 4), (5, 2)):
        cycle = [r[index] for r in rows]
        assert len(set(cycle)) == period and cycle[period:] == cycle[:-period]
    for index in (3, 4):
        assert len({r[index] for r in rows}) == len(rows)
    f, g, _ = frame_addresses(end+1)
    assert case['source'] == [[f], [], []] and case['active'] == [g] and not case['pending']


def check_ipcu(case, name, build):
    # Reconstruct the one-bit peer level in service order. A timer while
    # already high cannot be counted as two identifiable completions.
    release = {'delay14': 14, 'delay16': 16}.get(name, 0)
    high = name not in ('normal', 'silent')
    tick = 1105 if name == 'normal' else 11106
    assert case['image_status'] == [1, 0, 0]
    for x in case['turns']:
        n, peer = x['n'], x['ipcu']
        assert not {'lv', 'old_level', 'mipu', 'stores90'} & x.keys()
        early = name == 'pipeline' or (name == 'drain' and n <= 15)
        timer = not (name == 'silent' or n <= release or (name == 'drain' and n == 15))
        assert not early or high
        level = timer or (high and not early)
        delivery = level and not early and n >= release
        accepted = early or delivery
        assert peer == dict(incoming=int(high), early=early, reply_generated=timer,
                            at_ack=int(level), delivered=delivery, builder=int(accepted),
                            stores=[PC[build][2]] if accepted else [],
                            outgoing=int(level and not delivery))
        high = level and not delivery
        tick += 1001 + (0 if accepted else 10001)
        assert x['tick'] == tick and x['pending'] is x['final_count'] is None
        assert x['parked'] and x['returned'] == 0 and x['output'] == MASK
        assert x['before'] == x['bits'] == 0x20000000 and not x['down']
        assert x['lane_skip'] == x['terminal_skip'] == 1
    assert case['port'] == high


def check_counter(row, build, pending):
    n = row['n']
    assert row['arg64'] == n-11 and row['pending'] == pending
    assert row.get('compare', []) == ([[pending, 4]] if n >= 17 else [])
    inc, wait = FOLLOW[build][0]+0x28, NEXT_WAIT[build]
    words = row['stores90']
    writers = []
    for pc, value in words:
        if pc == inc:
            pending = (pending+1) & 0xffffffff
        else:
            writers.append(pc)
            pending = 0 if n < 17 else (pending-1) & 0xffffffff
        assert value == pending
    assert writers == [wait + (-0x14 if row['parked'] is None else 0x1e if n < 17 else 0x1a)]
    assert row['final_count'] == pending
    return pending


def check_lane4(row, build, prior):
    """Check another word and another PC, not an inferred copy of lane 3."""
    start, stores, comparison, end = row['lane4']
    assert start == prior
    inc, cmp_pc = FOLLOW[build][0]+0xd6, LANE4_COMPARE[build]
    # In these schedules both IIP listeners increment on every serviced
    # LV after the first. Their consumers differ in time and in skip handling.
    reports = len(row['stores90'])-1
    count = start+reports
    expected = [[inc, start+i+1] for i in range(reports)]
    late_frame = row['arg64'] > 5
    reached = not row['lane_skip']
    assert comparison == ([count, 4] if reached and late_frame else None)
    bypass = late_frame and reached and 4 < count < 0x80000000
    if reached:
        count = (count-1) & 0xffffffff if late_frame else 0
        expected.append([cmp_pc + (6 if bypass else 0x82 if late_frame else 0x86), count])
    assert stores == expected and end == count
    return end, bypass


def check_image(case, name, build, luma):
    assert not case['port']
    expected = {'held': [0, 0, 0x73c], 'irq_first': [1, 0, 0]}
    assert case['image_status'] == expected.get(name, [0, 0, 0])
    pending, other, tick, lv, bit = 0, 1, 2106, 2, False
    for row in case['turns']:
        n = row['n']
        assert 'ipcu' not in row
        assert bool(row['before'] & BIT) == bit
        bypass = n >= 17 and 4 < pending < 0x80000000
        assert row['parked'] is (None if bypass else not bit)
        pending = check_counter(row, build, pending)
        release = RELEASE.get(name)
        assert row.get('old_level') == ([0, 0, 0x73c] if n == release else None)
        streaming = name in STREAM or (name == 'resume18' and n >= 18)
        wake = bit or streaming or n == release or (name == 'irq_first' and n == 13)
        if bypass:
            assert not bit and row['returned'] is row['output'] is None
        else:
            assert row['returned'] == int(wake)
            assert row['output'] == (row['before'] | BIT if wake else MASK)
        assert row['lane_skip'] == int(not (wake or bypass))
        missing = name == 'gap' and n == 15
        skipped = not streaming or missing
        assert row['terminal_skip'] == int(skipped)
        # One parked receiver can be followed by a second, independent timeout.
        other, bypass4 = check_lane4(row, build, other)
        down = []
        if not row['lane_skip']:
            if missing:
                down = [[4, PC[build][0], 1]]
            else:
                if not bypass4:
                    down.append([4, None, 0])
                down.append([0, PC[build][1], int(skipped)])
        assert row['down'] == down
        tick += 1001 * ((n > 13 and row['lane_skip']) + (not row['lane_skip'] and skipped))
        assert row['tick'] == tick
        generation = 2 if name == 'change' and n >= 14 else 1
        assert row.get('mipu') == (None if skipped else generation)
        slots = []
        if name == 'shift' or n < REALIGN.get(name, 0):
            slots = ['after_store']
        elif n == REALIGN.get(name) and not missing:
            slots = ['before_clear'] * BURST.get(name, 1)
        elif streaming and row['parked'] and n != 13 and n != release:
            slots = ['waiting']
        reports = row.get('lv', [])
        assert [x[1] for x in reports] == slots
        for seq, _, index, source, status, operations, writes, reads, gen, digest in reports:
            assert seq == lv+1 and index == lv % 8 and status in (0x73c, 0x7fc)
            assert source in (0, 0xedb82c00, 0xef5a6a00)
            assert writes >= 0 and reads >= 0 and operations >= writes+reads
            assert gen == generation and digest == luma[gen]
            lv = seq
        # F13's old report is not one of the additional LV turns.
        old = int((n == 13 and name not in RELEASE and name != 'held') or n == release)
        assert len(row['stores90']) == 1 + len(slots) + old
        bit = 'after_store' in slots or (n == 13 and name in ('after_store', 'after_clear'))
        assert bool(row['bits'] & BIT) == bit


def validate(record):
    c = _numbers(record)
    build, cases = c['build'], c['cases']
    assert c['sha256'] == BUILDS[build][0] and c['load_base'] == BASE
    old = late.reference(build)
    assert c['pin'] == old['model']['pin'] and set(cases) == set(SCHEDULES[build])
    luma = {1: old['live'][0]['sha256'][0],
            2: cases['change']['turns'][1]['lv'][0][-1]}
    assert luma[1] != luma[2]
    for name, case in cases.items():
        end = LAST if name in EXTEND else 17
        check_descriptors(case, end)
        assert [r['n'] for r in case['turns']] == list(range(13, end+1))
        for row in case['turns']:
            owner = 7 if row['n'] in (17, 21) else 3
            assert row['owners'] == [owner, owner & ~2]
        if name in REPLY:
            check_ipcu(case, name, build)
        else:
            check_image(case, name, build, luma)
    # Discriminators that a generic aggregate check might miss.
    clear, store = (cases[k]['turns'][1] for k in ('after_clear', 'after_store'))
    assert clear['pending'] == 0 and store['pending'] == 1 and clear['before'] == store['before']
    shift = [row['lv'][0] for row in cases['shift']['turns']]
    assert [turn[7] for turn in shift[:2]] == [6630, 4935]
    assert all(turn[6:8] == [0, 0] for turn in shift[2:])
    assert shift[2][5] == 574
    assert cases['change']['turns'][2]['lv'][0][6] == 5280
    assert cases['current']['turns'][2]['lv'][0][6] == 4260
    assert all(x['final_count'] == 0xffffffff for x in cases['resume18']['turns'][4:])
    assert cases['four']['turns'][5]['parked'] and cases['five']['turns'][5]['parked'] is None
    assert [r['lane4'][2:] for r in cases['five']['turns'][4:6]] == [[[5, 4], 4], [[4, 4], 3]]


def evidence(build, cases):
    result = dict(build=build, sha256=BUILDS[build][0], load_base=hex(BASE),
                  pin=late.reference(build)['model']['pin'], cases=cases)
    validate(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SCHEDULES)
    parser.add_argument('master', type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--trace', action='store_true')
    modes.add_argument('--check-trace', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    build = args.build
    data = load_master(args.master, build)
    result = evidence(build, replay(data, build, SCHEDULES[build]))
    if args.check_trace and result != json.loads(TRACE.read_text())[build]:
        raise SystemExit('changed evidence: inspect --trace before updating')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f'{build} PASS: {len(result["cases"])} independent schedules; no movie or device')


if __name__ == '__main__':
    main()
