"""L1: distinguish two signed IIP balances from a successful frame or a reset."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ

from avc_w8_lane import BIT, MASK, SITES as LANE_SITES
from avc_w8_port import FOLLOW, NEXT_WAIT
from avc_w8_prepared import _numbers
from check_safety_frame_chain import execute
from check_safety_late_event import BASE, BUILDS, MODEL, encode, ipcu, library
from check_w8_admission import Boundary
from movie_iip_model import PIN
from safety_frame_chain import AUX_MASK, Image, LANE4_COMPARE
from trace_iip_completion import wait_state
from trace_mipu_registration import SITES as REGISTRATION, initialise
from trace_mipu_wait import PC, TIMEOUT, WAIT, WaitTrace, word


TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/safety-counter-balance.json'
NEG = 0xffffffff
FIELDS = (0x8c, 0x90)
WINDOW = range(16, 21)
AUX = AUX_MASK[(4, 2)]
AUX_BIT = 0x00800000
REPORTS_F18 = {'lane3-silence': 0, 'lane3-one': 1, 'lane3-two': 2,
               'lane3-expire-first': 1, 'aux-one': 1, 'aux-two': 2}
PRIMARY = ('current', *REPORTS_F18)
SCHEDULES = {'C1.70': PRIMARY, 'C1.62': tuple(x for x in PRIMARY if x != 'lane3-silence')}


@contextmanager
def watch_words(trace, cell, reads=True):
    events = []

    def observe(cpu, kind, address, width, value, unused):
        assert width == 4 and address-cell in FIELDS
        pc = cpu.reg_read(PC)
        read = kind == UC_MEM_READ
        events.append(['R' if read else 'W', pc, address-cell,
                       word(trace, address) if read else value & NEG])

    flags = UC_HOOK_MEM_WRITE | (UC_HOOK_MEM_READ if reads else 0)
    hook = trace.cpu.hook_add(flags, observe, begin=cell+FIELDS[0], end=cell+FIELDS[1]+3)
    try:
        yield events
    finally:
        trace.cpu.hook_del(hook)


def scatter_start(data, build):
    """Observe the stock startup copy, not just Unicorn's default zero bytes."""
    trace = WaitTrace(data, BUILDS[build][1])
    cell = FOLLOW[build][3]
    with watch_words(trace, cell, reads=False) as stores:
        src, dst, size, copier = initialise(trace, REGISTRATION[build])
    origin = src+cell+FIELDS[0]-dst
    assert dst <= cell+FIELDS[0] and cell+FIELDS[1]+4 <= dst+size
    return dict(destination=cell+FIELDS[0], source=origin, file_offset=origin-BASE,
                original=list(trace.unpack(origin, '2I')), copied=list(trace.unpack(cell+FIELDS[0], '2I')),
                copy_entry=copier, stores=stores)


class Balance(Image):
    @contextmanager
    def attached(self):
        cell = FOLLOW[self.build][3]
        with watch_words(self.t, cell) as self.accesses, super().attached():
            self.start_values = list(self.t.unpack(cell+FIELDS[0], '2I'))
            self.access_offset = 0
            self.call_offset = len(self.flags.calls)
            self.marks = []
            yield self

    def inspect(self, variant):
        self.balance_schedule = variant
        return super().inspect('shift' if variant.startswith('aux-') else 'current')

    def follow_next(self):
        self.initial_accesses = self.accesses[:]
        try:
            return super().follow_next()
        except Boundary as exc:
            # Keep the existing FIFO exit and add only scoped initial evidence.
            case = exc.args[0]
            raise Boundary(dict(turns=[row['balance'] for row in case['turns'] if 'balance' in row],
                                start=self.start_values, prefix=self.initial_accesses)) from None

    def park(self, task, handle, mask=1, timeout=NEG):
        parked = super().park(task, handle, mask, timeout)
        if handle == self.group and mask == MASK:
            self.lane3_wait = parked[0]
        return parked

    def sample_wait(self, label, wait):
        state = wait_state(self.t, self.flags, wait)
        self.marks.append([label, wait['mask'], self.clock.snapshot()['now'], state['state'],
                           state['result'], state['bits'], *self.t.unpack(self.cell0+FIELDS[0], '2I')])

    def expire(self, wait):
        super().expire(wait)
        if wait['handle'] == self.group and wait['mask'] in (MASK, AUX):
            self.sample_wait('expire', wait)

    def turn(self, slot, row):
        n, name = row['n'], self.balance_schedule
        if n == 17 and slot == 'after_store' and name.startswith('aux-'):
            # The old lane-3 bit is already consumed; leave 4.2 with no report.
            self.scenario = 'current'
            return
        if slot != 'waiting':
            return super().turn(slot, row)

        wait = self.lane3_wait
        if (n == 17 and name.startswith('lane3-')) or (n == 19 and name == 'aux-two'):
            self.expire(wait)
            return
        reports = REPORTS_F18.get(name, 1) if n == 18 else 1
        expiry_first = n == 18 and name == 'lane3-expire-first'
        deadline = n == 18 and name == 'lane3-one'
        if not reports or expiry_first:
            self.expire(wait)
        elif deadline:
            due = self.t.unpack(wait['task']+0x60, 'Q')[0]
            assert not self.clock.dispatch_at(due-1)
            assert wait_state(self.t, self.flags, wait)['state'] == 2
            self.clock.set_time(due)
        for _ in range(reports):
            super().turn(slot, row)
            self.sample_wait('report', wait)
        if deadline:
            assert not self.clock.dispatch()

    def snapshot_row(self, row):
        super().snapshot_row(row)
        calls = self.flags.calls[self.call_offset:]
        accesses = self.accesses[self.access_offset:]
        if row['n'] in WINDOW:
            row['balance'] = dict(n=row['n'], start=[row['lane4'][0], row['pending']],
                                  end=[row['lane4'][-1], row['final_count']],
                                  bits=[row['before'], row['bits']], arg64=row['arg64'],
                                  comparison=[row['lane4'][2], next(iter(row.get('compare', ())), None)],
                                  lane3=[row[k] for k in ('parked', 'returned', 'output', 'lane_skip')],
                                  terminal_skip=row['terminal_skip'], down=row['down'],
                                  waits=[[args[1], timeout] for _, op, args, timeout in calls
                                         if op == WAIT and args[0] == self.group
                                         and args[1] in (MASK, AUX)],
                                  marks=self.marks, accesses=accesses,
                                  lv=[entry[:9] for entry in row.get('lv', ())])
        self.call_offset = len(self.flags.calls)
        self.access_offset = len(self.accesses)
        self.marks = []


