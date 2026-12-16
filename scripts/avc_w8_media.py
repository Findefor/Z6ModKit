"""Stock slot-0 probe, media queue and two scheduled flag tasks before capture.

Register behaviour: abaeyens/qemu-expeed 663416a2 (Arne Baeyens,
GPL-2.0-or-later), qemu/expeed6_{cd,pcie}.c. Narrow negative test, NOT
a PCI endpoint, disk image, QEMU boot or successful card insertion.
"""

from collections import Counter
from hashlib import sha256
import json
from typing import NamedTuple

from avc_stop_timer import DELAY
from avc_w8_upper import R5, R7, R10, UpperLane, declared_ram
from movie_mode2_upper import FlagTask, ORIGIN_STACK, ORIGIN_TCB
from trace_card_wait import select_task
from trace_mipu_wait import (PC, R0, R1, R2, R4, SP, STOP, WAIT, code_hooks, registers,
                             return_from_service, watch_writes, word)


class Sites(NamedTuple):
    detect: int
    bridge: int
    registry: int
    pins: int
    driver: int
    push: int
    pop: int
    send: int
    receiver: int
    config: int
    query: int
    bit2: int
    ui: int
    select: int
    kind: int


SITES = {
    'C1.70': Sites(0x105193d8, 0x1051a812, 0x1049ff90, 0x103d5c26, 0x104854de,
                   0x1049a108, 0x105090f4, 0x1049a20c, 0x1047755e, 0x1051b1c4,
                   0x10477a76, 0x10459bf8, 0x102459d2, 0x1049691e, 0x1049894a),
    'C1.62': Sites(0x10515a7c, 0x10516eb6, 0x1049f0c0, 0x103d4df6, 0x1048460e,
                   0x10499238, 0x10505798, 0x1049933c, 0x1047668a, 0x10517868,
                   0x10476ba2, 0x10458d24, 0x10245896, 0x10495a4e, 0x10497a7a),
}

CD, GLUE, DBI, CFG = 0x2b000000, 0x2b200000, 0x2a900000, 0x2a800000
BIND = 0xc1811e3c
CASES = ('no_endpoint', 'absent', 'held', 'reply_pending')


class Bus:
    """Only accesses observed here; no synthesized IRQ, config space or DMA."""

    def __init__(self, present):
        self.detect = 0x400 if present else 0
        self.reg, self.log = {}, []

    def read(self, cpu, off, width, base):
        value = self.reg.get(base+off, 0)
        if base == CD:
            value = {0x10: self.detect, 8: 0}.get(off, 0xffffffff)
        elif base == CFG:
            # npcie_cfg_read with no matching PCI function.
            value = 0xffffffff
        elif base == GLUE:
            if off == 0:
                value = (value & ~15) | 4
            elif off == 12:
                value |= 16
            elif off == 0x58:
                value = (value & ~0x3f0000) | 0x110000
            elif off == 0x210:
                value |= 1
        self.log.append(('r', cpu.reg_read(PC), base+off, width, value))
        return value

    def write(self, cpu, off, width, value, base):
        self.log.append(('w', cpu.reg_read(PC), base+off, width, value))
        if base in (GLUE, DBI):
            if (base, off) in ((GLUE, 0x24), (DBI, 0x830)):
                value = self.reg.get(base+off, 0) & ~value
            self.reg[base+off] = value

    def install(self, cpu):
        for base, size in ((CD, 4096), (GLUE, 4096), (DBI, 65536), (CFG, 65536)):
            if base == CD or self.detect:
                cpu.mmio_map(base, size, self.read, base, self.write, base)

    def report(self):
        # No subword access, CD interrupts or generic all-ones poll escape.
        assert all(w == 4 and a % 4 == 0 for _, _, a, w, _ in self.log)
        other = Counter()
        for op, _, a, _, _ in self.log:
            if CD <= a < CD+4096 and a != CD+16:
                assert a-CD in (4, 24)
                other[a, op] += 1
            if CFG <= a < CFG+65536:
                assert op == 'r'
        assert max(other.values(), default=0) < 64
        reads = [r for r in self.log if r[2] == CD+16]
        assert all(r[0] == 'r' and r[-1] == self.detect for r in reads)
        return dict(first=reads[0], polls=len(reads), count=len(self.log),
                    cfg=[r for r in self.log if CFG <= r[2] < CFG+65536],
                    sha256=sha256(json.dumps(self.log, separators=(',', ':')).encode()).hexdigest())


