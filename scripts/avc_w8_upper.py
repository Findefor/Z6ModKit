"""Boot slices for the movie property queue, upper admission and owner FIFO.

Two experiments, not a splice: follow the cold guest through the failed
START and AVC guard. Replay the pre-opened #33 guest separately.
"""

from contextlib import contextmanager, ExitStack
import json
import subprocess
from typing import NamedTuple

from unicorn import UC_HOOK_MEM_READ_UNMAPPED, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_WRITE_UNMAPPED
from unicorn.arm_const import UC_ARM_REG_R5 as R5, UC_ARM_REG_R7 as R7, UC_ARM_REG_R10 as R10

import avc_w8_property as prop
from avc_producer_stream import frame_addresses
from avc_w8_frame import RecordingLane, active, hashes
from avc_w8_raw import ENCODER
from avc_w8_restart import SITES as START
from check_avc_output import counts
from check_w8_admission import Boundary
from movie_mode2_upper import ORIGIN_STACK, ORIGIN_TCB
from trace_card_avc import AVC_ACTIVE, source_probe
from trace_card_wait import select_task
from trace_mipu_wait import (LR, PC, R0, R1, R2, R3, R4, SP, STOP, WAIT, code_hooks, ensure_page,
                             registers, return_from_service, watch_writes, word)


class Sites(NamedTuple):
    settings_boot: int
    bitmap: int
    locks: tuple
    mode: int
    mask_or: int
    rule: int
    gpio_bind: int
    gpio_read: int
    owner_literal: int
    notify: int
    media_lock: int
    slots: int
    objects: int
    storage: int
    query: int
    probe: int
    status: int
    classify: int
    check35: int
    bit1: int
    lock_mode: int
    active: int
    phase_store: int
    ui_guard: int
    phase_load: int


SITES = {
    'C1.70': Sites(0x107684e0, 0x10227b5a, (0xc18692b0, 0xc18697a4, 0xc18696c8, 0xc23e2738),
                   0x103f32a6, 0x1034d00a, 0x1033aaba, 0x107638da, 0x1038815a, 0x103ea0bc,
                   0x103e9dd4, 0x1047754c, 0xc188abd8, 0xc189dab4, 0x1050991e, 0x1050abe6,
                   0x1042ef52, 0x10519590, 0x10477af8, 0x1045c14e, 0x10459c36, 0x103e8de2, 0x10488ca2,
                   0x103f3418, 0x1020e644, 0x10492a84),
    'C1.62': Sites(0x10765978, 0x10227b12, (0xc1868e30, 0xc1869324, 0xc1869248, 0xc23dfa98),
                   0x103f49ca, 0x1034c0e6, 0x1033a146, 0x10760d72, 0x10387446, 0x103eb7ec,
                   0x103eb50a, 0x10476678, 0xc188a738, 0xc189b038, 0x10505fc2, 0x1050728a,
                   0x1042e06a, 0x10515c34, 0x10476c24, 0x1045b27a, 0x10458d62, 0x103ea52e, 0x10487dd2,
                   0x103f4b3c, 0x1020e618, 0x10491bb4),
}

GPIO = 0xc1811a80


def decode_group(units, planes):
    """Raw bank bytes, NOT a host mux. Compare both active planes on all six pictures."""
    data = b''.join(units)
    probe = subprocess.run(['ffprobe', '-v', 'error', '-f', 'h264', '-show_frames', '-show_entries',
                            'frame=width,height,key_frame,pict_type', '-of', 'json', 'pipe:0'],
                           input=data, capture_output=True, check=True)
    rows = json.loads(probe.stdout)['frames']
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-f', 'h264', '-i', 'pipe:0',
                          '-pix_fmt', 'nv12', '-f', 'rawvideo', 'pipe:1'],
                         input=data, capture_output=True, check=True).stdout
    frame = b''.join(planes)
    assert len(units) == len(rows) == 6 and raw == frame*6
    return dict(format='Annex B', frames=rows, matched=6, unique=1, planes=hashes(planes))


@contextmanager
def boot_heap(t, build, sizes):
    # A monotonic source of fresh backing, disjoint from the capture arenas.
    # No object fields, settings, or media descriptors come from the host.
    start = ENCODER[build].heap_alloc
    cursor = 0x32000000

    def allocate(cpu, pc, width, unused):
        nonlocal cursor
        size, arena = registers(cpu, R0, R1)
        dest = cursor
        cursor += (size+63) & ~63
        assert size and cursor <= 0x32600000
        sizes.append((arena, size))
        cpu.reg_write(R0, dest)
        return_from_service(cpu, pc, width, unused)

    t.cpu.mem_map(cursor, 0x600000)
    with code_hooks(t, {start: allocate, start+0x12: allocate}):
        yield