def replay(data, build, schedules):
    assert sha256(data).hexdigest() == BUILDS[build][0]
    scatter = scatter_start(data, build)
    with library(MODEL/'expeed6_h264.c') as h264, ipcu.library(MODEL/'expeed6_dsp.c') as device:
        cases = {case: execute(data, build, Balance, case, h264, device) for case in schedules}
    return dict(build=build, sha256=BUILDS[build][0], load_base=hex(BASE), pin=PIN,
                scatter=encode(scatter), cases=cases)


def check_accesses(row, build, slots, lane_skipped):
    n = row['n']
    count = dict(zip(FIELDS, row['start']))
    inc90 = FOLLOW[build][0]+0x28
    wait90, cmp8c = NEXT_WAIT[build], LANE4_COMPARE[build]
    accesses = []

    def modify(field, pc, delta):
        if delta:
            load = pc-(8 if delta == 1 else 4)
            accesses.append(['R', load, field, count[field]])
            count[field] = (count[field]+delta) & NEG
        else:
            count[field] = 0
        accesses.append(['W', pc, field, count[field]])

    def report():
        modify(0x90, inc90, 1)
        modify(0x8c, inc90+0xae, 1)

    cmp90 = [count[0x90], 4] if n >= 17 else None
    if cmp90:
        accesses.append(['R', wait90-0x1c, 0x90, count[0x90]])
    for slot in slots:
        if slot == 'waiting':
            report()
    modify(0x90, wait90+(0x1a if n >= 17 else 0x1e), -1 if n >= 17 else 0)
    if slots == ['after_store']:
        report()
    cmp_aux = [count[0x8c], 4] if not lane_skipped and n >= 17 else None
    if cmp_aux:
        accesses.append(['R', cmp8c-2, 0x8c, count[0x8c]])
    if not lane_skipped:
        modify(0x8c, cmp8c+(0x82 if n >= 17 else 0x86), -1 if n >= 17 else 0)
    assert row['comparison'] == [cmp_aux, cmp90]
    assert row['accesses'] == accesses
    assert row['end'] == [count[field] for field in FIELDS]


