"""Private-copy AVC refill, event service and result disposition on stock EG masters."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack

from analyze_frame_input import NATIVE_ENCODER
from analyze_frame_producer import ARG, BUILDS, CFG, RAM, STACK
from check_nikon_codec_order import direct_calls
from check_nikon_cold import require
from trace_avc_service import CONTROLLER as H, SERVICE
from trace_card_avc import AVC_ACTIVE, ENCODER
from trace_card_wait import STOP, enter
from trace_frame_identity import AVC
from trace_mipu_wait import (NativeFlags, PC, R0, R1, R2, R4, SET, SITES, SP, WAIT,
                             WaitTrace, code_hooks, ensure_page, registers, return_from_service, word)
from trace_nikon_stream_worker import slices

NOTICE, BANK = RAM+0xe000, RAM+0x4000
GROUP, FAULT = 0x420c0003, 0x420c0082


def planes(n):
    y = 0x60000000 + 0x400000*n
    return y, y+0x1fe000


def record(n):
    """Two synthetic NAL descriptors, not bitstream or pixel data."""
    start = 0x90000000 + 32*n
    return pack('<7I', 2, 9, 6, start, 1, 12, start+6).ljust(196, b'\0')


def triple(entries):
    """Expected order three from actual removals; never count a fallback as fresh."""
    require(1 <= len(entries) <= 3 and len(set(entries)) == len(entries), 'bad input identity')
    a, b, c = entries + [entries[-1]]*(3-len(entries))
    return [c, a, b]


class Worker:
    def __init__(self, image, build):
        self.t = t = WaitTrace(image, BUILDS[build][1])
        self.service = s = SERVICE[build]
        self.driver = NATIVE_ENCODER[build]
        self.avc = AVC[build]
        self.enc = ENCODER[build]
        self.shift = 0x104a46e6-s.consumer
        self.q = q = word(t, s.consumer+0x3fe)
        self.bank, self.ring = q+0x260, q+0x2a8
        self.stage, self.count = self.ring+0x89d8, self.ring+0xb7c8
        require(q == (0xc1d41ca8 if build == 'C1.70' else 0xc1d3f228), 'wrong queue')
        self.outer = self.enc.queue+0x4c
        for address in (H, self.outer, self.outer+0x240, AVC_ACTIVE, 0xc1800028, s.inner_task,
                        *range(q, q+0xe000, 4096)):
            ensure_page(t, address)
        self.flags = NativeFlags(t, SITES[build])
        t.run(s.outer_create, stop=s.task_start)
        require(t.unpack(self.outer-0x78+0x24, 'II') == (s.outer_handler | 1, 0x1fff), 'outer binding')
        t.run(s.inner_create, stop=s.task_start)
        self.task = s.inner_task
        self.handle = word(t, self.task+0x20)
        require(registers(t.cpu, R0, R1) == (self.task, s.task_loop | 1)
                and t.unpack(self.task+0x24, 'II') == (s.inner_handler | 1, 0x603f07ff), 'task binding')
        t.run(s.inner_init, self.task, stop=s.inner_init+0x12)
        t.run(self.pc(0x104a42d6), NOTICE | 1, NOTICE | 1)
        self.pops, self.sent, self.notes, self.turns, self.tests = [], [], [], [], []
        self.issues = []

    def pc(self, address):
        return address-self.shift

    def hooks(self):
        # Only replace external devices, lock operations, allocation and notification sinks.
        hooks = dict.fromkeys(self.enc.ring_locks, return_from_service)
        hooks[NOTICE] = self.notice
        hooks[self.driver.builder+0x14] = self.allocate
        hooks[self.driver.builder+0x10] = self.device
        hooks[self.driver.builder+0x46] = return_from_service
        for site in (0x104a47fe, 0x104a4c1a, 0x104a4c38, 0x104a4cb2,
                     0x104a4f30, 0x104a4ba4, 0x104a4bb6, 0x104a4ad8, 0x104a4b32,
                     0x104a4a4c, 0x10488382, 0x10488394, 0x10488afa):
            hooks[self.pc(site)] = self.device
        for site in (0x104a473a, 0x104a4f1a, 0x104a5060, 0x104a50c8):
            hooks[self.pc(site)] = self.observe
        return code_hooks(self.t, hooks)

    def allocate(self, cpu, pc, width, unused):
        cpu.reg_write(R0, BANK+len(self.sent)*0x100)
        cpu.reg_write(PC, (pc+4) | 1)

    def device(self, cpu, pc, width, unused):
        site = pc+self.shift
        if site == 0x104a47fe:
            _, bank, ptr = registers(cpu, R0, R1, R2)
            require(word(self.t, ptr) == 3 and self.t.unpack(ptr+0x4c, 'IH') == (3110400, 1920),
                    'not FHD triple')
            self.sent.append((bank+1, [self.t.unpack(ptr+4+12*i, '3I') for i in range(3)]))
        require(width == 4, 'incorrect device call')
        cpu.reg_write(R0, int(site == 0x104a4ba4))
        cpu.reg_write(PC, (pc+4) | 1)

    def notice(self, cpu, pc, width, unused):
        code, address = registers(cpu, R0, R1)
        if code == GROUP:
            first = word(self.t, self.ring+4)-14
            require(self.t.unpack(address, 'II') == (1, 15*18+0x114)
                    and word(self.t, address+0x3c8) == 15
                    and all(self.t.unpack(address+8+16*i, '4I') ==
                            (0x90000000+32*(i+first), 18, 0, 0) for i in range(15)), 'invalid group')
        self.notes.append((code, *self.state()))
        return_from_service(cpu, pc, width, unused)

    def observe(self, cpu, pc, width, unused):
        site = pc+self.shift
        if site == 0x104a473a:
            self.pops.append((cpu.reg_read(R4), *self.t.unpack(self.q+0x258, 'II')))
        elif site == 0x104a4f1a:
            self.turns.append((cpu.reg_read(R0), self.bits(), *self.state()))
        else:
            self.tests.append((pc, *self.state()))

    def bits(self):
        return self.flags.bits(self.handle)

    def state(self):
        return (self.t.unpack(H, 'B')[0], *self.t.unpack(self.ring, 'II'), word(self.t, self.count))

    def dispatch(self, mask):
        t, loop = self.t, self.service.task_loop
        require(self.bits() == mask and mask, 'wrong pending bits')
        start = len(self.flags.calls)
        t.cpu.reg_write(R0, self.task)
        t.cpu.reg_write(SP, STACK)
        t.advance(loop, loop+0x1c, thumb=True)
        _, code, args, timeout = self.flags.calls[start]
        require(code == WAIT and args[:3] == (self.handle, 0x603f07ff, 0x21)
                and timeout == 0xffffffff and word(t, args[3]) == mask
                and self.turns[-1][:2] == (mask, 0), 'wait, delivery or clear')

    def signal(self, mask):
        # Isolate a SET call with explicit mask; missed inputs use the real ROM callers.
        self.t.run(self.pc(0x104a4304), stop=self.pc(0x104a4308), regs=((R0, self.task), (R1, mask)))
        self.dispatch(mask)

    def open(self, config=(0, 1, 0)):
        t = self.t
        c64, c65, c70 = config
        t.put(CFG+0x64, '5B', c64, c65, 1, 2, 0)
        t.put(CFG+0x70, 'I', c70)
        t.run(self.service.opener, CFG, stop=self.service.opener+0x10)
        require(t.cpu.mem_read(self.outer, 128) == t.cpu.mem_read(CFG, 128), 'outer copy')
        t.put(AVC_ACTIVE, 'B', 2)  # Outer inlet, not the inner worker.
        t.run(self.pc(0x104884e8), self.outer, ARG)
        t.put(ARG+0x28, 'I', 0x0c000000)
        t.run(self.pc(0x104a51f8), ARG, ARG+0x24, stop=self.pc(0x104a4308))
        gate = t.unpack(self.q-0x4c, 'B')[0]
        require(t.unpack(self.q-0x5c, 'BBHH') == (1, 2, 3, 15)
                and gate == int(c65 == 1 and not c64 and c70 != 1), 'preset writer')
        self.dispatch(1)
        require(self.state() == (3 if gate else 1, 0, 0, 0), 'initial mode')
        t.put(self.bank+0x18, '5I', 0x90000000, 0x10000, 0x91000000, 0x10000, 0x10000)
        return gate

    def push(self, n):
        y, c = planes(n)
        self.t.put(ARG, 'HHIHHIHH', 1920, 1080, y, 1920, 0, c, 1920, 0)
        self.t.run(self.avc.wrapper, ARG)
        ok = self.t.cpu.reg_read(R0)
        if ok:
            slot = word(self.t, self.q+0x258)
            require(self.t.cpu.mem_read(self.q+20*slot, 20) == self.t.cpu.mem_read(ARG, 20),
                    'push copy')
        return ok

    def callback(self, kind, n=0):
        self.t.put(ARG, '2I', kind, ARG+0x100)
        if kind == 4:
            self.t.cpu.mem_write(ARG+0x100, record(n))
        self.t.run(self.pc(0x104a4c44), 0, ARG)
        if kind == 4:
            require(word(self.t, self.ring) == n
                    and self.t.cpu.mem_read(self.ring+8+196*n, 196) == record(n), 'result copy')

    def tick(self, expected):
        """One outer service, changing stacks only while servicing the inner request."""
        t = self.t
        caller = self.pc(0x104a43a6)
        enter(t, self.service.outer_handler, caller, STACK+0x2000, (0x10,))
        context = t.cpu.context_save()
        self.dispatch(0x10)
        t.cpu.context_restore(context)
        t.advance(caller, STOP, thumb=True)
        self.issues.append((*t.unpack(self.bank+12, 'II'), word(t, H+0x48), word(t, self.outer+0xd0)))
        require(word(t, H+0x48) == word(t, self.outer+0xd0) == int(expected), 'wrong issue response')

    def complete(self):
        """Forward a real retirement code; the previous result is already staged."""
        code = self.notes[-2 if self.notes[-1][0] == GROUP else -1][0]
        require(code == 0x420c0002 and word(self.t, self.outer+0xd0) == 1, 'no retire')
        t, loop = self.t, self.service.task_loop
        t.run(self.pc(0x10488ada), code, 0)
        handle = word(t, self.outer-0x78+0x20)
        require(self.flags.bits(handle) == 0x100, 'no completion bit')
        t.run(loop, self.outer-0x78, stop=loop+0x1c)
        require(not self.flags.bits(handle) and not word(t, self.outer+0xd0), 'busy after completion')

    def ack(self, number):
        self.callback(2 if number % 2 else 3)
        self.dispatch(0x80)

    def prime(self, depth, config=(0, 1, 0)):
        gate = self.open(config)
        for n in range(1, 19+depth):
            require(self.push(n) == 1, 'input rejected')
        if gate:
            self.signal(8)
        else:
            self.tick(True)
        for n in range(1, 15):
            self.callback(4, n)
            self.dispatch(0x40)
            require(self.t.cpu.mem_read(self.stage+196*(n-1), 196) == record(n), 'stage copy')
            if not gate:
                self.complete()
            if n in (3, 6, 9, 12):
                self.ack(n//3)
            if not gate:
                self.tick(True)
        state = 4 if gate else 2
        require(self.state() == (state, 14, 14, 14)
                and self.t.unpack(self.q+0x258, 'II') == (18+depth, 18)
                and self.t.unpack(self.bank, 'BBH4I') == (0, 1, 0, 1, 1, 18, 0 if gate else 15)
                and len(self.sent) == 6 and len(self.pops) == 18, 'wrong precondition')
        for k, (bank, rows) in enumerate(self.sent):
            require(bank == 1+k%2 and rows == [(3110400, *planes(3*k+n)) for n in (3, 1, 2)],
                    'bad initial bank order')
        self.issues.clear()
        self.notes.clear()
        self.turns.clear()
        self.tests.clear()
        self.flags.calls.clear()

    def report(self):
        return dict(pops=self.pops[18:], banks=self.sent[6:], turns=self.turns, notices=self.notes,
                    issues=self.issues, branches=self.tests, state=self.state(), input=self.t.unpack(self.q+0x258, 'II'),
                    assigned_issued=self.t.unpack(self.bank+12, 'II'),
                    sets=[args[1] for _, op, args, _ in self.flags.calls if op == SET and args[0] == self.handle])


def verify(row, depth):
    """Check physical removals, not the number of slots handed to the driver."""
    n = 18+depth
    active = [planes(i) for i in range(19, n+1)]
    expected = triple(active) if active else [planes(18)]*3
    require(row['pops'] == [(int(i <= n), n, min(i, n)) for i in (19, 20, 21)]
            and row['input'] == (n, n) and row['banks'] == [(1, [(3110400, *p) for p in expected])]
            and row['assigned_issued'] == (21, 0), 'wrong removal or reused planes')
    fail = depth < 3
    state = 7 if fail else 4
    require(row['sets'] == [128]+[512]*(3-depth)+[64, 64]
            and row['turns'] == [(128, 0, 4, 14, 14, 14), (576 if fail else 64, 0, 4, 15, 14, 14),
                                 (64, 0, state, 16, 15, 0)], 'not a combined wake or missing SET')
    require(row['notices'] == [(0x420c0002, 4, 15, 14, 14), (GROUP, 4, 15, 15, 15),
                                (FAULT, 7, 15, 15, 0) if fail else (0x420c0002, 4, 16, 15, 0)]
            and row['state'] == ((7, 16, 15, 0) if fail else (4, 16, 16, 1)), 'priority or result loss')


def matrix(w, depth):
    w.prime(depth)
    w.ack(5)
    error = 0x200 if depth < 3 else 0
    require(w.bits() == error and w.state() == (4, 14, 14, 14), 'premature error transition')
    w.callback(4, 15)
    w.dispatch(0x40 | error)
    w.callback(4, 16)
    w.dispatch(0x40)
    require(w.t.cpu.mem_read(w.stage, 196) == (bytes(196) if error else record(16)), 'staging mismatch')
    require(w.tests == [(w.pc(0x104a5060), 4, 15, 14, 14)]
            + ([(w.pc(0x104a50c8), 7, 15, 15, 0)] if error else [])
            + [(w.pc(0x104a5060), 7 if error else 4, 16, 15, 0)], 'branch order')
    row = w.report()
    verify(row, depth)
    return row


def recovery(w):
    matrix(w, 2)
    for n in (21, 22, 23):
        require(w.push(n) == 1, 'late push')
    w.callback(4, 17)
    w.dispatch(0x40)
    w.ack(6)
    require(w.sent[-1] == (2, [(3110400, *planes(i)) for i in (23, 21, 22)])
            and w.t.unpack(w.q+0x258, 'II') == (23, 23), 'no late refill')
    for bit in (1, 2, 8, 16, 32, 0x100, 0x200, 0x400):
        w.signal(bit)
        require(w.state() == (7, 17, 15, 0), 'unexpected rearm')
    require(w.push(24) == 1, 'no late push')
    w.signal(4)
    require(w.state() == (0, 0, 0, 0) and w.t.unpack(w.q+0x258, 'II') == (0, 0)
            and not any(w.t.cpu.mem_read(w.q, 0x274)), 'cleanup retained work')
    return w.report()


def guarded(w):
    w.prime(2, (1, 0, 0))
    w.ack(5)
    for n in (16, 17, 18, 19):
        w.callback(4, n-1)
        w.dispatch(0x40)
        w.complete()
        if n == 17:
            require(w.state() == (2, 16, 16, 1)
                    and w.t.cpu.mem_read(w.stage, 196) == record(16), 'no continuity')
        if n == 19:
            w.ack(6)
        w.tick(n != 19)
        require(w.t.unpack(w.bank+12, 'II') == (18, min(n, 18)) and w.bits() == 0
                and len(w.pops) == 18, 'unguarded drain')
    require(w.push(21) == 1, 'no guarded arrival')
    w.tick(True)
    require(w.t.unpack(w.bank+12, 'II') == (21, 19) and w.sent[-1] ==
            (1, [(3110400, *planes(i)) for i in (21, 19, 20)]), 'no guarded retry')
    w.callback(4, 19)
    w.dispatch(0x40)
    require(w.state() == (2, 19, 19, 4), 'no result after retry')
    return w.report()


def timing(w, early):
    """Move result delivery relative to the *same* single error, not a new guest schedule."""
    w.prime(2)
    w.ack(5)
    if not early:
        w.dispatch(0x200)
    w.callback(4, 15)
    w.callback(4, 16)
    w.dispatch(0x240 if early else 0x40)
    require(w.state() == ((7, 16, 16, 1) if early else (7, 16, 14, 14))
            and (w.t.cpu.mem_read(w.stage, 196) == record(16)) == early, 'wrong delivery order')
    return w.report()


def empty(w):
    w.open()
    # Start directly at the forced-refill entry, without any cached pointer.
    w.t.run(w.service.consumer, 1, 1)
    require(not w.t.cpu.reg_read(R0) and w.bits() == 0 and w.pops == [(0, 0, 0)]
            and not w.sent, 'missing cache not distinguished')
    return dict(pops=w.pops, mask=w.bits())


def full(w):
    w.open()
    for i in range(1, 31):
        require(w.push(i) == int(i < 30), 'capacity')
    require(w.t.unpack(w.q+0x258, 'II') == (29, 0) and word(w.t, H+0x5c) == 30, 'offer is not acceptance')
    w.t.run(w.service.consumer, 1, 0)
    require(w.push(31) == 1 and w.t.unpack(w.q+0x258, 'II') == (0, 3), 'wrap')
    return dict(capacity=29, wrapped=(0, 3))


def eligibility(w, config):
    """Clearing the gate alone does not make the outer task request 0x10."""
    gate = w.open(config)
    w.t.run(w.service.outer_handler, 0x10)
    require(not gate and w.bits() == 0 and w.state()[0] == 1, 'unexpected issue with +65=1')
    return dict(config=config, gate=gate, mask=w.bits())


def competing(w):
    """An unexpected bank can signal the same bit even before emptying the ring."""
    w.prime(3)
    w.ack(6)
    require(w.bits() == 0x200 and len(w.pops) == 18 and len(w.sent) == 6, 'invalid bank mismatch')
    w.dispatch(0x200)
    require(w.state() == (7, 14, 14, 14), 'no mismatch error')
    return w.report()


def backlog(w, count):
    w.open()
    # Boundary test of the result path alone, with an active simulated worker.
    w.t.put(H, 'B', 4)
    for n in range(1, count+1):
        w.callback(4, n)
    w.dispatch(0x40)
    require(w.state() == ((4, 90, 90, 0) if count == 90 else (4, 91, 0, 0))
            and w.bits() == (0 if count == 90 else 0x200), 'backlog boundary')
    return dict(count=count, state=w.state(), mask=w.bits())


def callers(image, build):
    """Bound the direct callers; not a search for indirect calls or arbitrary entry points."""
    delta = 0x104a46e6-SERVICE[build].consumer
    reset = 0x107605b4 if build == 'C1.70' else 0x1075da4c
    normalized = {
        0x104a48a8: [0x104a506e],
        0x104a46e6: [0x104a487a, 0x104a4898, 0x104a4a10, 0x104a4a28,
                     0x104a4a6a, 0x104a4a8c, 0x104a4b50, 0x104a4b72],
        0x10487c40: [0x1048838e, 0x104889d4],
        0x104a520c: [0x10487c4e],
        0x104a5208: [0x1048893e],
    }
    wanted = {p-delta: [i-delta for i in sites] for p, sites in normalized.items()}
    wanted[0x104a42ca-delta] = [reset]
    found = direct_calls(image, wanted)
    require(wanted == found and not any(pack('<I', pc | 1) in image for pc in wanted),
            'unexpected direct caller or Thumb function literal')
    return found


def run(build, image):
    original = slices(build, image)
    result = dict(build=build, master=sha256(image).hexdigest(), slices=original,
                  callers=callers(image, build), cases={})
    for name, function, args in (
            ('all', matrix, [3]), ('last', matrix, [2]), ('two', matrix, [1]),
            ('cached', matrix, [0]), ('empty', empty, []), ('full', full, []),
            ('late', recovery, []), ('guard', guarded, []), ('mismatch', competing, []),
            ('clear64', eligibility, [(1, 1, 0)]), ('clear70', eligibility, [(0, 1, 1)]),
            ('limit', backlog, [90]), ('over_limit', backlog, [91]),
            ('both_before', timing, [True]), ('both_after', timing, [False])):
        w = Worker(image, build)
        with w.hooks():
            result['cases'][name] = function(w, *args)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.build, args.master.read_bytes()), sort_keys=True))
