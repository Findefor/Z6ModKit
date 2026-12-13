"""Timer IRQ, two registered AVC workers and the stock ring-depth gate."""

from typing import NamedTuple

from trace_card_avc import AVC_ACTIVE, ENCODER
from trace_card_wait import enter, select_task
from trace_iip_completion import parked_wait, wait_state
from trace_mipu_wait import (
    CLEAR, LR, R0, R1, R4, RAM, SET, SITES, SP, STOP, WAIT,
    code_hooks, ensure_page, registers, return_from_service, watch_writes, word,
)


class ServiceSites(NamedTuple):
    opener: int
    notifications: int
    power_devices: tuple
    outer_create: int
    outer_handler: int
    tick_callback: int
    inner_create: int
    task_start: int
    task_loop: int
    inner_handler: int
    inner_task: int
    inner_init: int
    timer_drivers: int
    irq_register: int
    timer_bind: int
    timer_table: int
    timer_startup: int
    timer_callback: int
    timer_dispatch: int
    consumer: int


SERVICE = {
    'C1.70': ServiceSites(
        0x10488bca, 0xc1f49f98, (0x103b290c, 0x103c83f0, 0x103889be),
        0x10488a42, 0x10488796, 0x1048841e, 0x10760552, 0x1035c982, 0x1035c940, 0x10760530, 0xc1d41b08,
        0x104a40f0, 0x10370810, 0x103a2922, 0x1037373c, 0xc1d50150,
        0x10553538, 0x1055355a, 0x103737ca, 0x104a46e6),
    'C1.62': ServiceSites(
        0x10487cfa, 0xc1f47518, (0x103b1bb0, 0x103c75c0, 0x10387caa),
        0x10487b72, 0x104878c6, 0x1048754e, 0x1075d9ea, 0x1035ba2e, 0x1035b9ec, 0x1075d9c8, 0xc1d3f088,
        0x104a3220, 0x10370014, 0x103a1bf6, 0x10372f40, 0xc1d4d6d0,
        0x1054f974, 0x1054f996, 0x10372fce, 0x104a3816),
}
CONTROLLER = 0xc1808d50
TCB, OUTER_STACK, INNER_STACK, TIMER_STACK = (RAM + n for n in (0x80000, 0x82000, 0x83000, 0x84000))


