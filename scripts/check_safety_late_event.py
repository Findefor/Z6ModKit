"""L1: hold an existing IIP report across F12 and race it with the F13 timeout."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from analyze_frame_producer import BASE, BUILDS, load_master
from avc_pixel_model import library
from avc_w8_lane import BIT, Lane, MASK
from avc_w8_port import NEXT_WAIT
from avc_w8_prepared import _numbers
from check_avc_output import encode
import check_w8_lane as lane
from check_w8_raw import PreparedProbe, PreparedSession, run_case
from movie_iip_model import MODEL
from trace_iip_completion import wait_state
from trace_mipu_wait import PC, R0, R1, R5, R7, TIMEOUT, registers, word
import w8_ipcu_model as ipcu

TRACE = lane.TRACE.with_name('safety-late-event.json')
CASES = ('held', 'irq_first', 'timeout_first', 'after_clear', 'after_store')


class ParkedLane(Lane):
    def inspect(self, variant):
        self.order = variant
        return super().inspect('held')

    def follow_next(self):
        # Original F12 timeout and F13 SEND, ACK, reply and lane-3 park.
        prefix = super().follow_next()
        assert prefix['state'] == 2 and list(prefix['pending']) == lane.LIVE_STATUS
        t, tc = self.t, prefix['tc']
        parked = self.park(tc, self.group, MASK, timeout=1000)
        wait = parked[0]
        due = t.unpack(tc + 0x60, 'Q')[0]
        history = []

        resumed = False

        def capture(step):
            if resumed:  # The wait result slot may already have been reused.
                history.append(dict(step=step, tick=self.clock.snapshot()['now'],
                                    pc=t.cpu.reg_read(PC), bits=self.flags.bits(self.group),
                                    pending=word(t, self.cell0+0x90), count=word(t, self.cell0+0xac),
                                    level=self.dev.lib.probe_level(), status=self.dev.status()))
                return
            history.append(dict(step=step, tick=self.clock.snapshot()['now'],
                                **wait_state(t, self.flags, wait), pattern=word(t, wait['pattern_output']),
                                pending=word(t, self.cell0+0x90), count=word(t, self.cell0+0xac),
                                level=self.dev.lib.probe_level(), status=self.dev.status()))

        def service():
            # Same pending second level, not a new LV callback or a synthetic SET.
            self.deliver_image('after_terminal')
            capture('irq')

        capture('park')
        assert not self.clock.dispatch_at(due - 1)
        capture('before_due')
        self.clock.set_time(due)
        if self.order == 'irq_first':
            service()
        assert not self.clock.dispatch()
        capture('timeout_scan')
        if self.order == 'timeout_first':
            service()
        branch = NEXT_WAIT[self.build]
        self.resume_wait(parked, branch+4)
        returned = t.cpu.reg_read(R0)
        pattern = word(t, wait['pattern_output'])
        resumed = True
        # The guest unconditionally clears BIT and then stores zero to +90
        # on this path. Stop at the actual store and its successor.
        store = branch + 0x1e
        self.until(branch+4, store)
        assert registers(t.cpu, PC, R5, R7) == (store, self.cell0+0x64, 0)
        capture('cleared')
        if self.order == 'after_clear':
            service()
        self.until(store, store+2)
        capture('stored')
        if self.order == 'after_store':
            service()
        self.until(store+2, self.gs.complete)
        completion = registers(t.cpu, R0, R1)
        skip = word(t, prefix['identity'][2]+4)
        return dict(prefix=prefix, due=due, history=history, returned=returned, output=pattern,
                    completion=completion, skip=skip, bits=self.flags.bits(self.group),
                    pending=word(t, self.cell0+0x90), count=word(t, self.cell0+0xac),
                    level=self.dev.lib.probe_level(), status=self.dev.status())


def run_one(data, build, name, h264, device):
    class Probe(PreparedProbe):
        producer_type = ParkedLane

    class Session(PreparedSession):
        probe_type = Probe

        def connect(self, *args):
            probe = super().connect(*args)
            probe.r.peer_device = ipcu.Peer(device)
            return probe

    with TemporaryDirectory() as folder:
        return encode(run_case(data, build, name, h264, Path(folder), session=Session, events=55))


def reference(build):
    old = json.loads(lane.TRACE.read_text())[build]
    lane.validate(old)
    return old


def check_prefix(run, old):
    """Compare actual observations, not just a label or a control hash."""
    for k in ('workers', 'payloads', 'setup', 'live', 'producer', 'counter'):
        assert run[k] == old[k], k
    assert run['device_io'] == old['transfers'] and run['data'] == old['cpu_pixels'] == []
    assert run['irqs'][:2] == old['irqs'][:2]
    assert run['flow'] == old['timeline'][:-1] + [old['timeout']['expiry']]
    terminal = old['timeout']['graph']
    assert all(value == terminal[key] for key, value in run['graph'].items())
    assert run['steps'][13:16] == terminal['resume']
    assert run['steps'][16:-1] == old['f13']['packet']
    assert run['follow']['prefix'] == old['f13']['held']
    last = run['steps'][-1]
    assert last['stage'] == 'return' and last['frame'] == old['refs'][1]['identity'][0]
    assert last['result'] == run['follow']['returned']


def check_delivery(run, old, name):
    """Use the prior report as a full path control. R3 is live across dispatch."""
    if name == 'held':
        assert len(run['irqs']) == 2
        return None
    assert len(run['irqs']) == 3
    irq = run['irqs'][-1]
    match = old['f13']['late_delivery']
    assert lane.check_irq(_numbers(old), _numbers(irq)) == lane.check_irq(_numbers(old), _numbers(match))
    assert irq['ns'] == run['steps'][-1]['ns'] == 100000 and irq['ticks'] == run['follow']['due']
    # Preserve the measured difference, not a repaired IRQ record. Job 8's
    # path is identical. In job 9 only R3 at the seven traced PCs may differ.
    assert irq['path'][:9] == match['path'][:9]
    r3, = {v[4] for v in irq['path'][9:]}
    for actual, expected in zip(irq['path'][9:], match['path'][9:]):
        assert actual == expected[:4] + [r3] + expected[5:]
    assert irq == dict(match, ticks=irq['ticks'], ns=irq['ns'], path=irq['path'])
    return r3


def replay(data, build):
    old = reference(build)
    assert sha256(data).hexdigest() == old['sha256']
    cases = {}
    with library(MODEL/'expeed6_h264.c') as h264, ipcu.library(MODEL/'expeed6_dsp.c') as device:
        for name in CASES:
            run = run_one(data, build, name, h264, device)
            check_prefix(run, old)
            row = run['follow']
            row['job9_r3'] = check_delivery(run, old, name)
            del row['prefix']
            cases[name] = row
    result = dict(build=build, sha256=sha256(data).hexdigest(), load_base=hex(BASE),
                  prefix=lane.TRACE.name, pin=old['model']['pin'], held=old['f13']['held'],
                  transfers=old['transfers'], lv_turns=len(old['live']), cases=cases)
    validate(result)
    return result


def validate(record):
    c = _numbers(record)
    build = c['build']
    old = _numbers(reference(build))
    assert c['sha256'] == BUILDS[build][0] and c['load_base'] == BASE
    assert c['prefix'] == lane.TRACE.name and c['pin'] == old['model']['pin']
    assert c['held'] == old['f13']['held'] and c['lv_turns'] == len(old['live']) == 2
    assert c['transfers'] == old['transfers'] == sum(x['transfers'] for x in old['live'])
    assert set(c['cases']) == set(CASES)
    start = old['timeout']['expiry']['ticks']
    low = c['held']['bits']
    assert not low & BIT and c['held']['pattern'] == MASK
    store = NEXT_WAIT[build] + 0x1e
    for name, row in c['cases'].items():
        due = row['due']
        assert due == start + 1001
        steps = ['park', 'before_due', 'timeout_scan', 'cleared', 'stored']
        if name != 'held':
            steps.insert(dict(irq_first=2, timeout_first=3, after_clear=4, after_store=5)[name], 'irq')
        assert [x['step'] for x in row['history']] == steps
        success = name == 'irq_first'
        assert row['job9_r3'] == dict(held=None, irq_first=128, timeout_first=128,
                                      after_clear=0, after_store=0)[name]
        for i, snap in enumerate(row['history']):
            fired = 'irq' in steps[:i+1]
            scanned = 'timeout_scan' in steps[:i+1]
            cleared = 'cleared' in steps[:i+1]
            stored = 'stored' in steps[:i+1]
            expected = low | (BIT if fired and (not cleared or name in ('after_clear', 'after_store')) else 0)
            assert snap['tick'] == (start if i == 0 else due-1 if i == 1 else due)
            assert snap['bits'] == expected and snap['count'] == 0
            assert snap['pending'] == int(fired and (not stored or name == 'after_store'))
            assert snap['level'] == int(not fired)
            assert snap['status'] == ([0]*3 if fired else lane.LIVE_STATUS)
            if cleared:
                assert snap['pc'] == store + (2 if stored else 0)
                assert not {'pattern', 'result', 'head'} & snap.keys()
            else:
                assert snap['state'] == (1 if fired or scanned else 2)
                assert snap['head'] == (0x20002000 if fired or scanned else c['held']['tc'])
                assert snap['result'] == (0 if success and fired else TIMEOUT)
                assert snap['pattern'] == (low | BIT if success and fired else MASK)
        assert row['returned'] == int(success) and row['skip'] == int(not success)
        assert row['output'] == (low | BIT if success else MASK)
        assert row['completion'] == [0x30000000, c['held']['identity'][1]]
        for k in ('bits', 'count', 'pending', 'level', 'status'):
            assert row[k] == row['history'][-1][k]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--check-trace', action='store_true')
    modes.add_argument('--trace', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    result = replay(load_master(args.master, args.build), args.build)
    if args.check_trace and result != json.loads(TRACE.read_text())[args.build]:
        raise SystemExit('changed evidence: inspect --trace before updating')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f'{args.build} PASS: five F13 schedules; one old IRQ, two LV turns, no reset or movie')


if __name__ == '__main__':
    main()
