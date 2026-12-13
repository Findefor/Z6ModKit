"""One real list worker wake, including its stock result callback."""

from contextlib import contextmanager
from typing import NamedTuple

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ

from analyze_frame_input import NATIVE_ENCODER
from check_avc_stop_pending import SITES as AVC_STOP
from movie_mode2_upper import FlagTask, SITES as UPPER
from movie_tail_inventory import FIRST_RECORD
from trace_mipu_wait import (AVC, LR, PC, R0, R1, R2, RAM, SET, code_hooks, ensure_page,
                             registers, return_from_service, word)


class WorkSites(NamedTuple):
    constructor: int
    task: int
    handler: int
    pending: int
    record: int
    worker: int
    descriptor: int
    pool: int
    registry: int
    allocator: int
    lock: int
    mode: int
    config: int
    cache: int
    cache_return: int
    release: int
    cleanup: int
    result_branch: int
    compare: int


SITES = {
    'C1.62': WorkSites(0x103ce776, 0xc2377aa8, 0x103ce6d4, 0xc18648c4, 0xc23d8f50,
                      0x103ce292, 0x102b5984, 0xc235bfd0, 0xc269dfd0, 0xc1d68c2c,
                      0xc1e913ec, 0xc1887cf4, 0xc2369440, 0x1034aef8, 0x10309376,
                      0x1034b31a, 0x102cdcb2, 0x10326686, 0x103193ec),
    'C1.70': WorkSites(0x103cf5a6, 0xc237a728, 0x103cf504, 0xc1864d3c, 0xc23dbbf0,
                      0x103cf0c2, 0x102b5d38, 0xc235ec10, 0xc26a0c90, 0xc1d6b6ac,
                      0xc1e93e6c, 0xc1888174, 0xc236c080, 0x1034be1c, 0x10309bae,
                      0x1034c23e, 0x102ce066, 0x10326ffa, 0x10319d60),
}

SLOT = 0x20006400
NODE, WORK_TCB, STACK = RAM + 0xa2100, RAM + 0xa3000, RAM + 0xa6000
BACKING, SIZE = 0x56000000, 0x34c800