class MediaTask(FlagTask):
    """Like FlagTask.run, but also resume the native finite DELAYs."""

    def step(self, lane):
        t, k, clock = lane.t, lane.wait, lane.clock
        cpu, tc = t.cpu, self.tcb
        pending = self.pending()
        assert pending
        select_task(t, k, tc)
        cpu.context_restore(self.context)
        start = k.restore_wait
        waits = []

        def pause(core, pc, width, unused):
            core.emu_stop()

        for _ in range(128):
            cpu.ctl_flush_tb()
            with code_hooks(t, {clock.s.delay_park: pause}):
                cpu.emu_start(start, k.parked, count=600000)
            pc = cpu.reg_read(PC)
            state, = t.unpack(tc+0x2b, 'B')
            _, action, args, _ = lane.flags.calls[-1]
            if pc == clock.s.delay_park:
                assert action == DELAY and state == 2
                due, = t.unpack(tc+0x60, 'Q')
                assert due == clock.snapshot()['now']+args[0]+1
                waits.append(args[0])
                sleeping = cpu.context_save()
                t.on_irq_stack(k.unlock, k.lock, thumb=False)
                assert not clock.dispatch_at(due)
                assert t.unpack(tc+0x2b, 'B') == (1,)
                select_task(t, k, tc)
                cpu.context_restore(sleeping)
                start = clock.s.delay_resume
            else:
                assert pc == k.parked and action == WAIT
                if state == 1:
                    t.advance(pc, pc+4)
                    start = pc+4
                    continue
                self.park(*args[:3])
                return (self.obj, self.handle, pending, waits, args[:3], clock.snapshot()['now'])
        raise AssertionError('media task did not return to a flag wait')


