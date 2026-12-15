"""One STOP through Nikon view packaging and the writer's actual FS boundary."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R9 as R9

import analyze_frame_producer as producer
import check_movie_mode2
from check_avc_stop_pending import SITES as AVC_STOP
from check_movie_iip_deadline import DeadlineWork, TRACE, run_stop
from check_movie_iip_phase import decode_yuv
from check_movie_worker_pixels import VIEWS
from movie_iip_model import baseline_dimensions
from movie_jpeg_consumer import BOXES, SITES, audit, probe_ncdt
from movie_mode2_upper import FlagTask, Mode2Movie
from movie_mode2_work import BACKING, NODE, SIZE, SITES as WORK
from movie_mux_worker import CYCLIC_POOL, MUX_STATE, SITES as MUX, MovieMuxWorker
from movie_worker_resources import MANAGER_STRIDE
from trace_card_avc import source_probe
from trace_card_wait import enter
from trace_iip_completion import wait_state
from trace_mipu_wait import (LR, PC, R0, R1, R2, R3, SET, code_hooks, ensure_page,
                             registers, return_from_service, word)
from trace_resource50_fill import MMIO, SITES as TRANSFER

# Two startup initializers, large-copy wrapper and dimension producer.
INIT = {'C1.62': (0x105295a8, 0x104f256a, 0x103a51f0, 0x104f4520),
        'C1.70': (0x1052d064, 0x104f5ec6, 0x103a5f1c, 0x104f7e7c)}
SCRATCH, CAPACITY, REGION = 0x84000000, 0x500000, 0x599008
CONTEXT, FREE, RETURN = 0x86000000, 0x200f0000, 0x200f1000
CHANNEL, BANK = 0xc1809464, MMIO + 0x70
ORDER = tuple(i for i, *_ in BOXES)


def digest(data):
    return sha256(data).hexdigest()


def boxes(data):
    """Parse the actual in-memory box, independent of the stores that built it."""
    assert int.from_bytes(data[:4], 'big') == len(data) and data[4:8] == b'NCDT'
    result = {}
    pos = 8
    while pos < len(data):
        size = int.from_bytes(data[pos:pos + 4], 'big')
        name = data[pos + 4:pos + 8].decode('ascii')
        assert name not in result and 8 <= size <= len(data) - pos
        result[name] = (pos + 8, data[pos + 8:pos + size])
        pos += size
    assert tuple(result) == ('NCHD', 'NCTG', 'NCTH', 'NCVW', 'NCM1', 'NCM2', 'NCDB')
    assert result['NCHD'][1].startswith(b'Nikon\0')
    return result


def prepare_movie(service, build, timeline, *, variant):
    if variant != 'original':
        t, s = service.trace, SITES[build]
        cpu = t.cpu
        mode = 1 if variant == 'format1' else 2
        with source_probe(t):
            ensure_page(t, WORK[build].record - 0x90)
            # The real OPEN copies a 0x90 argument and its pointed-to 0x33e8
            # metadata context. Provide a blank context and the format byte,
            # not a ready MOV, an FS result, dimensions or output lengths.
            cpu.mem_map(CONTEXT, 0x4000)
            arg = WORK[build].record - 0x90
            assert bytes(cpu.mem_read(arg, 0x90)) == bytes(0x90)
            t.put(arg, 'IBB', CONTEXT, 0, mode)
            t.run(s.context_seed - 12, 2, arg, stop=s.context_seed + 2)
            assert word(t, s.context_word - 4) == arg
            cpu.reg_write(R9, s.context_word - 4)
            t.advance(s.context_open - 0x22, s.context_open + 4, thumb=True)
            assert word(t, s.context_word) == s.context_ram
            assert t.unpack(s.context_word + 5, 'B') == (mode,)
    return Mode2Movie(service, build, timeline)


def setup(work, mode):
    """Restore only the inputs omitted by the already-recording checkpoint."""
    t, s, service = work.service.trace, work.j, work.service
    cpu = t.cpu
    strings, tags, _, _ = INIT[work.build]
    with source_probe(t):
        arg = work.s.record - 0x90
        t.run(strings)
        t.run(tags)

        # One free typed node as in Mode2Work, not the whole OPEN allocator.
        # Execute its prologue and the independent final allocation (type 31).
        manager = work.s.allocator + 0x31 * MANAGER_STRIDE
        for address in (manager, manager + 0x34, manager + 0x2f2c,
                        manager + 0x2f6c, FREE, RETURN, s.scratch5):
            ensure_page(t, address)
        assert word(t, work.s.registry + 4 * 0x31) == word(t, manager + 0x1c) == 0
        cpu.mem_map(SCRATCH, 0x59a000)
        t.put(work.s.registry + 4 * 0x31, 'I', SCRATCH)
        t.put(manager + 0x14, '3I', FREE, FREE, 1)
        for head in (manager + 0x20, manager + 0x2f2c):
            t.put(head, '3I', head, head, 0)
        t.put(FREE, '3I', manager + 0x14, manager + 0x14, FREE + 0x20)
        t.put(FREE + 0x20, '4I', SCRATCH, REGION, FREE + 0x40, 0x68)

        def cache(cpu, pc, width, unused):
            assert registers(cpu, R0, R1) == (SCRATCH, REGION)
            return_from_service(cpu, pc, width, unused)

        with code_hooks(t, {work.s.cache: cache}):
            t.run(s.scratch_init, 0, 0, 0, mode, stop=s.scratch_init + 0x10)
            t.advance(s.scratch_init + 0x88, s.scratch_init + 0xae, thumb=True)
        assert cpu.reg_read(R0) == 1
        assert t.unpack(s.scratch5, '5I') == (1, SCRATCH, CAPACITY, 0x31, FREE + 0x40)

        # Reuse the stock channel registration windows of trace_resource50_fill.
        irq = 0x80430200
        table = word(t, word(t, word(t, 0x10100024) + 0x3c) + 0x1bc)
        service.flags.services[irq] = word(t, table + 4 * ((irq >> 16) - 0x10000))
        ensure_page(t, MMIO)
        with code_hooks(t, {service.encoder.mutex_init: return_from_service}):
            for start, stop in ((0x1020004a, 0x102001aa), (0x1020009a, 0x102000a2),
                                (0x102015b6, 0x102015be), (0x10200fee, 0x10200ff2),
                                (0x102015fa, 0x102015fe)):
                enter(t, start, stop, producer.STACK, ())
        assert word(t, CHANNEL) and word(t, CHANNEL + 0x40) == 4
        work.timeline.append(dict(event='view resources', open_arg=arg, format_byte=mode,
                                  context=s.context_ram, allocation=FREE + 0x40,
                                  scratch=SCRATCH, capacity=CAPACITY, channel_group=word(t, CHANNEL)))


class FileTasks(MovieMuxWorker):
    """Run pending FS work, not a successful wait/close service."""

    def __init__(self, service, build, rows, variant):
        super().__init__(service, build)
        self.bound = variant not in ('original', 'unbound')
        self.rows = rows
        self.build = build
        t = service.trace
        table = word(t, 0xc1811550)
        assert word(t, table + 8) == 0
        if variant != 'original':
            # Stock list ctor and ten -1 file slots: zero RAM would match
            # a nonexistent descriptor 0. No backing file task is supplied.
            reset, sizes = {'C1.62': (0x10535df0, 0x10491938),
                            'C1.70': (0x105398ac, 0x10492808)}[build]
            with source_probe(t):
                t.run(reset, stop=reset + 0x1e)
                self.descriptors = word(t, reset + 0x3e0) + 32
                self.check_empty(t)
                if self.bound:
                    # Entry 3 of the omitted OPEN resource sizing loop calls
                    # the FS sizing API with 10. Only a bound, not ten files.
                    t.run(sizes, 3, 0, 0, 2)
                    assert t.cpu.reg_read(R0) == 0xadf800
        assert word(t, table + 8) == (10 if self.bound else 0)

    def check_empty(self, t):
        assert all(word(t, self.descriptors + i * 32) == 0xffffffff for i in range(10))

    def open(self):
        t = self.service.trace
        low, client = {'C1.62': (0x1053463e, 0x10535e90),
                       'C1.70': (0x105380fa, 0x1053994c)}[self.build]
        path = b'A:/DCIM/TEST.MOV'
        hits = []
        sites = {low: 'open path', low + 0x12: 'backend missing', client + 0x12: 'open raw',
                 self.s.fs_constructor - 0x4a6: 'open wrapper',
                 self.s.fs_constructor - 0x358: 'container creation',
                 self.s.fs_bind - 0x8e: 'open callback'}

        def capture(cpu, pc, width, unused):
            event = sites[pc]
            hits.append(event)
            r0, r1, r2 = registers(cpu, R0, R1, R2)
            if event == 'open path':
                assert bytes(cpu.mem_read(r0, len(path) + 1)) == path + b'\0'
                row = dict(address=r0, name=path.decode(), mode=r1)
            elif event == 'backend missing':
                backend = word(t, low + 0xce)
                assert word(t, backend) == r2 == 0
                row = dict(field=backend, function=r2)
            elif event in ('open raw', 'open wrapper'):
                assert r0 == (0xffffffff if event == 'open raw' else 0)
                row = dict(result=r0)
            elif event == 'open callback':
                pair = t.unpack(r1, '2I')
                assert (r0, pair) == (0x43060001, (1, 0))
                row = dict(message=r0, words=pair)
            else:
                raise AssertionError('unexpected container creation')
            self.rows.append(dict(event=event, pc=pc, **row))

        with code_hooks(t, dict.fromkeys(sites, capture)):
            result = super().open()
        assert hits == ['open path', 'backend missing', 'open raw', 'open wrapper', 'open callback'], hits
        assert word(t, self.s.config + 0x1c) == CYCLIC_POOL + 0xa0
        self.rows.append(dict(event='writer open checkpoint', name_ptr=CYCLIC_POOL + 0xa0,
                              config=self.s.config, opener=self.s.opener, fs_group=self.fs_handle,
                              bound=word(t, word(t, 0xc1811550) + 8), **result))
        return result

    def run_ready(self):
        super().run_ready()
        if self.wait['mask'] not in (0x20000, 0x80000):
            return
        t, flags = self.service.trace, self.service.flags
        mask = self.wait['mask']
        assert self.bound and wait_state(t, flags, self.fs_wait)['state'] == 1
        pattern = word(t, self.fs_wait['pattern_output'])
        assert pattern == {0x20000: 8, 0x80000: 0x20}[mask]
        table = word(t, 0xc1811550)
        slot = table + 0x3f0 + 0x88
        request = table + (0x114 if pattern == 8 else 0x14c)
        words = t.unpack(request, '5I' if pattern == 0x20 else 'I')
        assert words[0] & 0xffff == 1 and word(t, slot + 0x2c) == 0
        self.rows.append(dict(event='FS ready', bits=pattern, writer_wait=mask,
                              slot=slot, record=request, words=words, container=word(t, slot + 0x2c)))
        seen = []

        def reply(cpu, pc, width, unused):
            message, address = registers(cpu, R0, R1)
            pair = t.unpack(address, '2I')
            assert (message, pair) == ((0x43060004, (1, 0)) if pattern == 8 else (0x43060006, (1, 1)))
            seen.append(message)
            self.rows.append(dict(event='FS callback', pc=pc, caller=(cpu.reg_read(LR) & ~1) - 2,
                                  message=message, words=pair, slot_before_clear=t.unpack(slot + 0x20, '2I')))

        def lookup(cpu, pc, width, unused):
            assert pattern == 8 and cpu.reg_read(R0) == 0
            self.rows.append(dict(event='FS descriptor miss', pc=pc, descriptor=word(t, slot),
                                  lookup_result=cpu.reg_read(R0)))

        lookup_return = {'C1.62': 0x10536290, 'C1.70': 0x10539d4c}[self.build]
        hooks = {self.s.fs_bind - 0x8e: reply}
        if pattern == 8:
            hooks[lookup_return] = lookup
        with code_hooks(t, hooks):
            self.run_fs()
        assert len(seen) == 1 and wait_state(t, flags, self.wait)['bits'] == mask
        assert t.unpack(MUX_STATE + (0x58 if pattern == 8 else 0x68), '2I') == (
            1, int(pattern == 0x20))
        self.check_empty(t)
        self.rows.append(dict(event='FS reply', bits=mask, slot_after_handler=t.unpack(slot + 0x20, '2I')))
        super().run_ready()


class Consumer(DeadlineWork):
    def __init__(self, service, build, timeline, *, variant):
        super().__init__(service, build, timeline, case='dram_output', phase_y=True, chroma=True)
        self.j = SITES[build]
        self.variant = variant
        self.mode = 1 if variant == 'format1' else 2
        self.image = b''
        self.copies, self.mmio, self.accesses = [], [], []
        self.ready = False
        self.bound = variant not in ('original', 'unbound')
        if variant != 'original':
            setup(self, self.mode)

    def verify_output_bytes(self, views):
        evidence = super().verify_output_bytes(views)
        assert len(evidence) == 4
        self.pairs = tuple(views)
        self.jpeg = [bytes(self.service.trace.cpu.mem_read(a, n)) for a, n in views]
        assert [a for a, _ in views] == list(VIEWS)
        if self.variant == 'marked':
            # Only change the first luminance DQT value, after model readback.
            # No side effects on the scan, descriptor, length or callback.
            before = self.jpeg[2]
            assert before[:7] == bytes.fromhex('ffd8ffdb004300') and 0 < before[7] < 255
            after = before[:7] + bytes([before[7] + 1]) + before[8:]
            dims = baseline_dimensions(before)
            assert baseline_dimensions(after) == dims
            y0, _ = decode_yuv(before, *dims)
            y1, _ = decode_yuv(after, *dims)
            assert (y0 != y1).any()
            self.service.trace.cpu.mem_write(VIEWS[2] + 7, after[7:8])
            self.jpeg[2] = after
            self.timeline.append(dict(event='host DQT change', view=2, offset=7, old=before[7],
                                      new=after[7], before=digest(before), after=digest(after),
                                      changed_y=int((y0 != y1).sum())))
        return evidence

    def transfer(self, task):
        t, flags = self.service.trace, self.service.flags
        assert task.state()['state'] == 2 and not task.state()['bits']
        assert len(self.copies) < 4
        channel = word(t, CHANNEL + 0x30)
        irq = word(t, channel + 0xc)
        assert t.unpack(word(t, channel + 4), '9I') == tuple(range(BANK, BANK + 36, 4))
        count, src, dst, flags_in, flags_out, _, start = t.unpack(BANK, '7I')
        site = TRANSFER[self.build]
        assert self.mmio[:3] == [(site.count_store, BANK, count),
                                 (site.count_store + 8, BANK + 4, src),
                                 (site.count_store + 16, BANK + 8, dst)]
        assert self.mmio[-1] == (site.start_store, BANK + 24, 0x11109003)
        assert start == 0x11109003 and flags_in == flags_out == 0x30f00
        view = ORDER[len(self.copies)]
        assert (src, count + 1) == self.pairs[view]
        assert SCRATCH <= dst < dst + count + 1 <= SCRATCH + CAPACITY
        # Host bus, not CPU loads. Only consume a programmed and started
        # transfer; publish device status after the byte comparison.
        payload = bytes(t.cpu.mem_read(src, count + 1))
        assert payload == self.jpeg[view]
        t.cpu.mem_write(dst, payload)
        assert bytes(t.cpu.mem_read(dst, len(payload))) == payload
        self.copies.append((view, dst, len(payload)))
        t.put(BANK + 32, 'I', 8)
        command = self.mmio[:]
        first = len(flags.calls)
        t.on_irq_stack(irq & ~1)
        assert word(t, BANK + 32) == 0 and not word(t, BANK + 24) & 3
        assert [(action, args[:2]) for _, action, args, _ in flags.calls[first:]] == [
            (SET, (word(t, CHANNEL), 4))]
        assert task.pending() == 4 and task.state()['result'] == 0
        self.timeline.append(dict(event='view DMA', view=view, request=command, ack=self.mmio[len(command):],
                                  sha256=digest(payload), status=8, irq=irq & ~1, wake=4))
        self.mmio.clear()

    def mark_package(self, pc, args):
        t = self.service.trace
        index, auxiliary, addr, size = args
        assert index == 0
        self.message = args
        if self.variant == 'original':
            assert (addr, size) == (0, 0)
            return
        assert addr == SCRATCH and 0 < size <= CAPACITY
        self.image = bytes(t.cpu.mem_read(addr, size))
        parsed = boxes(self.image)
        expected = []
        for view, kind, _, _ in BOXES:
            offset, body = parsed[kind]
            if self.mode == 1 and view == 2:
                assert not body
                continue
            assert body == self.jpeg[view]
            expected.append((view, addr + offset, len(body)))
        assert self.copies == expected
        self.timeline.append(dict(event='NCDT readback', pc=pc, sha256=digest(self.image),
                                  children={k: [offset, len(body)]
                                            for k, (offset, body) in parsed.items()}))

    def run_ready(self, alarm):
        report = super().run_ready(alarm)
        self.ready = True
        return report

    def pool(self):
        t = self.service.trace
        base = self.s.allocator + 15 * MANAGER_STRIDE
        assert t.unpack(base + 0x14, '2I') == (base + 0x14,) * 2
        assert t.unpack(base + 0x20, '2I') == (NODE, NODE)
        return dict(node=NODE, owner_links=t.unpack(NODE, '2I'),
                    free_and_taken=t.unpack(base + 0x14, '6I'))

    @contextmanager
    def observe(self):
        t, service, s = self.service.trace, self.service, self.j
        mux = MUX[self.build]
        lookup = s.fs_request + 0xb2
        original = FlagTask.run

        def scheduled(task):
            result = original(task)
            while self.ready and self.variant != 'original' and result[:2] == (word(t, CHANNEL), 4):
                self.transfer(task)
                result = original(task)
            return result

        def store(cpu, act, addr, n, value, unused):
            if self.ready:
                assert n == 4
                self.mmio.append((cpu.reg_read(PC), addr, value))

        def watch(cpu, act, addr, n, value, unused):
            if self.ready:
                self.accesses.append((act, addr, n))

        callbacks = {
            s.report_submit + 10: 'save report', s.report_consumer + 20: 'load report',
            s.pack: 'pack entry', s.scratch_get + 14: 'scratch lookup',
            s.compose: 'compose', INIT[self.build][3] + 0x12: 'format load',
            INIT[self.build][2]: 'large copy', s.publish: 'publish',
            s.movie_copy: 'movie copy', s.writer_copy: 'writer copy', s.writer4: 'writer phase 4',
            mux.close_return: 'first FS return', lookup + 8: 'FS bound',
            s.fs_request - 0xc8: 'container query', s.fs_request - 0xc4: 'query result',
            s.fs_request: 'metadata request', s.fs_request + 0x12: 'metadata gate',
            s.writer4 + 0x26: 'metadata return', s.scratch_release + 0x1a: 'release request',
            s.scratch_release + 0x1e: 'release return',
            s.fs_close: 'FS worker', s.udta: 'udta', s.finalize: 'finalizer',
            s.fs_close + 0x74: 'udta result', s.fs_close + 0xc2: 'finalizer result',
            mux.close_return + 0x46: 'first FS status', s.writer4 + 0x48: 'final FS status',
        }
        seen = []
        allocation = []

        def observe(cpu, pc, width, unused):
            if not self.ready:
                return
            event = callbacks[pc]
            if event == 'release return' and seen[-1] != 'release request':
                return  # The clear-only iterations join here too.
            seen.append(event)
            r0, r1, r2, r3 = registers(cpu, R0, R1, R2, R3)
            row = dict(event=event, pc=pc)
            if event in ('save report', 'load report'):
                assert r2 == 0x24 and (r0 if event == 'save report' else r1) == s.report_ram
                assert t.unpack(r1, '9I') == (0, *(n for i in ORDER for n in self.pairs[i]))
                row.update(src=r1, dst=r0, length=r2)
                if event == 'save report':
                    self.pool_before = self.pool()
            elif event == 'pack entry':
                assert r0 == 0 and t.unpack(r1, '9I') == t.unpack(s.report_ram, '9I')
                row.update(index=r0, report=r1)
            elif event == 'scratch lookup':
                active = t.unpack(s.scratch5, 'B')[0]
                assert active == int(self.variant != 'original')
                row.update(slot=s.scratch5, active=active)
            elif event == 'compose':
                assert t.unpack(r0, '4I') == (0, SCRATCH, CAPACITY, s.context_word)
                assert [t.unpack(r0 + off, '2I') for _, _, off, _ in BOXES] == [
                    self.pairs[i] for i in ORDER]
                row.update(arguments=r0)
            elif event == 'format load':
                assert t.unpack(s.context_word + 5, 'B') == (self.mode,)
                row.update(field=s.context_word + 5, value=self.mode)
            elif event == 'large copy':
                assert (r1, r2) == self.pairs[ORDER[len(self.copies)]]
                row.update(caller=(cpu.reg_read(LR) & ~1) - 4, dst=r0, src=r1, length=r2)
            elif event == 'publish':
                self.mark_package(pc, (r0, r1, r2, r3))
                row.update(words=self.message)
                if self.image:
                    dims = t.unpack(s.ncdb_fields + 0xae, '8H')
                    assert dims == ((160, 120, 3840, 2160, 640, 360, 1920, 1080) if self.mode == 2
                                    else (160, 120, 1920, 1080, 640, 360, 0, 0)), dims
                    row.update(dimensions=dims)
            elif event in ('movie copy', 'writer copy', 'writer phase 4'):
                src = mux.queue + 0xc8 if event == 'writer phase 4' else r0
                assert t.unpack(src, '4I') == self.message
                row.update(src=src)
            elif event == 'FS bound':
                assert r0 == 1 and r1 == word(t, 0xc1811550) and r2 == (10 if self.bound else 0)
                row.update(handle=r0, table=r1, bound=r2, caller=(cpu.reg_read(LR) & ~1) - 4)
            elif event in ('container query', 'query result'):
                assert r0 == (0 if event == 'container query' else 3)
                row.update(r0=r0)
            elif event == 'metadata request':
                assert r0 == 1 and r2 == self.message[1] and t.unpack(r1, '2I') == self.message[2:]
                row.update(handle=r0, pair=r1, address=self.message[2], length=self.message[3],
                           auxiliary=r2)
            elif event == 'metadata gate':
                assert r0 == int(self.bound)
                row.update(lookup_ok=r0)
            elif event in ('first FS return', 'metadata return'):
                assert r0 == int(not self.bound)
                row.update(result=r0, state=t.unpack(MUX_STATE, 'B')[0])
            elif event == 'FS worker':
                assert self.bound
                assert t.unpack(word(t, 0xc1811550) + 0x150, '4I') == (
                    1, *self.message[2:], self.message[1])
            elif event == 'udta':
                assert (r0, r1, r2) == (0, *self.message[2:])
                row.update(context=r0, address=r1, length=r2)
            elif event == 'finalizer':
                assert r0 == 0 and r1 == self.message[1]
                row.update(context=r0, auxiliary=r1)
            elif event in ('udta result', 'finalizer result'):
                assert r0 == 3
                row.update(result=r0)
            elif event in ('first FS status', 'final FS status'):
                assert r0 == int(event == 'final FS status')
                row.update(result=r0)
            elif event == 'release request':
                assert (r0, r1) == (FREE + 0x40, 0x31)
                row.update(obj=r0, resource=r1)
            elif event == 'release return':
                assert allocation == [RETURN]
                q = self.s.allocator + 0x31 * MANAGER_STRIDE + 0x2f2c
                assert t.unpack(q, '3I') == (RETURN, RETURN, 1)
                assert word(t, RETURN + 8) == FREE + 0x40
                row.update(list=q, node=RETURN, obj=word(t, RETURN + 8))
            else:
                raise AssertionError(event)
            self.timeline.append(row)

        def heap(cpu, pc, width, unused):
            if self.ready:
                assert seen[-1] == 'release request' and not allocation
                assert registers(cpu, R0, R1) == (12, 0)
                allocation.append(RETURN)
                cpu.reg_write(R0, RETURN)
                return_from_service(cpu, pc, width, unused)

        manager = self.s.allocator + 15 * MANAGER_STRIDE
        table = word(t, 0xc1811550)
        first_error, reply_error = table + 0x498, table + 0x37c

        def status(cpu, act, addr, n, value, unused):
            if self.ready and n == 4 and addr in (first_error, reply_error):
                self.timeline.append(dict(event='FS status store', address=addr,
                                          pc=cpu.reg_read(PC), value=value))

        hooks = [t.cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=MMIO, end=MMIO + 255)]
        for addr in (first_error, reply_error):
            hooks.append(t.cpu.hook_add(UC_HOOK_MEM_WRITE, status, begin=addr, end=addr + 3))
        for lo, n, act in ((manager, MANAGER_STRIDE, UC_HOOK_MEM_WRITE),
                           (NODE, 0xc0, UC_HOOK_MEM_WRITE),
                           (BACKING, SIZE, UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE),
                           (SCRATCH, CAPACITY, UC_HOOK_MEM_READ)):
            hooks.append(t.cpu.hook_add(act, watch, begin=lo, end=lo + n - 1))
        try:
            with super().observe(), patch.object(FlagTask, 'run', scheduled), code_hooks(
                    t, {**dict.fromkeys(callbacks, observe), service.encoder.heap_alloc: heap}):
                yield
            assert not self.accesses and not self.mmio, self.accesses[:5]
            assert self.pool() == self.pool_before
            assert self.result == 1 and seen.count('finalizer result') == int(self.bound)
            if not self.bound:
                assert seen.count('FS bound') == 5 + int(bool(self.image)), seen
            assert seen.index('first FS return') < seen.index('pack entry') < seen.index('publish')
            assert seen.index('metadata request') < seen.index('metadata gate') < seen.index('metadata return')
            assert seen.count('release return') == int(bool(self.image))
            assert t.unpack(s.scratch5, '5I') == (0,) * 5
            self.timeline.append(dict(event='last observation', views=self.pool(), scratch_active=0,
                                      cpu_payload_accesses=0, writer_latch=word(t, MUX_STATE + 0x18)))
        finally:
            for hook in hooks:
                t.cpu.hook_del(hook)


def run(data, build, variant):
    instances, events = [], []

    def make(*args):
        instances.append(Consumer(*args, variant=variant))
        return instances[0]

    def files(*args):
        return FileTasks(*args, events[0], variant)

    def movie(service, build, timeline):
        events.append(timeline)
        return prepare_movie(service, build, timeline, variant=variant)

    with patch.object(producer, 'PIXELS', 0x90000000), patch.object(
            check_movie_mode2, 'Mode2Movie', movie), patch.object(
            check_movie_mode2, 'MovieMuxWorker', files):
        run_stop(data, build, work_factory=make)
    work, = instances
    return work


def avc_boundary(data, build):
    """Match the two lane-0 queue literals and the distinct task's 0x40 branch."""
    receiver = AVC_STOP[build].output_receiver
    gate, take = {'C1.62': (0x10487a5c, 0x10486de0),
                  'C1.70': (0x1048892c, 0x10487cb0)}[build]
    decode = Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm

    def instruction(pc):
        return next(decode(data[pc - producer.BASE:pc - producer.BASE + 4], pc, count=1))

    def literal(pc, offset):
        insn = instruction(pc)
        assert insn.mnemonic == 'ldr' and insn.op_str.endswith(f'[pc, #{offset:#x}]')
        pos = ((pc + 4) & ~3) + offset - producer.BASE
        return int.from_bytes(data[pos:pos + 4], 'little')

    anchor = literal(receiver + 0x50, 0x26c)
    assert instruction(receiver + 0x52).op_str == 'r7, #0xe8'
    assert instruction(receiver + 0x66).op_str == 'r1, #0'
    assert instruction(receiver + 0x6a).op_str == 'r0, r7, #0x110'
    assert instruction(receiver + 0x7a).op_str == 'r1, #0x40'
    assert instruction(gate).op_str == 'r0, r5, #0x19'
    assert instruction(gate + 0x22).op_str == f'#{take:#x}'
    assert instruction(take + 0x26).op_str == 'r1, #0'
    assert literal(take + 0x28, 0x324) == anchor + 0xe8 - 0x110
    assert instruction(take + 0x3e).op_str == 'r2, #0x3f0'
    return dict(receiver=receiver, enqueue_call=receiver + 0x6e, queue=anchor - 0x28,
                lane=0, event=0x40, test=gate, consumer=take, peek_call=take + 0x2e,
                copy_call=take + 0x42, bundle_size=0x3f0, evidence='static only')