class EncoderService:
    def __init__(self, trace, flags, version, ring):
        self.trace, self.flags, self.ring = trace, flags, ring
        self.s = SERVICE[version]
        self.encoder, self.wait = ENCODER[version], SITES[version]
        self.tasks = (TCB, TCB + 0x100, TCB + 0x200)
        self.stack = (OUTER_STACK, INNER_STACK, TIMER_STACK + 0x1000)
        self.loops, self.waits, self.contexts = [], {}, {}
        self.rows = {}

    def prepare(self):
        trace, cpu, s = self.trace, self.trace.cpu, self.s
        for address in (TCB, OUTER_STACK - 1, INNER_STACK - 1, TIMER_STACK - 1, self.stack[2] - 1, s.inner_task,
                        s.timer_table, s.timer_table + 12 * 20, s.notifications, self.encoder.queue + 0x300):
            ensure_page(trace, address)
        context = cpu.context_save()
        current = word(trace, self.wait.current)
        self.prepare_timer()
        outer_task = self.encoder.queue - 0x2c
        for index, (constructor, task, mask, handler) in enumerate((
                (s.outer_create, outer_task, 0x1fff, s.outer_handler),
                (s.inner_create, s.inner_task, 0x603f07ff, s.inner_handler))):
            trace.run(constructor, stop=s.task_start)
            assert registers(cpu, R0, R1) == (task, s.task_loop | 1)
            assert trace.unpack(task + 0x24, '2I') == (handler | 1, mask)
            handle = word(trace, task + 0x20)
            assert self.flags.bits(handle) == 0
            self.loops.append((task, handle, mask, handler))
            trace.put(self.tasks[index] + 0x2b, 'B', 1)

        # The setup takes the inner worker's registered task object and creates
        # its separate reply group. Its state is still idle before bit 1.
        trace.run(s.inner_init, s.inner_task, stop=s.inner_init + 0x12)
        self.reply = word(trace, CONTROLLER + 0x10)
        assert word(trace, CONTROLLER + 4) == s.inner_task and self.flags.bits(self.reply) == 0
        trace.run(s.outer_create + 0x1a, stop=s.outer_create + 0x22)
        self.outer_reply = word(trace, AVC_ACTIVE + 8)
        assert self.flags.bits(self.outer_reply) == 0
        assert trace.unpack(CONTROLLER, 'B') == trace.unpack(AVC_ACTIVE, 'B') == (0,)
        for index in range(2):
            select_task(trace, self.wait, self.tasks[index])
            enter(trace, s.task_loop, self.wait.parked, self.stack[index], (self.loops[index][0],))
            self.park(index, self.loops[index][1], self.loops[index][2], 0x21)
            cpu.context_restore(context)
        select_task(trace, self.wait, current)
        # No client is subscribed to the first-record notification 43040200.
        assert trace.unpack(s.notifications, '2I') == (0, 0)
        self.registration = dict(tasks=self.loops, loop=s.task_loop, reply=self.reply,
                                 notification_43040200=(s.notifications, 0, 0))

    def prepare_timer(self):
        trace, s = self.trace, self.s
        irqs = {}

        def register_irq(cpu, pc, width, unused):
            irq, handler = registers(cpu, R0, R1)
            assert irq not in irqs
            irqs[irq] = handler
            return_from_service(cpu, pc, width, unused)

        # Device identities and register pointer tables come from the startup
        # copy. Capture each original IRQ binding at the modeled OS boundary.
        with code_hooks(trace, {s.irq_register: register_irq, self.encoder.mutex_init: return_from_service}):
            trace.run(s.timer_drivers)
            for address in s.power_devices:
                trace.run(address)
        self.power_irq = irqs[0xfa] & ~1
        self.power_handle = word(trace, 0xc1806f74)
        for address in (0x04281000, 0x04280000, 0x04287000):
            ensure_page(trace, address)
        trace.run(s.timer_bind)
        ensure_page(trace, word(trace, s.timer_startup + 0x248))
        trace.run(s.timer_startup)
        channel = trace.unpack(0xc18116a4, 'B')[0]
        device = word(trace, s.timer_table + 20 * channel)
        assert trace.unpack(device, 'H') == (0xf4 + channel,)
        timer_regs = word(trace, device + 8)
        self.timer_status = word(trace, timer_regs + 0x10)
        for address in (0x2c011000, *trace.unpack(timer_regs, '21I')):
            if address:
                ensure_page(trace, address)
        self.irq = 0xac + channel
        self.irq_handler = irqs[self.irq] & ~1
        self.device, self.channel, self.reload_register = device, channel, word(trace, timer_regs + 0x20)

    def open_session(self, driver, preset=(0, 2, 0)):
        trace, cpu = self.trace, self.trace.cpu
        old_cpu = cpu.context_save()
        current = word(trace, self.wait.current)
        outer, inner = self.loops
        config_task = self.tasks[2]
        trace.put(config_task + 0x2b, 'B', 1)
        select_task(trace, self.wait, config_task)
        # Supply the 0x80-byte configuration at the original session opener:
        # ordinary 4K/29.97 by default, all optional modes clear.
        config = TCB + 0x300
        trace.put(config + 0x66, '3B', *preset)
        calls_start = len(self.flags.calls)
        enter(trace, self.s.opener, self.wait.parked, self.stack[2], (config,))
        self.park(2, self.outer_reply, 1, 1)
        setups, driver_calls = [], []

        def observe_setup(cpu, pc, width, unused):
            state = (trace.unpack(AVC_ACTIVE, 'B')[0], trace.unpack(CONTROLLER, 'B')[0])
            setups.append((pc, (cpu.reg_read(LR) & ~1) - 4, *state))

        def observe_driver(cpu, pc, width, unused):
            driver_calls.append(pc)

        with watch_writes(trace, [(0x04287010, 4)]) as power_commands:
            assert self.resume_to_park(0) == (self.power_handle, 1, 1)
        assert len(power_commands) == 1 and power_commands[0][1:] == (0x04287010, 4, 0, 0xa1)
        before_irq = wait_state(trace, self.flags, self.waits[0])
        assert before_irq['state'] == 2 and before_irq['bits'] == 0
        assert word(trace, 0x04287010) == 0xa1 and word(trace, 0x0428700c) == 0
        assert trace.unpack(AVC_ACTIVE, 'B') == (0,) and self.flags.bits(inner[1]) == 0
        # The modeled peripheral delivers its registered IRQ after the A1
        # command. The ISR acknowledges MMIO and wakes the real kernel waiter.
        enter(trace, self.power_irq, STOP, TIMER_STACK, ())
        assert word(trace, 0x04287004) == 1
        with code_hooks(trace, {driver.driver_init: observe_driver, driver.cache_maintenance: return_from_service}):
            assert self.resume_to_park(0) == (self.reply, 1, 1)
        assert driver_calls == [driver.driver_init]
        with code_hooks(trace, {driver.setup: observe_setup}):
            assert self.resume_to_park(1) == (inner[1], inner[2], 0x21)
        assert len(setups) == 1 and setups[0][-2:] == (0, 0)
        assert trace.unpack(CONTROLLER, 'B') == (1,)
        with watch_writes(trace, [(AVC_ACTIVE, 1)]) as active_writes:
            assert self.resume_to_park(0) == (outer[1], outer[2], 0x21)
        assert active_writes == [(self.s.outer_handler + 0x24, AVC_ACTIVE, 1, 0, 1)]

        state = wait_state(trace, self.flags, self.waits[2])
        assert (state['state'], state['result']) == (1, 0)
        select_task(trace, self.wait, config_task)
        cpu.context_restore(self.contexts[2])
        trace.advance(self.wait.restore_wait, STOP)
        del self.waits[2], self.contexts[2]
        operations = [(action, args[0], args[1]) for _, action, args, _ in self.flags.calls[calls_start:]
                      if args[0] in (outer[1], inner[1], self.reply, self.outer_reply, self.power_handle)]
        assert operations == [
            (SET, outer[1], 1), (WAIT, self.outer_reply, 1),
            (CLEAR, self.power_handle, 0xfffffffe), (WAIT, self.power_handle, 1), (SET, self.power_handle, 1),
            (SET, inner[1], 1), (WAIT, self.reply, 1), (SET, self.reply, 1),
            (WAIT, inner[1], inner[2]), (CLEAR, self.reply, 0xfffffffe),
            (SET, self.outer_reply, 1), (WAIT, outer[1], outer[2]), (CLEAR, self.outer_reply, 0xfffffffe),
        ], operations
        assert all(self.flags.bits(handle) == 0 for handle in (outer[1], inner[1], self.reply, self.outer_reply))
        self.external_callback = word(trace, 0xc18116a4 + 4) & ~1
        assert self.external_callback == self.s.tick_callback
        assert word(trace, self.device + 0x10) == self.s.timer_dispatch | 1
        assert word(trace, self.s.timer_table + 20 * self.channel + 0xc) == self.s.timer_callback | 1
        assert word(trace, 0x2c011000) & (1 << self.channel)
        assert word(trace, self.reload_register) > 0
        self.registration.update(opener=self.s.opener, setup=setups[0], setup_events=operations,
                                 power_command=power_commands[0], active_store=active_writes[0],
                                 power_irq=(0xfa, self.power_irq, self.power_handle), before_power_irq=before_irq,
                                 timer_reload=(self.reload_register, word(trace, self.reload_register)),
                                 timer=(self.irq, self.irq_handler, self.timer_status, self.s.timer_dispatch,
                                        self.s.timer_callback, self.external_callback))
        cpu.context_restore(old_cpu)
        select_task(trace, self.wait, current)

    def park(self, index, handle, mask, mode):
        trace = self.trace
        self.waits[index] = parked_wait(trace, self.flags, handle, mask, mode, task=self.tasks[index])
        self.contexts[index] = trace.cpu.context_save()
        trace.on_irq_stack(self.wait.unlock, self.wait.lock, thumb=False)

    def resume_to_park(self, index):
        trace = self.trace
        state = wait_state(trace, self.flags, self.waits[index])
        assert (state['state'], state['result']) == (1, 0)
        select_task(trace, self.wait, self.tasks[index])
        trace.cpu.context_restore(self.contexts[index])
        trace.advance(self.wait.restore_wait, self.wait.parked)
        # This kernel epilogue is shared by pending and immediately satisfied
        # waits. Let a successful, non-consuming driver wait return normally.
        while trace.unpack(self.tasks[index] + 0x2b, 'B') == (1,):
            _, selector, args, _ = self.flags.calls[-1]
            assert selector == WAIT and args[:3] == (word(trace, 0xc1806fa8), 1, 1)
            assert self.flags.bits(args[0]) & 1 and word(trace, trace.cpu.reg_read(SP)) == 0
            trace.advance(self.wait.parked, self.wait.parked + 4)
            trace.advance(self.wait.parked + 4, self.wait.parked)
        _, selector, args, _ = self.flags.calls[-1]
        assert selector == WAIT
        self.park(index, *args[:3])
        return args[:3]

    def turn(self, row):
        trace, s, enc, flags = self.trace, self.s, self.encoder, self.flags
        cpu = trace.cpu
        old_cpu = cpu.context_save()
        current = word(trace, self.wait.current)
        outer, inner = self.loops
        original_write, original_read = trace.unpack(self.ring + 0x258, '2I')
        assert all(wait_state(trace, flags, wait)['state'] == 2 for wait in self.waits.values())
        assert flags.bits(outer[1]) == flags.bits(inner[1]) == flags.bits(self.reply) == 0
        calls_start = len(flags.calls)
        timer, packet, appended, depths, readers = [], [], [], [], []
        driver_wait = None

        def observe(cpu, pc, width, unused):
            sp = cpu.reg_read(SP)
            if pc in (s.timer_dispatch, s.timer_callback, self.external_callback):
                timer.append((pc, *registers(cpu, R0, R1)))
            elif pc == trace.s.adapter:
                packet.append(bytes(cpu.mem_read(sp + 0x28, 32)).hex())
            elif pc == trace.s.adapter + 0x52:
                cursor = word(trace, self.ring + 0x258)
                assert cpu.reg_read(R0) == 1 and cursor == (original_write + 1) % 30
                record = bytes(cpu.mem_read(self.ring + cursor * 20, 20))
                y, c = (int.from_bytes(record[i:i + 4], 'little') for i in (4, 12))
                assert (y, c) == tuple(plane + row['crop'] for plane in row['planes'])
                assert cursor not in self.rows
                self.rows[cursor] = (row['ordinal'], record)
                appended.append((cursor, record.hex(), y, c))
            elif pc == s.consumer:
                depths.append([((cpu.reg_read(LR) & ~1) - 4), *registers(cpu, R0, R1)])
            elif pc == enc.ring_depth_gate[1]:
                depths[-1].append(cpu.reg_read(R4))
            elif pc == enc.ring_worker_take + 4:
                assert cpu.reg_read(R0) == 1
                cursor = word(trace, self.ring + 0x25c)
                ordinal, record = self.rows.pop(cursor)
                assert bytes(cpu.mem_read(sp + 0x30, 20)) == record
                readers.append((cursor, ordinal, record.hex()))
        markers = (s.timer_dispatch, s.timer_callback, self.external_callback, trace.s.adapter,
                   trace.s.adapter + 0x52, s.consumer, enc.ring_depth_gate[1], enc.ring_worker_take + 4)
        with code_hooks(trace, {**dict.fromkeys(markers, observe),
                            **dict.fromkeys(enc.ring_locks, return_from_service)}):
            # One modeled timer expiration, independent of IIP. Deliver the
            # captured IRQ entry with the peripheral's status bit pending.
            trace.put(self.timer_status, 'I', 1)
            enter(trace, self.irq_handler, STOP, TIMER_STACK, ())
            assert self.resume_to_park(0) == (self.reply, 0x10, 1)
            inner_request = self.resume_to_park(1)
            if inner_request == (inner[1], inner[2], 0x21):
                assert self.resume_to_park(0) == (outer[1], outer[2], 0x21)
            else:
                # The driver cleared its group and issued a hardware command.
                # Preserve both parked tasks when the device has not replied.
                assert inner_request == (word(trace, 0xc1806fa8), 1, 1)
                driver_wait = dict(self.waits[1], **wait_state(trace, flags, self.waits[1]))
                assert driver_wait['bits'] == 0 and wait_state(trace, flags, self.waits[0])['state'] == 2
        assert len(appended) == 1 and packet == [row['packet_hex']]
        assert [event[0] for event in timer] == list(markers[:3]) and timer[-1][1] == 1
        # A previous three-record load can leave bank 1 occupied. Once it
        # fills, the same handler tests bank 2 at the new ring depth.
        initial_depth = (original_write - original_read + 1) % 30
        assert depths and depths[0][3] == initial_depth
        bank_calls = {1: s.consumer + 0x384, 2: s.consumer + 0x3a6}
        assert [entry[1] for entry in depths] in ([1], [1, 2], [2])
        for caller, bank, bypass, depth in depths:
            assert caller == bank_calls[bank] and bypass == 0
            assert depth == initial_depth
            if depth >= 3:
                initial_depth -= 3
        assert len(readers) == 3 * sum(entry[3] >= 3 for entry in depths)
        assert [entry[0] for entry in readers] == [
            (original_read + i) % 30 for i in range(1, len(readers) + 1)]
        operations = [(action, args[0], args[1]) for _, action, args, _ in flags.calls[calls_start:]]
        service_operations = [entry for entry in operations if entry[1] in (outer[1], inner[1], self.reply)]
        expected = [(SET, outer[1], 0x10), (SET, inner[1], 0x10), (WAIT, self.reply, 0x10)]
        if driver_wait is None:
            expected.extend([(SET, self.reply, 0x10), (WAIT, inner[1], inner[2]),
                             (CLEAR, self.reply, 0xffffffef), (WAIT, outer[1], outer[2])])
        assert service_operations == expected
        cpu.context_restore(old_cpu)
        select_task(trace, self.wait, current)
        return dict(timer=timer, queue_packet_hex=packet[0], ring_append=appended[0], driver_wait=driver_wait,
                    consumers=depths, dequeued=readers, event_operations=operations,
                    initial_cursors=(original_write, original_read), final_cursors=trace.unpack(self.ring + 0x258, '2I'))


def prepare_service(trace, flags, version, ring):
    service = EncoderService(trace, flags, version, ring)
    service.prepare()
    return service
