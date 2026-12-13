"""Bound the separate movie writer task and its native 50-unit cyclic service."""

from typing import NamedTuple

from analyze_frame_input import NATIVE_ENCODER
from trace_avc_service import RAM, STOP, TCB
from trace_card_wait import enter, select_task
from trace_iip_completion import parked_wait, wait_state
from trace_mipu_wait import (INFINITE, SET, TIMEOUT, WAIT, R0, R1, R4, code_hooks, ensure_page,
                             registers, return_from_service, word)


class MuxSites(NamedTuple):
    constructor: int
    task: int
    handler: int
    timer: int
    callback: int
    queue: int
    boot: int
    kernel_pool: int
    opener: int
    config: int
    fs_constructor: int
    fs_task: int
    fs_bind: int
    close_return: int


SITES = {
    'C1.62': MuxSites(0x104a771a, 0xc1f567c8, 0x104a7522, 0xc1f56df4, 0x104a6714,
                     0xc1f56e00, 0x1011a470, 0xc18ac2cc, 0x104a78e6, 0xc1f565f8,
                     0x104deb38, 0xc1f2ada8, 0x104a7860, 0x104a690a),
    'C1.70': MuxSites(0x104a85ea, 0xc1f59248, 0x104a83f2, 0xc1f59874, 0x104a75e4,
                     0xc1f59880, 0x1011a4a4, 0xc18aed4c, 0x104a87b6, 0xc1f59078,
                     0x104e2428, 0xc1f2d828, 0x104a8730, 0x104a77da),
}
MUX_STATE, MUX_REPLY = 0xc18117a8, 0xc18117b8
CYCLIC_POOL = RAM + 0x8700
MUX_TCB, MUX_STACK = RAM + 0x89700, RAM + 0x8c000
FS_TCB, FS_STACK = RAM + 0x89800, RAM + 0x8d000
OPEN_TCB, OPEN_STACK = RAM + 0x89900, RAM + 0x8e000