def check_case(case, build, name):
    shift = name.startswith('aux-')
    first = name.startswith('lane3-')
    wait90, cmp8c = NEXT_WAIT[build], LANE4_COMPARE[build]
    reset = LANE_SITES[build][1]
    inc8c = FOLLOW[build][0]+0xd6
    assert case['start'] == [0, 0]
    assert case['prefix'] == [['W', reset+0x6e, 0x8c, 0], ['W', reset+0x72, 0x90, 0],
                              ['R', inc8c-8, 0x8c, 0], ['W', inc8c, 0x8c, 1],
                              ['W', wait90+0x1e, 0x90, 0]]
    assert [row['n'] for row in case['turns']] == list(WINDOW)
    prior = [0, int(shift)]
    for row in case['turns']:
        n = row['n']
        assert row['arg64'] == n-11 and row['start'] == prior
        shifted = n <= 17 and shift
        miss90 = ((n == 17 and first) or (n == 18 and name in ('lane3-silence', 'lane3-expire-first'))
                  or (n == 19 and name == 'aux-two'))
        miss_aux = n == 17 and shift
        before, after = row['bits']
        assert bool(before & BIT) == shifted
        assert row['lane3'] == [not shifted, int(not miss90), MASK if miss90 else before | BIT, int(miss90)]
        assert row['terminal_skip'] == int(miss90 or miss_aux)
        assert row['waits'] == [[MASK, 1000]] + ([] if miss90 else [[AUX, 1000]])
        down = []
        if miss_aux:
            down = [[4, cmp8c+0x64, 1]]
        elif not miss90:
            down = [[4, None, 0], [0, cmp8c-0x460, 0]]
        assert row['down'] == down
        late = n == 18 and name == 'lane3-expire-first'
        assert bool(after & BIT) == (shift and n == 16)
        assert bool(after & AUX_BIT) == late

        reports = REPORTS_F18.get(name, 1) if n == 18 else int(not (miss90 or miss_aux))
        slots = ['after_store' if shifted else 'waiting']*reports
        assert [x[1] for x in row['lv']] == slots
        check_accesses(row, build, slots, miss90)
        assert [x[0] for x in row['marks']] == (['expire'] if miss90 or miss_aux else []) + (
            [] if shifted else ['report']*reports)
        count = row['start'][:]
        for label, mask, _, state, result, bits, aux, lane3 in row['marks']:
            assert mask == (AUX if miss_aux else MASK) and state == 1
            assert result == (TIMEOUT if miss90 or miss_aux else 0)
            if label == 'report':
                count = [(v+1) & NEG for v in count]
                assert bits & BIT and bits & AUX_BIT
            else:
                assert not bits & (mask & ~0x80000000)
                if miss_aux:
                    count[1] = (count[1]-1) & NEG  # lane 3 already consumed its retained bit
            assert [aux, lane3] == count
        prior = row['end']


def validate(encoded, schedules=None):
    record = _numbers(encoded)
    build = record['build']
    assert (record['sha256'], record['load_base'], record['pin']) == (BUILDS[build][0], BASE, PIN)
    cell, reg = FOLLOW[build][3], REGISTRATION[build]
    addr = cell+FIELDS[0]
    origin = reg.startup_source+addr-0xc1800000
    assert record['scatter'] == dict(destination=addr, source=origin, file_offset=origin-BASE,
                                     original=[0, 0], copied=[0, 0], copy_entry=0x1002006c,
                                     stores=[['W', 0x10020072, field, 0] for field in FIELDS])
    cases = record['cases']
    assert set(cases) == set(schedules if schedules is not None else SCHEDULES[build])
    for name, case in cases.items():
        check_case(case, build, name)

    if {'lane3-one', 'lane3-expire-first'} <= cases.keys():
        # On the same deadline the same LV report reaches both words, but
        # the order decides whether 4.2 receives a chance to consume anything.
        early = cases['lane3-one']['turns'][2]
        late = cases['lane3-expire-first']['turns'][2]
        assert early['lv'] == late['lv'] and early['marks'][0][2] == late['marks'][1][2]
        assert early['end'] == [0, NEG] and late['end'] == [1, NEG]
    if 'lane3-two' in cases:
        row = cases['lane3-two']['turns'][2]
        assert row['end'] == [1, 0] and all(x[6:8] == [0, 0] for x in row['lv'])
    if 'aux-two' in cases:
        miss, resume = cases['aux-two']['turns'][-2:]
        assert miss['end'] == resume['end'] == [0, 0]
        assert not miss['lv'] and [x[6:8] for x in resume['lv']] == [[0, 0]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SCHEDULES)
    parser.add_argument('master', type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--trace', action='store_true')
    modes.add_argument('--check-trace', action='store_true')
    parser.add_argument('--schedule', choices=PRIMARY, help='inspect one schedule, without comparison')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    if args.schedule and (args.check_trace or args.schedule not in SCHEDULES[args.build]):
        parser.error('select a schedule registered for the build; --check-trace requires all schedules')
    data = args.master.read_bytes()
    if sha256(data).hexdigest() != BUILDS[args.build][0]:
        parser.error(f'{args.build} BLOCKED: unsupported extracted master')
    schedules = (args.schedule,) if args.schedule else SCHEDULES[args.build]
    result = replay(data, args.build, schedules)
    validate(result, schedules)
    if args.check_trace and result != json.loads(TRACE.read_text())[args.build]:
        raise SystemExit('changed counter evidence: inspect --trace before updating')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f'{args.build} PASS: {len(result["cases"])} counter schedules; no movie or device')


if __name__ == '__main__':
    main()
