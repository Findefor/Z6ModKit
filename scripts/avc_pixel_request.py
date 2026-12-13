"""Submit modeled card surfaces and schedule the original H264EV1 IRQ worker."""

from contextlib import contextmanager
from struct import pack, unpack_from
from typing import NamedTuple

from unicorn import UC_HOOK_MEM_WRITE

from analyze_frame_input import AVC_MMIO, NATIVE_ENCODER
from check_avc_output import resume_loop, resume_outer
from trace_avc_service import RAM, STOP, TIMER_STACK
from trace_card_wait import enter, select_task
from trace_iip_completion import parked_wait, wait_state
from trace_mipu_wait import (
    PC, R0, R1, SET, SP, code_hooks, ensure_page, registers, return_from_service, word,
)


class DriverSites(NamedTuple):
    irq_init: int
    irq: int
    handler: int
    irq_buffer: int


DRIVER = {
    'C1.62': DriverSites(0x1051b936, 0x1051b90c, 0x1051b8a0, 0xc1ceed68),
    'C1.70': DriverSites(0x1051f292, 0x1051f268, 0x1051f1fc, 0xc1cf17e8),
}
GEOMETRY = (1920, 1080, 1920, 1088, 0)
DRIVER_FLAG = 0xc1806fa8
DRIVER_TCB = RAM + 0xa8000
DRIVER_STACK = RAM + 0xaa000
INPUT_ARGUMENT = RAM + 0xa7000


def descriptor_bytes(y, c):
    """The synthetic inlet descriptor uses active geometry and separate allocated height."""
    w, h, pitch, storage_rows, crop = GEOMETRY
    return pack('<8H3I', 2, pitch, pitch, pitch, storage_rows, w, h, crop, 0, y, c)