class MediaLane(UpperLane):
    extra_semaphores = 1  # one more backing entry; driver creates its own semaphore

    def inspect(self, variant):
        assert self.media_case in CASES
        t, m = self.t, SITES[self.build]
        self.card_bus = Bus(self.media_case != 'absent')
        self.card_bus.install(t.cpu)
        self.media = dict(events=[], turns=[])
        probes = (m.push, m.pop, m.send, m.receiver, m.pop-0x112, m.pop-0x6c, m.pop+0xe6,
                  m.driver+0x23c, m.driver+0x27c, m.driver+0x286, m.driver+0x4b0, m.config-24,
                  m.detect-0xc0, m.detect-0x5a6, m.detect-0x4b2, m.query, m.query+10, m.bit2, m.bit2+4,
                  m.driver-0x152, m.driver-0x68, m.select, m.select+0x14, m.select+0x2a,
                  m.kind, m.kind+0x50)
        with code_hooks(t, dict.fromkeys(probes, self.observe_media)):
            super().inspect(variant)

    def observe_media(self, cpu, pc, width, unused):
        t, m, e = self.t, SITES[self.build], self.media['events']
        x, y, z, sp = registers(cpu, R0, R1, R2, SP)
        if pc == m.push:
            if x == self.media.get('queue'):
                e.append(('put', pc, x, t.unpack(y, '6I')))
        elif pc == m.pop:
            e.append(('take', pc, x, t.unpack(sp+0x14, '6I')))
        elif pc in (m.send, m.receiver):
            if 0x043a0000 <= x < 0x043a0100:
                e.append(('post' if pc == m.send else 'notify', pc, x, *t.unpack(y, 'B')))
        elif pc == m.driver+0x23c:
            e.append(('request', pc, t.unpack(x, '3I')))
        elif pc == m.driver-0x152:
            e.append(('device', pc, x))
        elif pc == m.driver-0x68:
            e.append(('failure', pc, x, cpu.reg_read(R5)))
        elif pc == m.select:
            e.append(('select', pc, x))
        elif pc == m.select+0x14:
            e.append(('present', pc, x))
        elif pc == m.select+0x2a:
            e.append(('entry', pc, x, y))
        elif pc == m.kind:
            e.append(('kind', pc, cpu.reg_read(R4)))
        elif pc == m.kind+0x50:
            e.append(('reject', pc, cpu.reg_read(R5)))
        elif pc == m.driver+0x4b0:
            e.append(('reply_store', pc, cpu.reg_read(R4)+8, x))
        elif pc == m.driver+0x27c:
            address = cpu.reg_read(R4)+8
            e.append(('load', pc, address, word(t, address)))
        elif pc == m.driver+0x286:
            e.append(('reply', pc, x))
        elif pc == m.config-24:
            e.append(('unaligned', pc, z))
        elif pc == m.detect-0xc0:
            e.append(('cap_read', pc, cpu.reg_read(R4), x))
        elif pc in (m.detect-0x5a6, m.detect-0x4b2):
            e.append(('cap_list' if pc == m.detect-0x5a6 else 'probe', pc, x))
        elif pc == m.pop-0x112:
            e.append(('attach', pc, x))
        elif pc == m.pop-0x6c:
            e.append(('compare', pc, *registers(cpu, R7, R10)))
        elif pc == m.pop+0xe6:
            e.append(('callback', pc, x, z, word(t, y), *t.unpack(y+4, 'B')))
        elif pc == m.query:
            e.append(('query', pc, x, y, *t.unpack(sp+1, 'B')))
        elif pc == m.query+10:
            e.append(('class', pc, x))
        else:
            e.append(('or2', pc, cpu.reg_read(R5)))

    def tasks_start(self):
        super().tasks_start()
        # F1 already acquired and launched. Run before issue(1), not
        # inside a pair of finite capture waits.
        t, s, m, e = self.t, self.sites, SITES[self.build], self.media
        self.evidence['media'] = e
        arena = self.src['owner'].allocations
        prior = set(arena)
        with self.switch(), declared_ram(t), watch_writes(t, [(s.slots, 2)]) as writes:
            select_task(t, self.wait, ORIGIN_TCB)
            e['begin'] = self.clock.snapshot()['now']
            self.call(m.detect, m.detect+22, stack=ORIGIN_STACK)
            self.call(m.bridge, m.bridge+14, stack=ORIGIN_STACK)
            self.call(m.bridge+62, m.bridge+88, stack=ORIGIN_STACK)
            self.call(m.registry, STOP, stack=ORIGIN_STACK)
            self.call(m.pins, m.pins+72, stack=ORIGIN_STACK)
            # Original flag objects and handlers; scheduler supplies TCBs
            # and enters the real task loop instead of booting all tasks.
            with code_hooks(t, {self.service.s.task_start: return_from_service}):
                self.call(m.driver, m.driver+44, stack=ORIGIN_STACK)
            control = word(t, m.driver+0x13a)-0x10
            e['driver_control'] = (control, *t.unpack(control+4, '3I'))
            dobj = word(t, m.driver+0x162)
            driver = MediaTask(self.service, 0x32700100, 0x32710000, dobj, 0x1f)
            obj = word(t, s.storage+0x76)
            e['queue'] = obj+0x224
            with code_hooks(t, {self.service.s.task_start: return_from_service}):
                self.call(s.storage+12, s.storage+0x24, stack=ORIGIN_STACK)
            worker = MediaTask(self.service, 0x32700000, 0x3270b000, obj, 1)
            e['tasks'] = [(p.obj, *t.unpack(p.obj+32, '3I')) for p in (worker, driver)]
            self.call(s.storage+0x4a, s.storage+0x8e, stack=ORIGIN_STACK)
            self.call(s.storage+0x96, STOP, stack=ORIGIN_STACK)
            self.call(s.probe+0x378, s.probe+0x37a)
            self.call(s.probe+0x3ca, s.probe+0x3f0)
            with watch_writes(t, [(BIND, 4)]) as ui:
                self.call(0x102017dc, 0x102017e4, stack=ORIGIN_STACK)
            e['bind'] = ui
            self.call(s.probe, STOP, 1, stack=ORIGIN_STACK)
            e['queued'] = (s.probe, t.cpu.reg_read(R0), *t.unpack(s.slots, '2B'), worker.pending())
            with watch_writes(t, [(dobj+0x34, 4)]) as reply:
                e['turns'].append(worker.step(self))
                e['blocked'] = (driver.pending(), worker.pending(), *t.unpack(s.slots, '2B'))
                self.dispatch_slots(worker, driver)
                e['reply_changes'] = reply
            # Do not service the other slot or manufacture a completion.
            high = self.movie.higher
            e['before'] = (driver.pending(), worker.pending(), *t.unpack(s.slots, '2B'), high.pending())
            e['resume'] = high.run()
            e['slots'] = writes
            e['allocations'] = [(a, arena[a]) for a in sorted(set(arena)-prior)]
            e['end'] = self.clock.snapshot()['now']

    def dispatch_slots(self, worker, driver):
        e = self.media
        if self.media_case in ('no_endpoint', 'reply_pending'):
            e['turns'].append(driver.step(self))
            assert worker.pending() == 2 and not driver.pending()
            if self.media_case == 'no_endpoint':
                e['turns'].append(worker.step(self))

    def encode_group(self):
        self.media['bus'] = self.card_bus.report()
        return super().encode_group()


