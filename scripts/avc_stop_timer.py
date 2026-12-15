"""Original one-shot kernel timer operations for the bounded AVC STOP replay."""

from typing import NamedTuple

from unicorn.arm_const import UC_ARM_REG_R9 as SB

from trace_avc_service import TIMER_STACK
from trace_mipu_wait import LR, R0, R4, SET, SP, STOP, code_hooks, ensure_page, word


DELAY, CREATE, START, CANCEL = 0x80520100, 0x80580100, 0x805a0200, 0x805b0100
ALARM_POOL = 0x20008600
ALARM_NAME = 0x20008680


class AlarmSites(NamedTuple):
    boot_pool: tuple
    pool_state: int
    kernel_clock: int
    deadline_queue: int
    deferred_queue: int
    clock_dispatch: tuple
    acquire_lock: int
    bind: tuple
    alarm: int
    callback: int
    expiry_adapter: int
    callback_dispatch: int
    start_wrapper: int
    cancel_wrapper: int
    delay_park: int
    delay_resume: int


ALARM_SITES = {
    'C1.62': AlarmSites(
        (0x1011b8fc, 0x1011b950), 0xc18ac2cc, 0xc18aadf0, 0xc18aae08, 0xc2b44570,
        (0x10105624, 0x101056b0), 0x10104c5c,
        (0x104a323c, 0x104a3246), 0xc1d3f1c0, 0x104a3214, 0x1011cabc, 0x1011b990,
        0x103c0ba4, 0x103c0bb4, 0x1011a20c, 0x1011a254),
    'C1.70': AlarmSites(
        (0x1011b930, 0x1011b984), 0xc18aed4c, 0xc18ad870, 0xc18ad888, 0xc2b47230,
        (0x10105658, 0x101056e4), 0x10104c90,
        (0x104a410c, 0x104a4116), 0xc1d41c40, 0x104a40e4, 0x1011caf0, 0x1011b9c4,
        0x103c1940, 0x103c1950, 0x1011a240, 0x1011a288),
}