@contextmanager
def declared_ram(t):
    # The initialized alias table maps the storage work area into the
    # noncached aperture. Only map ZI described by the master. Never MMIO.
    rows = [t.unpack(a, '4I')[1:3] for a in range(0x10034040, 0x10034100, 16)
            if word(t, a+12) == 0x10020088]
    alias, _, ram = t.unpack(t.s.alias_table+12, '3I')
    assert (alias, ram) == (0x14000000, 0xc6100000)
    ranges = rows + [(alias+base-ram, n) for base, n in rows if ram <= base < 0xc6800000]

    def backing(cpu, op, addr, width, value, unused):
        if not any(base <= addr <= addr+width-1 < base+n for base, n in ranges):
            return False
        for a in (addr, addr+width-1):
            ensure_page(t, a)
        return True

    hook = t.cpu.hook_add(UC_HOOK_MEM_READ_UNMAPPED | UC_HOOK_MEM_WRITE_UNMAPPED, backing)
    try:
        yield
    finally:
        t.cpu.hook_del(hook)


class UpperLane(RecordingLane):
    extra_events = 4  # command group, two settings objects and phase-1 subscriber

    def inspect(self, variant):
        t = self.t
        self.sites = s = SITES[self.build]
        self.prop = p = prop.SITES[self.build]
        self.start = q = START[self.build]
        self.mask = word(t, p.reset+0x31a)+0x14
        self.settings_base = word(t, q.snapshot_literal)
        self.owner_state = word(t, s.owner_literal)
        self.cold = not self.movie.lower_checkpoint
        if self.cold:
            self.extra_events -= 6  # omitted lower AVC and writer OPEN groups
        if variant == 'no_ui':
            self.extra_events -= 1
        self.evidence = e = dict(cold=self.cold, path=[], reports=[], inputs=[], changes=[], decisions=[],
                                 owner=[], heap=[], guards=[], flags=[], ui=[], pins=[], phase=[], at_submit=[],
                                 lower_enable=self.requests.service.registration.get('active_store'))
        for a in (self.mask, self.settings_base+0x18c, p.current, GPIO, s.slots, s.objects, self.owner_state):
            ensure_page(t, a)
        sites = (p.accumulate, p.caller-0x40, p.caller-0x2a, p.caller-0x1c, p.publish,
                 0x10100640, prop.QUEUE_APPEND, prop.QUEUE_UNPACK, q.parameter_receiver,
                 s.mask_or, s.rule, s.rule+0x2a, s.rule+0x3e, s.classify, s.check35, s.check35+10,
                 s.bit1, s.bit1+4, s.bit1+0x8c, s.bit1+0x90, s.bit1+0x11a,
                 s.notify, s.notify+4, s.notify+0x10, s.gpio_read+2, 0x1010060c, s.query,
                 s.active+2, s.active+0x7e, t.s.event_a8+0x56, s.phase_store, s.ui_guard, 0x10204e3c,
                 s.phase_load, s.phase_load+6, s.phase_load+0x20)
        with ExitStack() as stack:
            stack.enter_context(code_hooks(t, dict.fromkeys(sites, self.upper_observer)))

            def gpio_write(cpu, op, address, width, value, unused):
                if cpu.reg_read(PC) == s.gpio_read+32:
                    e['pins'].append((s.gpio_read+32, address, width, value, cpu.reg_read(LR)))

            hook = t.cpu.hook_add(UC_HOOK_MEM_WRITE, gpio_write, begin=0x04282000, end=0x04282fff)
            stack.callback(t.cpu.hook_del, hook)
            for key, ranges in (
                    ('settings', [(self.mask, 4), (p.current, 4), (self.settings_base+0x18c, 1),
                                  (self.settings_base+0x35, 1)]),
                    ('state', [(self.owner_state, 14)]),
                    ('gpio', [(GPIO, 4)]),
                    ('avc_state', [(AVC_ACTIVE, 1)]),
                    ('owners', [(frame_addresses(i)[0]+12, 1) for i in range(12, 20)])):
                e[key] = stack.enter_context(watch_writes(t, ranges))
            try:
                super().inspect(variant)
            except Boundary as end:
                record = end.args[0]
                e['snapshot'] = (self.settings_base, *t.unpack(self.settings_base+0x18c, 'B'),
                                 *t.unpack(self.settings_base+0x35, 'B'))
                record['upper'] = e
                raise

    def upper_observer(self, cpu, pc, width, unused):
        t, s, p, q, e = self.t, self.sites, self.prop, self.start, self.evidence
        x, y, z, lr = registers(cpu, R0, R1, R2, LR)
        path = e['path']
        if pc == s.mask_or:
            path.append(('or', pc, x))
        elif pc == p.accumulate:
            e['reports'].append((lr-5, x))
        elif pc in (p.caller-0x40, p.caller-0x2a, p.caller-0x1c):
            path.append(('poll', pc, x, y))
        elif pc == p.publish:
            path.append(('publish', pc, word(t, x), word(t, self.mask)))
        elif pc == 0x10100640:
            if x in (4, 0x168c, 0x1b0c, 0x1b28):
                path.append(('send', lr-5, x, y, z))
        elif pc in (prop.QUEUE_APPEND, prop.QUEUE_UNPACK):
            if word(t, x) in (0x1b0c, 0x168c):
                path.append(('queue', pc, x, word(t, x), word(t, x+0x1000), word(t, x+0x800)))
        elif pc == q.parameter_receiver:
            n = word(t, y+4)
            assert x == 0x043f0000 and 0 < n <= 46
            path.append(('notify', pc, x, y, [t.unpack(y+8+8*i, '2I') for i in range(n)]))
        elif pc == s.rule:
            e['inputs'].append((pc, x, t.unpack(y, '8I')))
            count, vector = t.unpack(word(t, x+8), '2I')
            assert word(t, x) == 4 and word(t, x+16) == pc | 1 and count == 8
            e['keys'] = (vector, t.unpack(vector, '8I'))
        elif pc == s.rule+0x2a:
            e['changes'].append((pc, x))
        elif pc == s.rule+0x3e:
            e['changes'].append((pc, word(t, y), word(t, z)))
        elif pc == 0x1010060c:
            key, = t.unpack(cpu.reg_read(R5), 'H')
            if key in (4, 0x168c):
                e['flags'].append((pc, key, word(t, cpu.reg_read(SP))))
        elif pc == s.query:
            path.append(('query', pc, x, lr))
        elif pc == s.phase_store:
            e['ui'].append(('install', pc, y+12, word(t, y+12), x))
        elif pc == 0x10204e3c:
            e['ui'].append(('event', pc, x, y))
        elif pc == s.ui_guard:
            e['ui'].append(('default', pc, x))
        elif pc == s.phase_load:
            assert x == self.movie.s.phase_reply+4
            e['phase'].append((pc, x, word(t, x)))
        elif pc in (s.phase_load+6, s.phase_load+0x20):
            e['phase'].append((pc, x))
        elif pc == s.classify:
            e['decisions'].append(('slot', pc, *t.unpack(s.slots, '2B'), x+8, cpu.reg_read(R4)))
        elif pc in (s.check35, s.check35+10):
            e['decisions'].append(('condition', pc, cpu.reg_read(R10), *t.unpack(self.settings_base+0x35, 'B')))
        elif pc in (s.bit1, s.bit1+4, s.bit1+0x8c, s.bit1+0x90, s.bit1+0x11a):
            r, bits = registers(cpu, R7, R5)
            e['decisions'].append(('bits', pc, bits, r, *t.unpack(r+0x88, 'B'), *t.unpack(r+0x48, 'B'),
                                   *t.unpack(r+0x68, 'B'), word(t, r+0x1c)))
        elif pc == s.active+2:
            assert cpu.reg_read(R5) == AVC_ACTIVE
            e['guards'].append((self.subject, pc, AVC_ACTIVE, x))
            card = self.submission['card']
            pair = t.unpack(card+0x2c, '2I')
            e['at_submit'].append((self.subject, card, pair, hashes(active(t, pair))))
        elif pc in (s.active+0x7e, t.s.event_a8+0x56):
            e['guards'].append((self.subject, pc, x))
        elif pc == s.gpio_read+2:
            e['owner'].append(('read', pc, x, lr))
        elif pc == s.notify:
            e['owner'].append(('lookup', pc, x+12, word(t, x+12)))
        else:
            e['owner'].append(('notification', pc, x, z))

    def recording_request(self):
        t, p, s, e = self.t, self.prop, self.sites, self.evidence
        self.initial_properties()
        if self.trial != 'no_ui':
            # Run the entire phase-1 entry, including allocation of the
            # 32-entry notification list, not just its callback store.
            with self.switch():
                self.call(0x10204b88)
                ctx = t.cpu.reg_read(R0)
                self.call(0x10204b96, STOP, ctx, 1, stack=ORIGIN_STACK)
                desc = word(t, ctx+0x154)
                e['ui_object'] = (ctx, word(t, ctx+0xe8), desc, word(t, desc+0x88))
        for a in (p.locks, p.dimensions, 0x10100b44):
            self.call(a)
        locks = word(t, p.locks+0x2b4)
        t.native_mutex_fields.update(range(locks, locks+16, 4))
        t.native_mutex_fields.update((word(t, 0x10100f48), self.mask-12))
        # Command free-list and property bitmaps already belong to this
        # guest. Create only the remaining event, then subscribe natively.
        self.call(0x10100350, 0x10100358)
        t.put(ORIGIN_STACK-0x20, '4I', 0, 0, 0, STOP | 1)
        self.call(p.subscribe, p.subscribe+0x10, stack=ORIGIN_STACK-0x20)
        chan, receiver, keys, count = registers(t.cpu, R0, R1, R2, R3)
        assert chan == 0x04180000 and receiver == self.start.parameter_receiver | 1 and count == 46
        assert word(t, keys+45*4) == prop.KEY
        self.until(p.subscribe+0x10, STOP)
        assert t.cpu.reg_read(R0) == 0x100
        with code_hooks(t, {self.service.s.task_start: return_from_service}):
            self.call(s.settings_boot, STOP, 3)
        self.call(s.settings_boot+16, STOP, 3)
        t.native_mutex_fields.add(0xc1811cc8)
        self.call(0x10201e7e, 0x10201e9a)
        self.call(s.bitmap)
        t.native_mutex_fields.update(s.locks)
        self.call(p.bind_ops)
        table = word(t, word(t, word(t, 0x10100024)+0x3c)+0x1bc)
        for svc in (0x80030200, 0x80560100):
            self.flags.services[svc] = word(t, table+4*((svc >> 16)-0x10000))
        with boot_heap(t, self.build, e['heap']):
            if self.trial != 'no_mode':
                self.mode_request()
            self.call(p.reset, STOP, 0)
            for i, pc in enumerate(p.selectors[:3 if self.trial == 'omit' else 4]):
                if i == 0:
                    self.first_report(pc)
                else:
                    self.call(pc, pc+6)
                e['reports'][-1] += (word(t, self.mask),)
            if self.trial == 'latch':
                self.call(s.lock_mode, s.lock_mode+6, stack=ORIGIN_STACK)
            super().recording_request()
        h = word(t, word(t, prop.PROPERTY_EVENT_LITERAL))
        e['property'] = bits = [self.flags.bits(h)]
        self.call(prop.PROPERTY_TASK, 0x101002d4)
        bits.append(self.flags.bits(h))
        while bits[-1]:
            assert len(bits) < 6
            self.until(0x101002d4, 0x101002ca)
            bits.append(self.flags.bits(h))
            self.until(0x101002ca, 0x101002d4)
        high = self.movie.higher
        e['settings_task'] = (high.pending(), high.run() if high.pending() else None)

    def initial_properties(self):
        """Observe even zero-to-zero stores in the original group-copy loops."""
        t, e = self.t, self.evidence
        e['defaults'] = []
        with ExitStack() as stack:
            for key in (0, 4, 0x168c):
                group = word(t, 0x10101f94)+28*(key >> 8)
                seq = t.unpack(group+12, 'H')[0]+(key & 255)
                kind, width, cell, default = t.unpack(word(t, 0x10101be0)+16*seq, '4I')
                size, dest, source = t.unpack(group, '3I')
                assert width == 4 and dest <= cell <= dest+size-width
                assert source+(cell-dest) == default
                ensure_page(t, cell)
                writes = []
                e['defaults'].append([key, kind, default, word(t, default), cell, writes])

                def capture(cpu, op, address, n, value, unused, addr=cell, log=writes):
                    if address <= addr < address+n:
                        log.append((cpu.reg_read(PC), address, n, value))

                hook = t.cpu.hook_add(UC_HOOK_MEM_WRITE, capture, begin=cell-3, end=cell+3)
                stack.callback(t.cpu.hook_del, hook)
            self.call(0x10101eda, stack=ORIGIN_STACK)
        for row in e['defaults']:
            row.append(word(t, row[4]))

    def first_report(self, pc):
        # Compare omission of the batch getter, NOT an invented key/cached value.
        t = self.t
        self.call(pc-28, pc-4, stack=ORIGIN_STACK)
        keys, dest, n = registers(t.cpu, R0, R1, R2)
        assert n == 8
        selector = t.unpack(keys, '8I')
        with watch_writes(t, [(dest, 32)]) as writes:
            if self.trial != 'no_cache':
                self.until(pc-4, pc)
            self.until(pc, pc+10)
        self.evidence['batch'] = (pc-4, selector, dest, writes, t.unpack(dest, '8I'))

    def mode_request(self):
        t, o = self.t, self.movie.owner_dispatch
        with self.switch():
            self.call(self.sites.mode)
            self.evidence['mode'] = self.owner_queue()
            assert o.pending() == 0x8000
            select_task(t, self.wait, o.tcb)
            t.cpu.context_restore(o.context)
            # Its first-time allocations exceed the short task step budget.
            t.cpu.emu_start(self.wait.restore_wait, self.wait.parked, count=3000000)
            assert t.cpu.reg_read(PC) == self.wait.parked and t.unpack(o.tcb+43, 'B') == (2,)
            _, op, args, _ = self.flags.calls[-1]
            assert op == WAIT and args[:3] == (o.handle, 0xffff, 0x21)
            o.park(*args[:3])
            assert not self.owner_queue()

    def tasks_start(self):
        super().tasks_start()
        t, s, e = self.t, self.sites, self.evidence
        with self.switch(), source_probe(t):
            select_task(t, self.wait, ORIGIN_TCB)
            ensure_page(t, 0x04282000)  # register backing, not a physical pin value
            self.call(0x10200052, 0x1020007a, stack=ORIGIN_STACK)
            self.call(0x10200fc2, 0x10200fca, stack=ORIGIN_STACK)
            self.call(s.gpio_bind, s.gpio_bind+16, stack=ORIGIN_STACK)
            assert not word(t, GPIO)
            if self.trial != 'no_gpio':
                # Reserve the constructor's complete ZI work array before
                # its Thumb IT-block clear (crosses a page on C1.62).
                addr = word(t, 0x1043e164 if self.build == 'C1.70' else 0x1043d2a4)
                ensure_page(t, addr)
                ensure_page(t, addr+0xef)
                self.call(s.gpio_bind+32, STOP, 2, stack=ORIGIN_STACK)
                e['descriptor'] = (word(t, GPIO), *t.unpack(word(t, GPIO), '3I'))
            self.call(s.media_lock)
            t.native_mutex_fields.add(s.slots+8)
            self.call(self.start.parameter_receiver-6)
            with declared_ram(t):
                self.call(s.storage, s.storage+12)
                if self.trial != 'no_storage':
                    with watch_writes(t, [(s.objects, 8)]) as objects:
                        self.call(s.storage+0x24, s.storage+0x4a)
                    e['objects'] = objects

    def issue(self, n):
        if n == 2:
            t, s, e, m = self.t, self.sites, self.evidence, self.movie
            e['checkpoint'] = (*t.unpack(m.s.initial_state, 'B'), word(t, m.s.phase_reply+4))
            if self.trial in ('storage', 'no_storage', 'media'):
                with self.switch(), declared_ram(t):
                    select_task(t, self.wait, ORIGIN_TCB)
                    if self.trial != 'media':
                        self.call(s.query, STOP, 0, ORIGIN_STACK-0x90)
                        e['query'] = (s.query, t.cpu.reg_read(R0), *t.unpack(s.slots, '2B'))
                        raise Boundary(dict(log=self.log))
                    # Terminal diagnostic branch: never skip an unfinished
                    # probe and present its caller with an invented return.
                    self.call(s.probe, s.status, 1)
                    x, mask, shift = registers(t.cpu, R0, R1, R2)
                    assert not any(a <= x+16 <= b for a, b, _ in t.cpu.mem_regions())
                    e['blocked'] = (s.probe, s.status, x+16, mask, shift, *t.unpack(s.slots, '2B'))
                    raise Boundary(dict(log=self.log))
        super().issue(n)

    def refused_start(self, wait):
        if not self.cold:
            return super().refused_start(wait)
        t, m, e = self.t, self.movie, self.evidence
        d, high, o = m.dispatch, m.higher, m.owner_dispatch
        assert wait == (high.handle, 0xf17ff7f1, 0x21)
        e['immediate'] = dict(wait=wait, before=self.owner_queue(), posts=m.movie_posts())
        assert d.pending() == 1 and d.run() == (d.handle, 3, 0x21)
        before = self.owner_queue()
        assert o.pending() == 0x8000 and o.run() == (o.handle, 0xffff, 0x21)
        e['immediate'].update(fifo=before, callbacks=self.owner_chain, remaining=self.owner_queue(),
                              pending=(o.pending(), high.pending(), d.pending()), route=self.end_route)
        assert not m.movie_posts() and not self.avc.frames
        if self.trial != 'cold':
            raise Boundary(dict(log=self.log))

    def encode_group(self):
        if self.cold:
            # Node 5.2 emits 041B0080 even when the submitter returns early.
            # Check the slots in situ, without invoking the cyclic adapter.
            t, e = self.t, self.evidence
            assert len(self.samples) == 6 and not self.requests.requests
            assert not self.avc.frames and not any(ev['kind'] == 'dma' for ev in self.avc.events)
            e['empty'] = counts(t, self.service.encoder.queue)
            for i, item in enumerate(self.samples):
                pair = t.unpack(item['card']+0x2c, '2I')
                assert self.cards[pair] == i and self.pixels[i] == active(t, pair)
                item.update(planes=pair, bytes=hashes(self.pixels[i]))
            e['posts'] = self.movie.movie_posts()
            return
        super().encode_group()
        self.evidence['decode'] = decode_group(self.probe.units, self.pixels[0])

    def after_ack(self, wake, ack, receiver):
        t, m, o, s = self.t, self.movie, self.movie.owner_dispatch, self.sites
        result = dict(wake=wake, ack=ack['producer_ack'], route=self.end_route, before=self.owner_queue(),
                      callbacks=self.owner_chain, depth=word(t, m.u.dispatch_task+0x2c+12))
        assert receiver and o.pending() == 0x8000 and m.dispatch.pending() == 1
        with self.switch(), source_probe(t):
            select_task(t, self.wait, o.tcb)
            t.cpu.context_restore(o.context)
            t.advance(self.wait.restore_wait, self.site.owner_load)
            assert t.cpu.reg_read(R1)+0x58 == GPIO
            self.until(self.site.owner_load, s.gpio_read)
            assert t.cpu.reg_read(R0) == word(t, GPIO)
            result['load'] = (self.site.owner_load, GPIO, word(t, GPIO), s.gpio_read, t.cpu.reg_read(LR))
            if self.trial != 'no_gpio':
                assert word(t, GPIO)
                assert o.continue_until_park(s.gpio_read, thumb=True) == (o.handle, 0xffff, 0x21)
                self.bind_side_profile()
                d = m.dispatch
                select_task(t, self.wait, d.tcb)
                t.cpu.context_restore(d.context)
                result['backlog'] = calls = []

                def dispatch(cpu, pc, width, unused):
                    packet, callback = registers(cpu, R0, R1)
                    assert word(t, packet) == callback
                    calls.append((packet, callback))

                with code_hooks(t, {m.u.dispatch_call: dispatch}):
                    t.cpu.emu_start(self.wait.restore_wait, self.wait.parked, count=5000000)
                    assert t.cpu.reg_read(PC) == self.wait.parked, hex(t.cpu.reg_read(PC))
                    while t.unpack(d.tcb+43, 'B') == (1,):
                        t.advance(self.wait.parked, self.wait.parked+4)
                        t.advance(self.wait.parked+4, self.wait.parked)
                _, op, args, _ = self.flags.calls[-1]
                assert op == WAIT and args[:3] == (d.handle, 3, 0x21)
                d.park(*args[:3])
                result['remaining_depth'] = word(t, m.u.dispatch_task+0x2c+12)
                result['pending'] = (o.pending(), m.higher.pending(), m.dispatch.pending())
            else:
                assert not word(t, GPIO)  # stop before the dependent load
        result.update(remaining=self.owner_queue(), posts=m.movie_posts(), stage=t.unpack(self.base+0x12, 'BB'),
                      io=[r for r in m.timeline if r['event'] in ('open', 'write', 'close', 'flush', 'split')])
        return result