class MovieMuxWorker:
    def __init__(self, service, build):
        self.service, self.s = service, SITES[build]
        self.encoder = NATIVE_ENCODER[build]
        self.close_returns = []
        trace, cpu, s = service.trace, service.trace.cpu, self.s
        old, current = cpu.context_save(), word(trace, service.wait.current)
        for address in (s.task, s.timer, s.queue + 0x200, s.config, MUX_TCB, MUX_STACK - 1, MUX_STACK - 0x1000):
            ensure_page(trace, address)
        # One cyclic control block and names area, separate from the one-shot alarm.
        selectors = (0x80530100, 0x80550100, 0x80560100)
        vector = word(trace, 0x10100024)
        table = word(trace, word(trace, vector + 0x3c) + 0x1bc)
        for selector in selectors:
            service.flags.services[selector] = word(trace, table + 4 * ((selector >> 16) - 0x10000))
        trace.put(s.kernel_pool, '2I', 1, CYCLIC_POOL)
        trace.put(service.wait.names + 9 * 8 + 4, 'I', CYCLIC_POOL + 0x80)
        cpu.reg_write(R0, CYCLIC_POOL)
        cpu.reg_write(R4, s.kernel_pool)
        trace.advance(s.boot, s.boot + 0x58)
        trace.run(s.constructor, stop=service.s.task_start)
        assert registers(cpu, R0, R1) == (s.task, service.s.task_loop | 1)
        assert trace.unpack(s.task + 0x24, '2I') == (s.handler | 1, 0x7f7f)
        self.handle = word(trace, s.task + 0x20)
        enc = service.encoder
        allocs = iter(range(RAM + 0x90000, RAM + 0x95000, 0x1000))

        def allocate(cpu, pc, width, unused):
            assert registers(cpu, R0, R1) == (20 * 12, 0)
            address = next(allocs)
            ensure_page(trace, address)
            cpu.reg_write(R0, address)
            return_from_service(cpu, pc, width, unused)

        for delta in range(0, 0xe000, 0x1000):
            ensure_page(trace, enc.queue_storage + delta)
        with code_hooks(trace, {enc.heap_alloc: allocate, enc.mutex_init: return_from_service}):
            trace.advance(s.constructor + 0x18, STOP, thumb=True)
        self.reply = word(trace, MUX_REPLY)
        assert word(trace, s.timer) == word(trace, CYCLIC_POOL + 0x30) != 0
        assert trace.unpack(s.timer + 4, '2I') == (s.callback | 1, 50)
        assert trace.unpack(s.queue, '3I') == (3, 20, 0x3f8)
        assert trace.unpack(s.queue + 0x24, '3I') == (2, 20, 0x70)
        for queue in (s.queue, s.queue + 0x24):
            trace.run(enc.reset_queue, queue)
        trace.put(MUX_TCB + 0x2b, 'B', 1)
        select_task(trace, service.wait, MUX_TCB)
        enter(trace, service.s.task_loop, service.wait.parked, MUX_STACK, (s.task,))
        self.park()
        cpu.context_restore(old)
        select_task(trace, service.wait, current)
        for address in (s.fs_task, s.fs_task + 0xa00, FS_STACK - 1, OPEN_STACK - 1):
            ensure_page(trace, address)
        trace.run(s.fs_constructor, stop=service.s.task_start)
        with code_hooks(trace, {enc.mutex_init: return_from_service}):
            trace.advance(s.fs_constructor + 0x16, STOP, thumb=True)
        trace.run(s.fs_constructor + 0x2e)
        trace.run(s.fs_bind, stop=s.fs_bind + 0x0c)
        self.fs_handle = word(trace, s.fs_task + 0x20)
        trace.put(FS_TCB + 0x2b, 'B', 1)
        select_task(trace, service.wait, FS_TCB)
        enter(trace, service.s.task_loop, service.wait.parked, FS_STACK, (s.fs_task,))
        self.park_fs()
        cpu.context_restore(old)
        select_task(trace, service.wait, current)

    def park(self):
        service, trace = self.service, self.service.trace
        _, action, args, timeout = service.flags.calls[-1]
        handle, mask, mode, pattern = args
        assert (action, timeout) == (WAIT, INFINITE)
        group = service.flags.object(handle)
        result = word(trace, MUX_TCB + 0x40)
        # The opener and the worker may wait on distinct masks on the same group.
        nodes = set()
        node = word(trace, group)
        while node != group:
            assert node not in nodes
            nodes.add(node)
            node = word(trace, node)
        assert MUX_TCB in nodes and word(trace, result) == TIMEOUT
        assert trace.unpack(MUX_TCB + 0x2b, 'B') == (2,)
        self.wait = dict(task=MUX_TCB, group=group, handle=handle, mask=mask, mode=mode,
                         result_word=result, pattern_output=pattern)
        self.context = trace.cpu.context_save()
        trace.on_irq_stack(service.wait.unlock, service.wait.lock, thumb=False)

    def run_ready(self):
        service, trace = self.service, self.service.trace
        assert wait_state(trace, service.flags, self.wait)['state'] == 1
        select_task(trace, service.wait, MUX_TCB)
        trace.cpu.context_restore(self.context)
        def capture_close(cpu, pc, width, unused):
            self.close_returns.append(cpu.reg_read(R0))

        with code_hooks(trace, {self.encoder.cache_maintenance: return_from_service,
                                self.s.close_return: capture_close}):
            trace.advance(service.wait.restore_wait, service.wait.parked)
            # If a second task post was latched while the first was ready, an
            # immediately satisfied wait uses the same kernel epilogue.
            while trace.unpack(MUX_TCB + 0x2b, 'B') == (1,):
                assert service.flags.calls[-1][1] == WAIT
                trace.advance(service.wait.parked, service.wait.parked + 4)
                trace.advance(service.wait.parked + 4, service.wait.parked)
        self.park()

    def close_status(self):
        """Report the writer outcome separately from the reply that unblocks the movie task."""
        trace = self.service.trace
        state = trace.unpack(MUX_STATE, 'B')[0]
        latch = word(trace, MUX_STATE + 0x18)
        assert self.close_returns == [1] and state == 2 and latch == 1
        return dict(close_return=self.close_returns[0], writer_state=state, error_latch=latch)

    def park_fs(self):
        service, trace = self.service, self.service.trace
        self.fs_wait = parked_wait(trace, service.flags, self.fs_handle, 0xff003f, 0x21, task=FS_TCB)
        self.fs_context = trace.cpu.context_save()
        trace.on_irq_stack(service.wait.unlock, service.wait.lock, thumb=False)

    def run_fs(self):
        service, trace = self.service, self.service.trace
        assert wait_state(trace, service.flags, self.fs_wait)['state'] == 1
        select_task(trace, service.wait, FS_TCB)
        trace.cpu.context_restore(self.fs_context)
        trace.advance(service.wait.restore_wait, service.wait.parked)
        self.park_fs()

    def open(self):
        """Open from the stock task/client entries before STOP, not from an idle ACK."""
        service, s = self.service, self.s
        trace, cpu = service.trace, service.trace.cpu
        old, current = cpu.context_save(), word(trace, service.wait.current)
        # Same modeled 4K session preset as the AVC opener; provide a filename
        # pointer in guest RAM, not an actual host file or a successful close.
        cpu.mem_write(s.config, bytes(cpu.mem_read(TCB + 0x300, 0x80)))
        name = CYCLIC_POOL + 0xa0
        cpu.mem_write(name, b'A:/DCIM/TEST.MOV\0')
        trace.put(s.config + 0x1c, 'I', name)
        trace.put(OPEN_TCB + 0x2b, 'B', 1)
        select_task(trace, service.wait, OPEN_TCB)
        enter(trace, s.opener, service.wait.parked, OPEN_STACK, (s.config,))
        open_wait = parked_wait(trace, service.flags, self.reply, 1, 1, task=OPEN_TCB)
        context = cpu.context_save()
        trace.on_irq_stack(service.wait.unlock, service.wait.lock, thumb=False)
        self.run_ready()
        assert self.wait['handle'] == self.reply and self.wait['mask'] == 0x10000
        self.run_fs()
        assert wait_state(trace, service.flags, self.wait)['bits'] == 0x10000
        self.run_ready()
        assert trace.unpack(MUX_STATE, '2B') == (1, 0)
        assert trace.unpack(MUX_STATE + 0x50, '2I') == (1, 0)
        assert wait_state(trace, service.flags, open_wait)['state'] == 1
        select_task(trace, service.wait, OPEN_TCB)
        cpu.context_restore(context)
        trace.advance(service.wait.restore_wait, STOP)
        assert service.flags.bits(self.reply) == 0 and word(trace, CYCLIC_POOL + 0xc) == 1
        cpu.context_restore(old)
        select_task(trace, service.wait, current)
        return dict(open_result=(1, 0), state=1, timer=word(trace, s.timer),
                    task=self.handle, reply=self.reply, callback=s.callback)

    def tick(self, alarm):
        trace, service = self.service.trace, self.service
        # Advance to the actual armed cyclic deadline, not a direct flag post.
        assert word(trace, CYCLIC_POOL + 0xc) & 1
        deadline = trace.unpack(CYCLIC_POOL + 0x20, 'Q')[0]
        assert deadline >= alarm.snapshot()['now']
        before = len(service.flags.calls)
        assert not alarm.dispatch_at(deadline)  # No one-shot AVC alarm due.
        posts = [(sel, args[0], args[1]) for _, sel, args, _ in service.flags.calls[before:]]
        assert posts == [(SET, self.handle, 0x100)]
        return deadline