class StopAlarm:
    """Supply bootstrap RAM and clock time, not alarm API results or events."""

    def __init__(self, service, build):
        self.service = service
        self.trace, self.flags = service.trace, service.flags
        self.s = s = ALARM_SITES[build]
        trace, cpu = self.trace, self.trace.cpu
        for address in (s.pool_state, s.kernel_clock, s.deadline_queue, s.deferred_queue, s.alarm,
                        ALARM_POOL, service.wait.names + 10 * 8 + 4):
            ensure_page(trace, address)
        # One kernel alarm control block, its name table, and initial queue
        # sentinels. The original boot loop links the free alarm block.
        trace.put(s.pool_state + 8, '2I', 1, ALARM_POOL)
        trace.put(service.wait.names + 10 * 8 + 4, 'I', ALARM_NAME)
        trace.put(s.kernel_clock, '4I', 1, 0, 100, 0)
        trace.put(s.deadline_queue, '2I', s.deadline_queue, s.deadline_queue)
        for core in range(4):
            queue = s.deferred_queue + core * 12 + 4
            trace.put(queue - 4, '3I', 0, queue, queue)
        cpu.reg_write(R0, ALARM_POOL)
        cpu.reg_write(R4, s.pool_state)
        trace.advance(*s.boot_pool)
        vector = word(trace, 0x10100024)
        svc6 = word(trace, vector + 0x3c)
        table = word(trace, svc6 + 0x1bc)
        self.handlers = {selector: word(trace, table + 4 * ((selector >> 16) - 0x10000))
                         for selector in (DELAY, CREATE, START, CANCEL)}
        self.flags.services.update(self.handlers)
        # The earlier fixture stopped after inner reply-group construction.
        # Execute the following stock callback/object setup under the same kernel.
        start = len(self.flags.calls)
        trace.run(s.bind[0], stop=s.bind[1])
        [call] = self.flags.calls[start:]
        assert call[1] == CREATE
        parameter, attributes, callback = trace.unpack(call[2][0], '3I')
        assert (parameter, attributes, callback) == (s.alarm, 1, s.callback | 1)
        self.creation = dict(call=call[0], parameter=parameter, attributes=attributes, callback=callback)
        self.handle = word(trace, s.alarm)
        assert self.handle == word(trace, ALARM_POOL + 0x28) != 0
        assert trace.unpack(s.alarm, '3I') == (self.handle, s.callback | 1, 0)
        assert trace.unpack(ALARM_POOL, '4I') == (s.alarm, 1, s.callback | 1, 0)

    def deadline(self):
        return self.trace.unpack(ALARM_POOL + 0x18, 'Q')[0]

    def snapshot(self):
        s, trace = self.s, self.trace
        return dict(now=trace.unpack(s.kernel_clock + 8, 'Q')[0], armed=word(trace, ALARM_POOL + 0xc),
                    deadline=self.deadline(), entry=word(trace, s.deadline_queue), handle=self.handle)

    def set_time(self, now):
        assert now >= self.snapshot()['now']
        self.trace.put(self.s.kernel_clock + 8, 'Q', now)

    def dispatch(self, *, pause_callback=False):
        """Execute the native due-list and deferred alarm scans at modeled time."""
        trace, cpu, s = self.trace, self.trace.cpu, self.s
        visits = []

        def observe(cpu, pc, width, unused):
            visits.append((pc, cpu.reg_read(R0)))

        cpu.reg_write(R0, self.service.wait.lock)
        cpu.reg_write(SP, TIMER_STACK)
        cpu.reg_write(LR, STOP)
        trace.advance(s.acquire_lock, STOP)
        cpu.reg_write(SB, s.kernel_clock)
        if pause_callback:
            with code_hooks(trace, dict.fromkeys((s.expiry_adapter, s.callback_dispatch), observe)):
                trace.advance(s.clock_dispatch[0], s.callback)
            assert visits == [(s.expiry_adapter, ALARM_POOL), (s.callback_dispatch, ALARM_POOL)]
            assert cpu.reg_read(R0) == s.alarm and self.snapshot()['armed'] == 2
            return visits
        with code_hooks(trace, dict.fromkeys((s.expiry_adapter, s.callback_dispatch, s.callback), observe)):
            trace.advance(*s.clock_dispatch)
        trace.on_irq_stack(self.service.wait.unlock, self.service.wait.lock, thumb=False)
        if visits:
            assert visits == [(s.expiry_adapter, ALARM_POOL), (s.callback_dispatch, ALARM_POOL),
                              (s.callback, s.alarm)]
        return visits

    def resume_callback(self):
        trace, s = self.trace, self.s
        trace.advance(s.callback, s.clock_dispatch[1], thumb=True)
        trace.on_irq_stack(self.service.wait.unlock, self.service.wait.lock, thumb=False)
        assert self.snapshot()['armed'] == 0

    def dispatch_at(self, now):
        self.set_time(now)
        return self.dispatch()

    def rearm_control(self):
        """Check replacement and cancellation in the kernel queue, no codec completion."""
        s, trace, cpu, flags = self.s, self.trace, self.trace.cpu, self.flags
        assert self.snapshot()['armed'] == 0
        begin = len(flags.calls)
        inner = self.service.loops[1][1]

        def arm(duration):
            trace.run(s.start_wrapper, s.alarm, duration)
            assert cpu.reg_read(R0) == 0
            snap = self.snapshot()
            quantum = word(trace, s.kernel_clock)
            assert (snap['armed'], snap['deadline'], snap['entry']) == (
                1, snap['now'] + duration + quantum, ALARM_POOL + 0x10)
            return snap

        first = arm(3)
        self.set_time(first['now'] + 1)
        replacement = arm(7)
        assert replacement['deadline'] > first['deadline']
        assert not self.dispatch_at(first['deadline'])
        trace.run(s.cancel_wrapper, s.alarm)
        assert cpu.reg_read(R0) == 0 and self.snapshot()['armed'] == 0
        assert self.snapshot()['entry'] == s.deadline_queue
        assert not self.dispatch_at(replacement['deadline'])
        restarted = arm(3)
        assert self.dispatch_at(restarted['deadline'])
        assert self.snapshot()['armed'] == 0 and not self.dispatch()
        operations = [(action, args[0], args[1] if action != CANCEL else None)
                      for _, action, args, _ in flags.calls[begin:]]
        assert operations == [(START, self.handle, 3), (START, self.handle, 7),
                              (CANCEL, self.handle, None), (START, self.handle, 3), (SET, inner, 0x100)]
        return dict(first=first, replacement=replacement, cancelled_deadline=replacement['deadline'],
                    restarted=restarted, last=self.snapshot(), operations=operations)