class Mode2Work:
    slot = SLOT
    region = SLOT + 0x70
    slot_width = 0x74
    pending_slots = 1
    list_growth = ((12, RAM + 0xa7000),)

    enabled = ()
    extra_allocations = ()
    processing_steps = ()
    source_planes = (0x50c6cc00, 0x514b5300)

    def pool_size(self):
        return 1

    def __init__(self, service, build, timeline):
        self.service, self.timeline, self.build = service, timeline, build
        self.s = s = SITES[build]
        self.u = UPPER[build]
        _, _, self.receiver, self.emitter, self.list = FIRST_RECORD[build]
        trace = service.trace
        # Model only one free resource 0x0f, not an encoded payload. Let
        # the stock allocator unlink the node and initialize all four views.
        base = s.allocator + 15 * 0x2f70
        for address in (s.task, s.pending, s.record, s.record - 0x90, s.config, s.registry,
                        s.registry + 0xb4, s.mode, s.lock + 60, 0xc18108d4, base, base + 0x2f6c, NODE):
            ensure_page(trace, address)
        region, descriptor = NODE + 0x20, NODE + 0x40
        trace.put(s.registry + 60, 'I', BACKING)
        assert word(trace, base + 0x2f6c) == 0
        trace.put(base + 0x14, '3I', NODE, NODE, 1)
        trace.put(base + 0x20, '3I', base + 0x20, base + 0x20, 0)
        trace.put(NODE, '3I', base + 0x14, base + 0x14, region)
        trace.put(region, '3I', BACKING, SIZE, descriptor)
        old = trace.cpu.context_save()
        trace.run(s.constructor, stop=service.s.task_start)
        assert registers(trace.cpu, R0, R1) == (s.task, service.s.task_loop | 1)
        assert trace.unpack(s.task + 0x24, '2I') == (s.handler | 1, 0xffffffff)
        trace.cpu.context_restore(old)
        self.task = FlagTask(service, WORK_TCB, STACK, s.task, 0xffffffff)
        self.result = self.views = None
        self.first = self.receipt = None

    @contextmanager
    def observe(self, *, allow_output=False, running_encoder=False):
        def cache(cpu, pc, width, unused):
            if cpu.reg_read(LR) & ~1 == self.s.cache_return:
                assert registers(cpu, R0, R1) == (BACKING, SIZE)
                self.timeline.append(dict(event='work_views', pc=pc, backing=BACKING, size=SIZE))
                return_from_service(cpu, pc, width, unused)

        def capture(cpu, pc, width, unused):
            trace = self.service.trace
            if pc == self.receiver:
                assert self.first is None and cpu.reg_read(R0) == 0x43040200
                self.first = bytes(cpu.mem_read(cpu.reg_read(R1), 29)).hex()
                self.timeline.append(dict(event='first_record', pc=pc, message=0x43040200,
                                          payload=self.first, pool=self.pool_counts()))
            elif self.first is not None and self.receipt is None:
                self.receipt = word(trace, word(trace, self.list) + 8)
                assert trace.unpack(self.receipt, '2I') == (1, self.slot)
                self.timeline.append(dict(event='list_inserted', pc=pc, receipt=self.receipt,
                                          fields=(1, self.slot), pool=self.pool_counts()))

        # Observe both exits from substage 3, not just the callback message.
        # The nonzero path copies metadata in a different order than work[].
        branch, compare = self.s.result_branch, self.s.compare

        def route(cpu, pc, width, unused):
            trace = self.service.trace
            r0, r1, r2 = registers(cpu, R0, R1, R2)
            target, current = trace.unpack(self.u.dispatch_state + 0x118, '2I')
            mode = trace.unpack(self.u.dispatch_state + 0x13, 'B')[0]
            assert target == 1 and mode == 2
            row = dict(pc=pc, target=target, current=current, mode=mode)
            if pc == branch:
                assert r0 == self.s.record and r2 == self.result and current == 0
                row.update(event='result_test', value=r2)
            elif pc == branch + 0x34:
                report = trace.unpack(r0, '9I')
                assert self.result == 1 and current == 1
                assert report == (0, *self.views[3], *self.views[0], *self.views[1], *self.views[2])
                row.update(event='report_copy', words=report)
            elif pc == branch + 0x52:
                assert self.result == 0 and current == target and trace.unpack(r1, 'B') == (4,)
                row.update(event='empty_advance')
            elif pc == compare:
                assert (r0, r1) == (target, current) and current >= target
                row.update(event='stage4_compare')
            else:
                assert r2 == 2 and trace.unpack(r1, '2B') == (2, 7)
                row.update(event='stage7_request')
            self.timeline.append(row)

        # Continuous coverage including the asynchronous interval between
        # client return and common teardown.
        trace = self.service.trace
        receiver = AVC_STOP[self.build].output_receiver

        def avc(cpu, pc, width, unused):
            assert pc == receiver, f'unexpected AVC take or command at {pc:#x}'
            notice, argument = registers(cpu, R0, R1)
            assert allow_output or notice != 0x420c0003
            self.timeline.append(dict(event='avc_notice', pc=pc, notice=notice, argument=argument))

        accesses = []

        def access(cpu, action, address, width, value, unused):
            assert action == UC_MEM_READ
            value = int.from_bytes(cpu.mem_read(address, width), 'little')
            row = dict(event='slot_read',
                       pc=cpu.reg_read(PC), offset=address - self.slot, width=width, value=value)
            accesses.append((address - self.slot, width))
            self.timeline.append(row)

        markers = {
            receiver: avc,
            self.s.cache: cache, self.receiver: capture, self.emitter + 4: capture,
            branch: route, branch + 0x34: route, branch + 0x52: route,
            compare: route, compare + 0x4a: route,
        }
        if not running_encoder:
            markers.update({AVC[self.build].ring_take: avc,
                            NATIVE_ENCODER[self.build].command_issue: avc})
        # The two one-generation address windows include both Y and C planes.
        source = self.source_planes[0]
        assert trace.unpack(self.slot + 0x2c, '2I') == self.source_planes
        hooks = [trace.cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, self.payload, begin=lo, end=hi - 1)
                 for lo, hi in ((source, source + 0x2000000), (BACKING, BACKING + SIZE))]
        hooks.append(trace.cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, access,
                                         begin=self.slot, end=self.slot + self.slot_width - 1))
        try:
            with code_hooks(trace, markers):
                yield
            # Initial descriptor copy, two subscriber lookups, then work and
            # cleanup. No later CPU slot access in this observation window.
            self.verify_accesses(accesses)
        finally:
            for hook in hooks:
                trace.cpu.hook_del(hook)

    def run_task(self, alarm):
        assert self.task.run() == (self.task.handle, 0xffffffff, 0x21)

    def verify_accesses(self, accesses):
        submit = [(i, 4) for i in range(0x18, 0x34, 4)]
        owner = [(0xc, 4), (0xc, 4), (0x22, 2), (0x2c, 4), (0xc, 4), (4, 4)]
        assert accesses == submit + (owner if self.first else []), accesses

    def payload(self, cpu, action, address, width, value, unused):
        raise AssertionError(f'payload access at {address:#x} from {cpu.reg_read(PC):#x}')

    def verify_views(self, views):
        assert views[0][0] == BACKING and all(length == 0 for _, length in views)

    def allocate_work_packet(self, size):
        return None

    def run_ready(self, alarm):
        service, s = self.service, self.s
        trace = service.trace
        assert self.result is None and word(trace, s.pending) == s.record
        assert word(trace, s.record) == 0
        assert [args[1] for _, op, args, _ in service.flags.calls
                if op == SET and args[0] == self.task.handle] == [0x100000]
        count = word(trace, self.list + 8)
        before = self.pool_counts()
        assert count == int(self.first is not None) and before == (self.pool_size() - count, count, self.pending_slots)
        for key in (0x2d, 0x0c):
            assert bool(word(trace, s.registry + 4 * key)) == (key in self.enabled)
        self.timeline.append(dict(event='work_ready', task=s.task, mask=0x100000,
                                  list=self.list, count=count, pending=s.record, pool=before))
        visits = []
        released, declined = [], []
        receipt = None
        nodes = iter([*self.extra_allocations, *self.list_growth] if count else [])

        def allocate(cpu, pc, width, unused):
            size = cpu.reg_read(R0)
            node = self.allocate_work_packet(size)
            if node is None:
                expected, node = next(nodes)
                assert size == expected
            assert registers(cpu, R0, R1) == (size, 0)
            ensure_page(trace, node)
            cpu.reg_write(R0, node)
            return_from_service(cpu, pc, width, unused)

        def release(cpu, pc, width, unused):
            obj = cpu.reg_read(R0)
            if pc == s.release:
                released.append(obj)
                if obj in (self.slot, self.region, receipt):
                    self.timeline.append(dict(event='heap_free_request', pc=pc, obj=obj,
                                              caller=(cpu.reg_read(LR) & ~1) - 4))
            else:
                declined.append(obj)

        def record(cpu, pc, width, unused):
            nonlocal receipt
            r0, r1, r2 = registers(cpu, R0, R1, R2)
            event = sites[pc]
            row = dict(event=event, pc=pc)
            if event == 'work_pop':
                receipt = r0
                assert r0 == self.receipt
                assert trace.unpack(r0, '2I') == (1, self.slot)
                assert word(trace, self.list + 8) == 0
                row.update(receipt=r0, fields=(1, self.slot), count=0)
            elif event == 'work_descriptor':
                assert (r0, r1) == (self.slot + 0x18, s.record)
                row.update(descriptor=r0, work=r1)
            elif event.startswith('resource_') or event == 'descriptor_return':
                if event != 'descriptor_return':
                    key = int(event.split('_')[1], 16)
                    assert bool(r0) == (key in self.enabled)
                row.update(value=r0)
            elif event == 'pool_cleanup':
                assert r0 == s.pool and self.pool_counts() == (self.pool_size(), 0, before[2])
                assert word(trace, word(trace, r0 + 0x10) + 8) == self.slot, self.pool_counts()
                row.update(pool=self.pool_counts(), slot=self.slot)
            elif event == 'pool_lookup':
                assert r0 == word(trace, self.slot + 0x2c)
                row.update(key=r0)
            elif event == 'receipt_free_call':
                assert r0 == receipt
                row.update(receipt=r0, pool=self.pool_counts())
            elif event == 'work_callback':
                assert (r0, r1, r2) == (0x041b0060, s.record, self.u.receive | 1)
                assert word(trace, s.pending) == 0
                self.result = word(trace, r1 + 0x28)
                self.views = views = [trace.unpack(word(trace, r1 + i) + 8, '2I') for i in range(8, 40, 8)]
                self.verify_views(views)
                row.update(message=r0, work=r1, receiver=r2 & ~1, result=self.result, views=views)
            visits.append(event)
            self.timeline.append(row)

        w, d = s.worker, s.descriptor
        sites = {w: 'work_service', w + 0x3a: 'work_pop', d: 'work_descriptor',
                 d + 0x36: 'resource_2d', d + 0x46: 'resource_0c', d + 0x56: 'transform',
                 d + 0x60: 'fill_views', w + 0x54: 'descriptor_return', w + 0x6a: 'pool_lookup',
                 s.cleanup: 'pool_cleanup', w + 0x82: 'receipt_free_call', w + 0x98: 'work_callback'}
        with code_hooks(trace, {**dict.fromkeys(sites, record), service.encoder.heap_alloc: allocate,
                                s.release: release, s.release + 0x3a: release}):
            self.run_task(alarm)
        assert visits == ['work_service'] + (['work_pop', 'work_descriptor', 'resource_2d',
                           'resource_0c', *self.processing_steps,
                           'descriptor_return', 'pool_lookup', 'pool_cleanup',
                           'receipt_free_call']
                           if count else []) + ['work_callback'], visits
        assert next(nodes, None) is None and released == declined
        assert [addr for addr in released if addr in (self.region, self.slot, receipt)] == (
            [self.region, self.slot, receipt] if count else [])
        assert self.pool_counts() == ((0, 0, 0) if count else before)
        assert count in (0, 1)
        if not self.processing_steps:
            assert self.result == count
        if count:
            assert self.result == next(r['value'] for r in self.timeline if r['event'] == 'descriptor_return')
        return dict(count=count, result=self.result, receipt=receipt, pool_before=before,
                    pool_after=self.pool_counts(), heap_unmatched=declined)

    def pool_counts(self):
        return tuple(word(self.service.trace, self.s.pool + offset) for offset in (0x18, 0x38, 0x78))