def property_prefix(data, build, mode):
    """Separate early caller controls. No transplant into the capture guest."""
    from unicorn import UC_HOOK_MEM_WRITE
    from analyze_frame_producer import BUILDS
    from trace_card_avc import source_probe
    from trace_mipu_registration import initialise
    from trace_mipu_wait import REGISTRATION, WaitTrace, ensure_page

    t = WaitTrace(data, BUILDS[build][1])
    initialise(t, REGISTRATION[build])
    group = word(t, 0x10101f94)
    root = word(t, group+4)
    for addr in (root, root+16):
        ensure_page(t, addr)
    cpu = t.cpu
    check = 0x1010261e if build == 'C1.70' else 0x101025ea
    begin, stop = {'defaults': (0x10200634, 0x1020063c), 'next_only': (0x10200638, 0x1020063c),
                   'group0': (check, STOP)}[mode]
    events = []

    def store(core, op, address, width, value, unused):
        if address in (root, root+16):
            events.append(('write', core.reg_read(PC), address, width, value))

    def observe(core, pc, width, unused):
        if pc == check+16:
            index = core.reg_read(R0)
            events.append(('bank', pc, index, *t.unpack(index, 'B')))
        elif pc == 0x10200638:
            events.append(('next', pc, word(t, root), word(t, root+16)))
        else:
            events.append(('key', pc, core.reg_read(R0)))

    with source_probe(t), code_hooks(t, dict.fromkeys((check+16, 0x10200638, 0x1010077a), observe)):
        cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=root, end=root+19)
        if mode == 'group0':
            cpu.reg_write(R0, 0)  # diagnostic group index, not a setting
        cpu.ctl_flush_tb()
        cpu.emu_start(begin | 1, stop, count=2000000)
        assert cpu.reg_read(PC) == stop
        return dict(start=begin, stop=stop, result=cpu.reg_read(R0), events=events,
                    root=root, after=[word(t, root), word(t, root+16)])