class PixelRequests:
    """Drive one native service; pixel DMA and timer state belong to its device model."""

    def __init__(self, service, build):
        self.service = service
        self.t, self.flags = service.trace, service.flags
        self.s = DRIVER[build]
        self.build = build
        self.native = NATIVE_ENCODER[build]
        self.requests = []
        self.interrupts = []
        self.started = False
        self._start_irq_worker()

    def _start_irq_worker(self):
        service, t, flags, sites = self.service, self.t, self.flags, self.s
        cpu = t.cpu
        task = sites.irq_buffer - 0xac
        old, current = cpu.context_save(), word(t, service.wait.current)
        for address in (sites.irq_buffer, DRIVER_FLAG, task, DRIVER_TCB, DRIVER_STACK - 1, INPUT_ARGUMENT):
            ensure_page(t, address)
        bindings = []

        def register_irq(cpu, pc, width, unused):
            bindings.append(registers(cpu, R0, R1))
            return_from_service(cpu, pc, width, unused)

        try:
            t.run(self.native.task_init, stop=service.s.task_start)
            assert registers(cpu, R0, R1) == (task, service.s.task_loop | 1)
            assert t.unpack(task + 0x24, '2I') == (sites.handler | 1, 1)
            self.handle = word(t, task + 0x20)
            assert not flags.bits(self.handle)
            with code_hooks(t, {service.s.irq_register: register_irq}):
                t.run(sites.irq_init, stop=sites.irq_init + 0x16)
            assert bindings == [(0x6e, sites.irq | 1)]
            self.binding = bindings[0]
            t.put(DRIVER_TCB + 0x2b, 'B', 1)
            select_task(t, service.wait, DRIVER_TCB)
            enter(t, service.s.task_loop, service.wait.parked, DRIVER_STACK, (task,))
            self._park_irq_worker()
        finally:
            cpu.context_restore(old)
            select_task(t, service.wait, current)

    def _park_irq_worker(self):
        t, service = self.t, self.service
        self.wait = parked_wait(t, self.flags, self.handle, 1, 0x21, task=DRIVER_TCB)
        self.context = t.cpu.context_save()
        t.on_irq_stack(service.wait.unlock, service.wait.lock, thumb=False)

    def capture_irq(self, model):
        """Schedule the registered ISR and worker only when the model asserts IRQ."""
        if not model.irq:
            return None
        service, t, flags, sites = self.service, self.t, self.flags, self.s
        cpu = t.cpu
        old, current = cpu.context_save(), word(t, service.wait.current)
        start = len(flags.calls)
        callback = word(t, DRIVER_FLAG + 4)
        assert callback & 1
        callback &= ~1
        raw = model.status
        calls = []

        def observe(cpu, pc, width, unused):
            calls.append(cpu.reg_read(R0))

        try:
            assert wait_state(t, flags, self.wait)['state'] == 2
            enter(t, sites.irq, STOP, TIMER_STACK, ())
            assert not model.irq
            assert wait_state(t, flags, self.wait)['state'] == 1
            _, action, args, _ = flags.calls[-1]
            assert action == SET and args[:2] == (self.handle, 1)
            select_task(t, service.wait, DRIVER_TCB)
            cpu.context_restore(self.context)
            with code_hooks(t, {callback: observe}):
                t.advance(service.wait.restore_wait, service.wait.parked)
            self._park_irq_worker()
            assert calls == [raw]
        finally:
            cpu.context_restore(old)
            select_task(t, service.wait, current)
        row = dict(status=raw, isr=sites.irq, worker=sites.handler, callback=callback,
                   events=[(action, args[0], args[1]) for _, action, args, _ in flags.calls[start:]])
        self.interrupts.append(row)
        return row

    def request(self, ordinal, y, c, *, descriptor=None):
        """Send a distinct synthetic surface through submit and the registered timer."""
        assert ordinal > 0 and ordinal not in {row['ordinal'] for row in self.requests}
        t, service = self.t, self.service
        descriptor = INPUT_ARGUMENT + 16 if descriptor is None else descriptor
        packet = descriptor_bytes(y, c)
        t.cpu.mem_write(descriptor, packet)
        t.put(INPUT_ARGUMENT, '3I', descriptor, 1, 0)
        t.run(t.s.submit, INPUT_ARGUMENT)
        return self.accepted(ordinal, descriptor, packet + bytes(4))

    def accepted(self, ordinal, descriptor, payload):
        """Observe the cyclic service after a real insertion, without another submit."""
        t, service = self.t, self.service
        assert ordinal == len(self.requests) + 1 and len(payload) == 32
        y, c = t.unpack(descriptor + 20, '2I')
        assert payload == descriptor_bytes(y, c) + bytes(4)
        width, height, pitch, storage_rows, crop = GEOMETRY
        row = dict(ordinal=ordinal, descriptor=descriptor, crop=crop, planes=(y, c),
                   geometry=(width, height), pitch=pitch, storage_rows=storage_rows,
                   packet_hex=payload.hex())
        with self._register_writes() as stores:
            row.update(self._running_turn(row) if self.started else service.turn(row))
        row.update(register_writes=stores, indexed_planes=self.indexed_planes(stores))
        self.requests.append(row)
        return row

    @contextmanager
    def _register_writes(self):
        cpu, stores = self.t.cpu, []

        def observe(cpu, access, address, width, value, unused):
            assert width == 4 and cpu.reg_read(PC) == self.native.register_store
            stores.append((address - AVC_MMIO, value))

        hook = cpu.hook_add(UC_HOOK_MEM_WRITE, observe, begin=AVC_MMIO, end=AVC_MMIO + 0xfff)
        try:
            yield stores
        finally:
            cpu.hook_del(hook)

    @staticmethod
    def indexed_planes(stores):
        indexed = [(offset, value) for offset, value in stores if offset in (0x438, 0x43c)]
        assert [offset for offset, _ in indexed] == [0x438, 0x43c] * (len(indexed) // 2)
        return [(index, plane) for (_, index), (_, plane) in zip(indexed[::2], indexed[1::2])]

    def tick(self):
        """Deliver a normal cyclic service interrupt without submitting a new frame."""
        assert self.started
        with self._register_writes() as stores:
            row = self._running_turn(None)
        return dict(row, register_writes=stores, indexed_planes=self.indexed_planes(stores))

    def _running_turn(self, row):
        """The outer timer can enqueue alone or also call the inner codec service."""
        t, service = self.t, self.service
        cpu = t.cpu
        old, current = cpu.context_save(), word(t, service.wait.current)
        initial = t.unpack(service.ring + 0x258, '2I')
        outer = service.loops[0]
        inner_state = wait_state(t, self.flags, service.waits[1])
        assert inner_state['state'] == 2
        start = len(self.flags.calls)
        appended = None
        work = None
        try:
            t.put(service.timer_status, 'I', 1)
            enter(t, service.irq_handler, STOP, TIMER_STACK, ())
            with code_hooks(t, dict.fromkeys(service.encoder.ring_locks, return_from_service)):
                outer_wait = service.resume_to_park(0)
            cursor = word(t, service.ring + 0x258)
            if row is not None:
                assert cursor == (initial[0] + 1) % 30 and cursor != initial[1]
                record = bytes(cpu.mem_read(service.ring + cursor * 20, 20))
                y, c = (plane + row['crop'] for plane in row['planes'])
                assert unpack_from('<HHIHHIHH', record) == (*row['geometry'], y, row['pitch'], 0,
                                                            c, row['pitch'], 0)
                assert cursor not in service.rows
                service.rows[cursor] = (row['ordinal'], record)
                appended = (cursor, record.hex(), y, c)
            else:
                assert cursor == initial[0]
            if outer_wait == (service.reply, 0x10, 1):
                work = self.resume_inner(cyclic=True)
                assert work is not None
                if work['driver_wait'] is None:
                    with code_hooks(t, dict.fromkeys(service.encoder.ring_locks, return_from_service)):
                        resume_outer(service)
                else:
                    assert wait_state(t, self.flags, service.waits[0])['state'] == 2
            else:
                assert outer_wait == (*outer[1:3], 0x21)
                assert wait_state(t, self.flags, service.waits[1]) == inner_state
        finally:
            cpu.context_restore(old)
            select_task(t, service.wait, current)
        final = t.unpack(service.ring + 0x258, '2I')
        return dict(initial_cursors=initial, final_cursors=final, ring_append=appended,
                    dequeued=[] if work is None else work['dequeued'],
                    driver_wait=None if work is None else work['driver_wait'],
                    event_operations=[(action, args[0], args[1])
                                      for _, action, args, _ in self.flags.calls[start:]])

    def resume_inner(self, *, cyclic=False):
        """Resume native AVC handling after a ready IRQ; record any live bank refill."""
        t, service = self.t, self.service
        if wait_state(t, self.flags, service.waits[1])['state'] != 1:
            return None
        inner = service.loops[1]
        dequeued = []

        def capture(cpu, pc, width, unused):
            assert cpu.reg_read(R0) == 1
            cursor = word(t, service.ring + 0x25c)
            ordinal, record = service.rows.pop(cursor)
            assert bytes(cpu.mem_read(cpu.reg_read(SP) + 0x30, 20)) == record
            dequeued.append((cursor, ordinal, record.hex()))

        hooks = dict.fromkeys(service.encoder.ring_locks, return_from_service)
        hooks[service.encoder.ring_worker_take + 4] = capture
        start = len(self.flags.calls)
        driver_wait = None
        with self._register_writes() as stores, code_hooks(t, hooks):
            driver = (word(t, DRIVER_FLAG), 1, 1)
            next_wait = service.resume_to_park(1) if cyclic else resume_loop(service, 1, alternate=driver)
            if next_wait == driver:
                driver_wait = dict(service.waits[1], **wait_state(t, self.flags, service.waits[1]))
                assert driver_wait['state'] == 2 and driver_wait['bits'] == 0
            else:
                assert next_wait == (*inner[1:3], 0x21)
        return dict(dequeued=dequeued, register_writes=stores, indexed_planes=self.indexed_planes(stores),
                    driver_wait=driver_wait,
                    event_operations=[(action, args[0], args[1])
                                      for _, action, args, _ in self.flags.calls[start:]])

    def finish_start(self):
        """Resume the original inner/outer waits after the modeled ready IRQ."""
        s, t = self.service, self.t
        inner, outer = s.loops[1], s.loops[0]
        driver = (word(t, DRIVER_FLAG), 1, 1)
        assert s.waits[1]['handle'] == driver[0]
        with code_hooks(t, dict.fromkeys(s.encoder.ring_locks, return_from_service)):
            next_wait = s.resume_to_park(1)
            if next_wait == driver:
                return False
            assert next_wait == (*inner[1:3], 0x21)
            resume_outer(s)
        self.started = True
        return True
