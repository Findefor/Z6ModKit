"""Stock Z6 II output choices on isolated copies, without guest edits or stub returns."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import NamedTuple

from analyze_frame_producer import ARG, BASE, BUILDS, STACK, STOP
from avc_w8_property import SITES as PROPERTY
from check_nikon_output import SITES as QUEUES
from trace_card_avc import prepare_mutex_pool, source_probe
from trace_frame_identity import code_hooks
from trace_mipu_wait import (NativeFlags, REGISTRATION, SITES as KERNEL, WaitTrace,
                             initialise, registers, watch_writes, word, R0, R1, R2,
                             R3, R4, R5, R7, R8, R10, PC, LR, SP)
from unicorn.arm_const import UC_ARM_REG_R6 as R6
from trace_nikon_panel import SERVICE, SITES as PANEL


class Sites(NamedTuple):
    records: int
    current: int
    config: int
    bind: int
    issue: int
    device_event: int
    busy_event: int
    setter_mutex: int
    event_ctor: int
    side: int
    setter: int
    status_entry: int
    status_end: int
    status12: int
    event_init: int
    wait: int
    worker: int
    timer: int
    clock: int
    poll: int
    callback: int
    late: int
    reconcile: int
    active: int


SITES = {
    'C1.70': Sites(0xc1873968, 0xc2561664, 0xc20d2a78, 0x10402c28, 0x103c70ac,
                   0xc1887b20, 0xc1d1b044, 0xc188ccc0, 0x1035d32a, 0x10698b20,
                   0x1063f9f4, 0x104acc6a, 0x104ad2e0, 0x106360d4, 0x10637288,
                   0x104ae952, 0x10582d20, 0xc201bce4, 0xc18ad878, 0x106370e8,
                   0x10634d8c, 0x10543d9e, 0x10623508, 0x10639dd6),
    'C1.62': Sites(0xc18734e8, 0xc255e9b8, 0xc20cfe38, 0x10401d40, 0x103c6310,
                   0xc18876a0, 0xc1d185c4, 0xc188c7fc, 0x1035c3d2, 0x1069b838,
                   0x10643f0c, 0x106375b2, 0x10637c28, 0x1063a5fc, 0x1063b7b0,
                   0x104ab156, 0x1057d540, 0xc2019108, 0xc18aadf8, 0x1063b610,
                   0x1063930a, 0x10540226, 0x106239b8, 0x1063e2fe),
}
KEY = 0x100
FILTER = (0x120d, 0x120e, 0x120f, 0x1210, 0x12d3)


def check(ok, label):
    if not ok:
        raise ValueError(label)


def descriptor(t, key):
    group = word(t, 0x10101f94) + 28 * (key >> 8)
    base, count = t.unpack(group+12, 'HH')
    check((key & 255) < count, 'out of page')
    return word(t, 0x10101be0) + 16 * (base + (key & 255))


def verify_choice(row):
    """Fixed high panel, low 3300, previous request 3 established output 2."""
    req, config, current, previous, first, candidate, second, selected, result = row
    check(req in (0, 3, 4) and config in (0, 2, 3), 'scope')
    expected = ((previous+1) % 5 if req == 0 else
                0 if req == 3 or config == 3 else current & 255)
    old_guard = req == 3 and previous in (0, 3, 4)
    check(first == int(config == 2 or old_guard), 'first predicate')
    check(candidate == expected and second == int(candidate in (0, 3, 4)), 'candidate')
    check(selected == (2 if first or second else expected), 'selected')
    check(result == int(selected != 2 or (req == 0 and previous != expected)), 'change')


def verify_gate(captured, later, status, old_class, early):
    """Only for a real logical change, caller option 1, fresh property low."""
    check(captured in (0, 1, 2) and later == 1 and status in range(5), 'gate scope')
    check(old_class in (1, 4), 'old class')
    expected = [] if captured == 1 or status in (0, 3, 4) else [3 if old_class == 1 else 6]
    check(early == expected, 'early mask')


class Bench:
    def __init__(self, t, build):
        self.t, self.cpu = t, t.cpu
        self.s, self.p, self.q = SITES[build], PANEL[build], QUEUES[build]
        self.switch = self.p.guard+0x122
        self.resolve = self.p.guard-0x28
        initialise(t, REGISTRATION[build])
        flags = NativeFlags(t, KERNEL[build], 16)
        prepare_mutex_pool(t, flags, build, 32, 0x200c0000)
        table = word(t, word(t, word(t, 0x10100024)+0x3c)+0x1bc)
        for selector in (0x80500100, 0x80510100, 0x80340200, 0x80250300, 0x80240200):
            flags.services[selector] = word(t, table+4*((selector >> 16)-0x10000))
        self.prop = PROPERTY[build]

    def run(self, start, *args, end=STOP, stack=STACK, regs=()):
        for reg, value in [*zip((R0, R1, R2, R3), args), *regs, (SP, stack), (LR, STOP | 1)]:
            self.cpu.reg_write(reg, value)
        return self.advance(start, end)

    def advance(self, start, end):
        self.cpu.ctl_flush_tb()
        self.cpu.emu_start(start | 1, end, count=200000)
        check(self.cpu.reg_read(PC) == end, f'incomplete {start:x}')
        return self.cpu.reg_read(R0)

    def setup(self, config, allow):
        t, s, p = self.t, self.s, self.p
        row = descriptor(t, KEY)
        kind, width, current, factory = t.unpack(row, '4I')
        check((kind, width, current, word(t, factory)) == (7, 4, s.current, 0), '0100')
        check(t.unpack(s.records+12, 'II') == (current, 0x78)
              and current == word(t, s.records)+0x180, 'saved record')
        for pc in (self.prop.locks, self.prop.dimensions, 0x10100b44, 0x10101044):
            self.run(pc)
        self.run(0x10100350, end=0x1010035c)
        for mutex in (s.device_event+8, s.setter_mutex):
            self.run(self.q.lock_create, mutex, 0)
        for event in (s.device_event, s.busy_event):
            self.run(s.event_ctor, event)
        self.run(s.bind, 0, end=s.bind+14)
        # Native pending requests for both directions. Later requests follow
        # the occupied-slot callback, not an invented successful completion.
        for value in (0, 1):
            self.run(s.issue, end=s.issue+8, regs=((R4, value),))
        check(all(t.unpack(0xc18089ec, '2I')), 'missing busy slots')
        # Copy the ROM defaults. Any filter contrast uses the native setter.
        # The host provides saved DisSvC and config inputs on copies only.
        t.put(SERVICE, 'B', 2)
        self.run(0x1002006c, factory, current, 4)
        self.run(self.resolve)  # fault in the zero-initialized config page
        t.put(s.config, 'B', config)
        for key, enabled in zip(FILTER, allow):
            entry = descriptor(t, key)
            check(t.unpack(entry, '2I') == (7, 4), 'filter type')
            default = word(t, entry+12)
            check(word(t, default) == 1, 'filter default')
            self.run(0x1002006c, default, word(t, entry+8), 4)
            if enabled != word(t, default):
                self.run(s.setter, key, enabled)
            check(self.run(0x10100490, key) == enabled, 'filter setup')
        check(self.run(p.getter, 1) == 3 and self.run(0x10100490, 0x3300) == 0, 'input')
        return [hex(row), hex(current), hex(factory)]

    def choice(self, request, config):
        t, p, s = self.t, self.p, self.s
        calls, values, writes = [], {}, []
        switch = self.switch

        def observe(cpu, pc, width, unused):
            if pc == s.side:
                calls.append(cpu.reg_read(R0))
            elif pc == s.setter:
                writes.append(registers(cpu, R0, R1))
            elif pc == switch+0x58:
                values['second'] = cpu.reg_read(R0)
            else:
                values['decision'] = registers(cpu, R10, R7, R5, R8)

        before = self.run(0x10100490, KEY)
        with code_hooks(t, dict.fromkeys((s.side, s.setter, switch+0x58, switch+0x64), observe)), \
                watch_writes(t, [(s.current, 4)]) as stores:
            result = self.run(switch, request)
        previous, first, selected, old = values['decision']
        candidate, = t.unpack(p.output+4, 'B')
        row = [request, config, before, previous, first, candidate, values['second'], selected, result]
        verify_choice(row)
        check(old == 2 and t.unpack(p.output+2, 'B') == (2,)
              and self.run(self.resolve) == selected, 'old/readback')
        check(calls and calls[0] == 0 and (selected != 2 or calls[-1] == 1), 'side effects')
        expected = candidate if request == 0 else before
        check(writes == ([(KEY, candidate)] if request == 0 else [])
              and self.run(0x10100490, KEY) == expected, 'writer')
        check(stores == ([(0x10101a8e, s.current, 4, before, expected)]
                         if before != expected else []), 'typed store')
        return row

    def matrix(self, config):
        rows = []
        for current in range(5):
            self.run(self.switch, 3)
            check(self.run(0x10100490, KEY) == current, 'cycle order')
            rows.append(self.choice(4, config))
            # Request 3 can start at logical 1 after the candidate-1 arm.
            if self.run(self.resolve) == 2:
                rows.append(self.choice(3, config))
            else:
                check(self.run(self.switch, 3) == 1 and self.run(self.resolve) == 2, 'restore 2')
            if current < 4:
                for _ in range(current+1):
                    if self.run(self.resolve) == 2 and config == 0:
                        rows.append(self.choice(0, config))
                    else:
                        self.run(self.switch, 0)
        # Reversible all-enabled cycle. 3 resets +4, not the current word.
        self.run(self.switch, 3)
        cycle = []
        for _ in range(5):
            self.run(self.switch, 0)
            cycle.append(self.run(0x10100490, KEY))
        check(cycle == [1, 2, 3, 4, 0], 'reversible cycle')
        return rows

    def filter_test(self, allowed):
        t, s, p = self.t, self.s, self.p
        self.run(self.switch, 3)
        rows = []
        for i in range(2):
            with watch_writes(t, [(s.current, 4)]) as stores:
                result = self.run(self.switch, 1)
            check(stores == ([] if allowed or i else [(0x10101a8e, s.current, 4, 0, 1)]),
                  'filter store')
            rows.append([result, self.run(0x10100490, KEY), t.unpack(p.output+4, 'B')[0],
                         self.run(self.resolve), len(stores)])
        check(rows == ([[0, 0, 0, 2, 0]]*2 if allowed else
                       [[1, 1, 1, 1, 1], [0, 1, 1, 1, 0]]), 'request 1')
        return rows

    def event(self, suffix, payload=None):
        s = self.s
        if suffix == 0x12:
            self.run(s.status12, 0x4100012, 0, end=s.status12+0x36, stack=STACK-0x2000)
        else:
            if payload is not None:
                self.t.put(ARG, 'I', payload)
            self.run(s.status_entry, 0x4100000+suffix, ARG if payload is not None else 0,
                     end=s.status_end, stack=STACK-0x2000)
        return self.t.unpack(self.p.status, 'B')[0]

    def drain(self):
        for pc, args in ((self.q.drain_first, ()), (self.q.drain_second, (1,)),
                         (self.q.drain_first, ())):
            self.run(pc, *args, stack=STACK-0x2000)

    def outer(self, candidate, old_class, during=None, pending=False):
        t, p, s, q = self.t, self.p, self.s, self.q
        self.run(self.switch, 3)
        for _ in range(candidate):
            self.run(self.switch, 0)
        self.run(self.switch, 3)
        check(self.run(self.resolve) == 2 and self.run(0x10100490, KEY) == candidate, 'start')
        for pc in (s.event_init, s.event_init+0x22, s.event_init+0x3e):
            self.run(pc)
        self.run(s.worker+0x12e, end=s.worker+0x138)
        self.run(s.worker+0x142, end=s.worker+0x14a)
        self.run(self.switch+0xe2, old_class)
        check(self.run(p.old) == old_class, 'old class setter')
        check(self.event(11) == 1 and self.event(13) == 2, 'initial status')
        self.run(q.init, end=q.init_end)
        self.run(q.enable_api, 1, 1, 0)
        self.drain()
        check(word(t, p.template) == 5, 'initial template')
        # Start a real preceding timer, or also let the stock poll expire it.
        if pending:
            self.run(s.callback+0x30)
            if pending == 2:
                self.timer_test()
        snapshots, sends, packets, consumed, checks = [], [], [], [], []
        live, ack, sampled = [], [], []
        stops = {s.wait, p.sender+0x40, p.change, s.late+0xb0, s.late+0xc4}
        seen = []

        def observe(cpu, pc, width, unused):
            if pc in stops:
                seen.append(pc)
                cpu.emu_stop()
            elif pc in (p.change+0x18, s.late+4, p.change+0x36):
                sampled.append([hex(pc), cpu.reg_read(R0)])
            elif pc == 0x101017d8:
                if cpu.reg_read(R0) == 0x3300:
                    live.append(word(t, p.live))
            elif pc == p.sender-0x10c:
                ack.append([hex(cpu.reg_read(R0)), word(t, cpu.reg_read(R1))])
            elif pc == p.change-0x46:
                snapshots.append((t.unpack(p.output+1, 'B')[0], cpu.reg_read(R6)))
            elif pc == p.sender:
                sends.append([hex((cpu.reg_read(LR) & ~1)-4), *registers(cpu, R0, R1, R2)])
            elif pc in (q.disable_callback, q.disable):
                packets.append(word(t, cpu.reg_read(R0)+(8 if pc == q.disable else 0)))
            elif pc == p.consume:
                consumed.append(registers(cpu, R0, R1))
            elif pc == s.active:
                checks.append([hex((cpu.reg_read(LR) & ~1)-4), cpu.reg_read(R0)])
            elif pc == s.reconcile:
                checks.append(['reconcile'])
            else:
                checks.append(['return', cpu.reg_read(R0)])

        hooks = stops | {0x101017d8, p.change-0x46, p.sender, s.active, s.reconcile,
                         s.late-10, s.late+4, p.change+0x18, p.change+0x36}
        start = s.late-0x13e
        self.cpu.reg_write(SP, STACK)
        masks, gates = [], []
        # Stop *before* each instruction. Run a peer using a second stack,
        # then restore the exact suspended context and execute the stopped
        # instruction once without the stop hook. Queue state is never edited.
        with watch_writes(t, [(p.template, 4)]) as changes:
            for _ in range(16):
                self.cpu.ctl_flush_tb()
                with code_hooks(t, dict.fromkeys(hooks, observe)):
                    self.cpu.emu_start(start | 1, STOP, count=200000)
                pc = self.cpu.reg_read(PC)
                check(seen and seen.pop() == pc, 'unexpected caller exit')
                if pc == s.late+0xb0:
                    break
                ctx = self.cpu.context_save()
                if pc == s.wait:
                    self.run(s.worker, end=s.worker+0xaa, stack=STACK-0x2000)
                elif pc == p.change:
                    if during is not None:
                        self.event(*during)
                    gates.append([t.unpack(p.output+1, 'B')[0], t.unpack(p.status, 'B')[0]])
                else:
                    if pc == p.sender+0x40:
                        masks.append(word(t, self.cpu.reg_read(SP)+8))
                    queue_sites = (q.disable_callback, q.disable, p.consume, p.sender-0x10c)
                    with code_hooks(t, dict.fromkeys(queue_sites, observe)):
                        self.drain()
                self.cpu.context_restore(ctx)
                if pc == s.late+0xc4:
                    break
                self.cpu.ctl_flush_tb()
                self.cpu.emu_start(pc | 1, STOP, count=1)
                start = self.cpu.reg_read(PC)
            else:
                raise ValueError('unbounded caller')
        expected = int(candidate == 1)
        check(checks[-1] == ['return', expected], 'caller return')
        check(pc == s.late+(0xb0 if expected else 0xc4), 'late branch')
        if expected:
            check(snapshots == [(int(pending), int(pending == 1))], 'saved +1')
            (later, status), = gates
            check(status == {None: 2, (14,): 3, (15, 2): 0, (0x12,): 4}[during], 'event status')
            verify_gate(snapshots[0][0], later, status, old_class, masks[:1])
            check(masks == ([2 | old_class, old_class] if pending != 1 and during is None
                            else []), 'postwork')
        else:
            check(not snapshots and not gates and not masks, 'unchanged call')
        check(live and not any(live), 'fresh 3300')
        check((['reconcile'] in checks) == bool(masks), 'class recheck')
        expected_tests = [p.change+0x18, p.change+0x36] if masks else [] if expected else [s.late+4]
        check(sampled == [[hex(site), 0] for site in expected_tests], 'live calls')
        if masks:
            after = checks[checks.index(['reconcile'])+1:-1]
            check([x[1] for x in after] == [1, 4]*4, 'class read order')
        wire = masks if expected else [2]
        check(ack == [['0x4100011', m] for m in wire], ('completion', ack))
        check([a | (b << 1) | (c << 2) for _, a, b, c in sends] == masks, 'sender arguments')
        check(packets == [m for m in wire for _ in range(2)]
              and consumed == [(m, 0) for m in wire], ('packet sequence', packets, consumed))
        expected_changes = [(5, 4), (4, 0)] if 3 in wire else [(5, 1)] if wire else []
        check([x[3:] for x in changes] == expected_changes, 'template transitions')
        check(word(t, p.template) == (5 if not wire else 0 if 3 in wire else 1), 'template')
        return dict(case=[candidate, old_class, during, pending], snapshots=snapshots,
                    gates=gates, masks=masks, sends=sends, packets=packets,
                    consumed=consumed, acknowledgements=ack, low_reads=len(live), tests=sampled,
                    checks=checks, stores=[x[3:] for x in changes],
                    template=word(t, p.template), end=hex(pc))

    def timer_test(self):
        t, s, p = self.t, self.s, self.p
        check(t.unpack(s.timer, '6I') == (1, 200, 0, 0, s.callback | 1, 1), 'timer')
        rows = []
        for tick in (200, 201):
            t.put(s.clock, 'I', tick)
            expired = self.run(s.poll, 0)
            rows.append([tick, expired, word(t, s.timer), t.unpack(p.output+1, 'B')[0]])
        check(rows == [[200, 0, 1, 1], [201, 1, 0, 2]], 'timer expiry')
        return rows


def trace(image, build):
    check(sha256(image).hexdigest() == BUILDS[build][0], 'wrong master')
    output = dict(build=build, sha256=BUILDS[build][0], base=hex(BASE), matrix=[], outer=[])
    for config in (0, 2, 3):
        t = WaitTrace(image, BUILDS[build][1])
        with source_probe(t):
            b = Bench(t, build)
            output['row'] = b.setup(config, (1, 1, 1, 1, 1))
            check([b.event(0xf, 3), b.event(0xf, 2)] == [4, 0], 'status payload')
            output['matrix'].extend(b.matrix(config))
    for allow in (0, 1):
        t = WaitTrace(image, BUILDS[build][1])
        with source_probe(t):
            b = Bench(t, build)
            b.setup(0, (allow, 1, 1, 1, 1))
            output[f'filter{allow}'] = b.filter_test(allow)
    for case in [(1, 1), (0, 1), (2, 1), (1, 4), (1, 1, (14,)), (1, 1, (15, 2)),
                 (1, 1, (0x12,)), (1, 1, None, 1), (1, 1, None, 2)]:
        t = WaitTrace(image, BUILDS[build][1])
        with source_probe(t):
            b = Bench(t, build)
            b.setup(0, (1, 1, 1, 1, 1))
            test = b.outer(*case)
            output['outer'].append(test)
            if case == (1, 1):
                output['timer'] = b.timer_test()
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    print(json.dumps(trace(args.master.read_bytes(), args.build)))