def summarize(work):
    rows = work.timeline

    def values(name, field):
        return [r[field] for r in rows if r['event'] == name]

    assert values('higher handles', 'bits') == [0x20, 0x40, 0x80]
    assert values('avc_notice', 'notice') == [0x420c0001, 0x420c0002]
    assert values('work_callback', 'result') == values('movie ACK 0x10', 'result') == [1]
    assert values('writer_latch_write', 'value') == ([1] if work.bound else [1, 1])
    assert values('movie_error_store', 'value') == [1]
    assert values('FS ready', 'bits') == ([8, 0x20] if work.bound else [])
    assert values('FS status store', 'value') == ([1, 0, 2, 2, 2, 2, 2, 4, 1, 0, 0] if work.bound else [])
    assert values('FS descriptor miss', 'descriptor') == ([0] if work.bound else [])
    assert values('FS callback', 'words') == ([(1, 0), (1, 1)] if work.bound else [])
    assert values('writer ACK 2', 'writer_latch_after') == [int(not work.bound)]
    assert values('writer ACK 2', 'close_returns') == [[int(not work.bound)]]
    if work.bound:
        events = [r['event'] for r in rows]
        assert (events.index('first FS status') < events.index('query result')
                < events.index('FS status store') < events.index('pack entry')
                < events.index('udta result') < events.index('finalizer result')
                < events.index('final FS status') < events.index('writer_latch_write')
                < events.index('higher 0x80 poster') < events.index('movie ACK 0x10')
                < events.index('release return'))
    assert values('view DMA', 'view') == ([] if not work.image else list(ORDER[:len(work.copies)]))
    assert len(work.copies) == (0 if not work.image else (3 if work.mode == 1 else 4))
    return dict(result=work.result, upper=values('higher handles', 'bits'), publish=work.message,
                ncdt_sha256=digest(work.image) if work.image else None,
                views_copied=values('view DMA', 'view'), fs_events=values('FS ready', 'bits'),
                submit_returns=values('first FS return', 'result') + values('metadata return', 'result'),
                fs_replies=values('FS callback', 'words'), latch_stores=values('writer_latch_write', 'pc'),
                movie_error=values('movie_error_store', 'value')[0])


def timeline(rows):
    keep = {'owner STOP', 'higher handles', 'movie handles', 'avc_notice', 'work_callback',
            'report_copy', 'higher 0x80 poster', 'writer_latch_write', 'writer ACK 2', 'writer ACK 4',
            'movie ACK 0x10', 'common teardown', 'writer_latch_load', 'movie_error_store',
            'view resources', 'save report', 'load report', 'pack entry', 'scratch lookup', 'compose',
            'format load', 'large copy', 'view DMA', 'NCDT readback', 'publish', 'movie copy',
            'writer copy', 'writer phase 4', 'container query', 'query result', 'metadata request',
            'metadata gate', 'metadata return', 'first FS return', 'first FS status', 'final FS status',
            'udta', 'udta result', 'finalizer', 'finalizer result', 'release request', 'release return',
            'last observation', 'backend missing', 'writer open checkpoint'}
    return [dict(step=i, **r) for i, r in enumerate(rows)
            if r['event'] in keep or r['event'].startswith(('open ', 'FS '))]


def replay_cases(data, build):
    reference = audit(data, build)
    reference['isolated_limits'] = reference.pop('limits')
    reference['next_avc'] = avc_boundary(data, build)
    main = run(data, build, 'main')
    reference['main'] = summarize(main)
    reference['timeline'] = timeline(main.timeline)
    reference['inputs'] = dict(model='663416a2 + phase_y + chroma', profile=3,
                               metadata_initializers=INIT[build][:2], jpeg_copy_bank=BANK,
                               bus='host read/write from stock registers, status 8, stock channel ISR',
                               io='no backend, file offset or executed sample write')
    reference['reader'] = reader = probe_ncdt(data, build, main.image)
    for i, row in enumerate(reader['views']):
        payload = main.jpeg[row['view']]
        assert row['selected_index'] == i and row['sha256'] == digest(payload)
        dims = baseline_dimensions(payload)
        assert row['dimensions'] == dims
        decode_yuv(payload, *dims)
    controls = reference['controls'] = {}
    for case in ('marked', 'format1', 'unbound', 'original'):
        work = run(data, build, case)
        controls[case] = record = summarize(work)
        assert main.pairs == work.pairs
        if case == 'marked':
            change, = (r for r in work.timeline if r['event'] == 'host DQT change')
            index = boxes(main.image)['NCM2'][0] + change['offset']
            assert main.image[index] == change['old']
            assert work.image == main.image[:index] + bytes([change['new']]) + main.image[index + 1:]
            assert [i for i in ORDER if work.jpeg[i] != main.jpeg[i]] == [2]
            record.update(change=change, ncdt_offset=index, destination=SCRATCH + index)
            check = probe_ncdt(data, build, work.image)['views'][3]
            assert check['selected_box'] == 'NCM2' and check['sha256'] == change['after']
            record['readback'] = check
            continue
        assert main.jpeg == work.jpeg
        if case == 'format1':
            check = probe_ncdt(data, build, work.image)
            assert check['tag_dimensions'] == [1920, 1080, 640, 360, 0, 0]
            assert check['views'][3]['selected_box'] == 'NCVW'
            record.update(tags=check['tag_dimensions'], fallback=check['views'][3],
                          ncvw_sof=baseline_dimensions(work.jpeg[0]))
        elif case == 'unbound':
            assert work.image == main.image
            record['rejected'] = [r for r in work.timeline if r['event'] in (
                'FS bound', 'first FS return', 'metadata gate', 'metadata return', 'writer_latch_write')]
        else:
            assert work.image == b''
            record['lookup'] = next(r for r in work.timeline if r['event'] == 'scratch lookup')
    # Keep counters, lengths, flags and indices numeric. Use hex for
    # virtual addresses, callback IDs and full-width sentinel words.
    def encode(item):
        if isinstance(item, dict):
            return {k: encode(v) for k, v in item.items()}
        if isinstance(item, (list, tuple)):
            return [encode(v) for v in item]
        return hex(item) if isinstance(item, int) and item >= 0x04000000 else item

    return encode(reference)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--trace', action='store_true')
    output.add_argument('--check-trace', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    actual = replay_cases(producer.load_master(args.master, args.build), args.build)
    if args.trace:
        print(json.dumps(actual, indent=2))
        return
    if args.check_trace and actual != json.loads(TRACE.read_text())['jpeg_consumer'][args.build]:
        raise SystemExit(f'{args.build}: inspect --trace before changing the reference')
    print(f'{args.build} PASS: four NCDT JPEG views, reader, provenance, slot return and FS failure path')
    print(f'{args.build} BLOCKED: no file backend, saved AVC sample or completed MOV')


if __name__ == '__main__':
    main()
