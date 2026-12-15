"""Native higher movie task and the two mode-2 dispatch queues."""

from contextlib import contextmanager
from typing import NamedTuple

from check_movie_teardown import MovieTask, PRODUCER_STACK, PRODUCER_TCB, STOP_NOTICE
from movie_mux_worker import MUX_STATE
from movie_tail_inventory import tail_inventory
from trace_card_avc import prepare_mutex_pool, source_probe
from trace_card_wait import enter, select_task
from trace_iip_completion import parked_wait, wait_state
from trace_mipu_registration import R2
from trace_mipu_wait import (
    LR, R0, R1, SET, STOP, WAIT, code_hooks, ensure_page,
    registers, return_from_service, watch_writes, word,
)

DISPATCH_TCB, DISPATCH_STACK = 0x20080600, 0x2008a000
ORIGIN_TCB, ORIGIN_STACK = 0x20080700, 0x2008b000
OWNER_TCB, OWNER_STACK = 0x20080900, 0x2008f000
OWNER_RESOURCE = 0x200806a0


class UpperSites(NamedTuple):
    task: int
    constructor: int
    handler: int
    state: int
    post_stop: int
    emit: int
    binder_table: int
    bind: int
    receive: int
    dispatch_task: int
    dispatch_constructor: int
    dispatch_ctor_end: int
    dispatch_handler: int
    dispatch_post: int
    dispatch_call: int
    dispatch_state: int
    owner: int
    owner_stop: int
    owner_receives: int
    owner_stage6: int
    stage6_api: int
    stage6_enqueue: int
    owner_task: int
    owner_constructor: int
    owner_install: int
    owner_handler: int
    owner_lock: int
    owner_boot: tuple
    post80: int
    media_bind: int
    media_table: int
    free_message_head: int
    message_locks: int


SITES = {
    'C1.62': UpperSites(
        0xc296b570, 0x10459f2c, 0x10459c26, 0xc188a6c8, 0x1045aabc, 0x104765e2,
        0xc29721c8, 0x103242a6, 0x1031d5b0, 0xc23d7248, 0x10324112, 0x10324130,
        0x10314c9e, 0x103158d8, 0x10314cb0, 0xc18685f0, 0xc23e0090, 0x103e7ef0,
        0x103ec5a4, 0x103eb45c, 0x103252ee, 0x103d2d90, 0xc23e1230, 0x10228aca,
        0x10228af2, 0x10228a68, 0xc23e11ec, (0x10228ee6, 0x102298e0, 0xc186928c, 0xc1869324),
        0x1045aae2, 0x10484800, 0x108ada68, 0xc25362f8, 0xc186d75c),
    'C1.70': UpperSites(
        0xc296e230, 0x1045ae00, 0x1045aafa, 0xc188ab68, 0x1045b990, 0x104774b6,
        0xc2974e88, 0x10324c1a, 0x1031df24, 0xc23d9ee8, 0x10324a86, 0x10324aa4,
        0x10315612, 0x1031624c, 0x10315624, 0xc1868a70, 0xc23e2d30, 0x103e67a4,
        0x103eae80, 0x103e9d26, 0x10325c62, 0x103d3bc0, 0xc23e3ed4, 0x10228b72,
        0x10228b9a, 0x10228b10, 0xc23e3e90, (0x10228f8e, 0x10229988, 0xc186970c, 0xc18697a4),
        0x1045b9b6, 0x104856d0, 0x108b05e8, 0xc2538fa0, 0xc186dbdc),
}
UPPER_MASK = 0xf17ff7f1


class FlagTask:
    """Save/resume a stock flag task at the kernel's scheduling boundary."""

    def __init__(self, service, tcb, stack, obj, mask):
        self.service = service
        self.tcb, self.stack, self.obj, self.mask = tcb, stack, obj, mask
        trace = service.trace
        for address in (obj, tcb, stack - 1):
            ensure_page(trace, address)
        self.handle = word(trace, obj + 0x20)
        assert self.handle and service.flags.bits(self.handle) == 0
        saved, current = trace.cpu.context_save(), word(trace, service.wait.current)
        trace.put(tcb + 0x2b, 'B', 1)
        select_task(trace, service.wait, tcb)
        enter(trace, service.s.task_loop, service.wait.parked, stack, (obj,))
        self.park(self.handle, mask, 0x21)
        trace.cpu.context_restore(saved)
        select_task(trace, service.wait, current)

    def state(self):
        return wait_state(self.service.trace, self.service.flags, self.wait)

    def pending(self):
        state = self.state()
        if state['state'] == 1:
            assert state['result'] == 0
            return word(self.service.trace, self.wait['pattern_output'])
        return 0

    def park(self, handle, mask, mode):
        service, trace = self.service, self.service.trace
        self.wait = parked_wait(trace, service.flags, handle, mask, mode, task=self.tcb)
        self.context = trace.cpu.context_save()
        trace.on_irq_stack(service.wait.unlock, service.wait.lock, thumb=False)

    def run(self):
        service, trace = self.service, self.service.trace
        assert self.state()['state'] == 1
        select_task(trace, service.wait, self.tcb)
        trace.cpu.context_restore(self.context)
        return self.continue_until_park(service.wait.restore_wait)

    def continue_until_park(self, start, *, thumb=False):
        service, trace = self.service, self.service.trace
        trace.advance(start, service.wait.parked, thumb=thumb)
        while trace.unpack(self.tcb + 0x2b, 'B') == (1,):
            assert service.flags.calls[-1][1] == WAIT
            trace.advance(service.wait.parked, service.wait.parked + 4)
            trace.advance(service.wait.parked + 4, service.wait.parked)
        _, action, args, _ = service.flags.calls[-1]
        assert action == WAIT
        self.park(*args[:3])
        return args[:3]


class Mode2Movie(MovieTask):
    def __init__(self, service, build, timeline, *, mutex_capacity=16, recording_checkpoint=True):
        super().__init__(service, build)
        self.u = u = SITES[build]
        self.timeline = timeline
        trace, cpu = self.trace, self.trace.cpu
        old, current = cpu.context_save(), word(trace, service.wait.current)
        wait_lock, gate_lock = u.owner_boot[2:]
        for address in (u.state, u.task, u.binder_table, u.dispatch_task, u.dispatch_task + 0x15d4,
                        u.dispatch_state, u.owner, ORIGIN_TCB, ORIGIN_STACK - 1, u.owner_task,
                        wait_lock, gate_lock, OWNER_RESOURCE, u.message_locks):
            ensure_page(trace, address)
        prepare_mutex_pool(trace, self.flags, build, mutex_capacity, 0x2008c000)
        # Intercept only thread creation. Register the real handler/mask and
        # run the original task loop below on a model scheduler stack.
        with code_hooks(trace, {service.s.task_start: return_from_service}):
            trace.run(u.constructor)
            trace.run(u.dispatch_constructor, 0, stop=u.dispatch_ctor_end)
            trace.run(u.owner_constructor, 0)
        trace.run(u.owner_install)
        for address in u.owner_boot[:2]:
            trace.run(address)
        # Execute the media kind getter, ROM selector and table setter in
        # their original bootstrap order. No volume or IO is supplied.
        trace.run(u.media_bind, stop=u.media_bind + 12)
        assert word(trace, 0xc18105c4) == u.media_table
        # Initialize the normal command free-list, not a result or a message.
        trace.run(0x10101044)
        trace.native_mutex_fields.update((u.message_locks, u.message_locks + 4))
        with source_probe(trace):
            enter(trace, 0x1010107a, STOP, ORIGIN_STACK, ())
        assert word(trace, u.free_message_head) == u.free_message_head - 0x800
        assert trace.unpack(u.owner_task + 0x24, '2I') == (u.owner_handler | 1, 0xffff)
        trace.native_mutex_fields.update((u.owner_lock, wait_lock, gate_lock))
        # Optional resource cancellation runs the original kernel handler.
        # Its modeled owner has an absent handle, not a successful deletion.
        table = word(trace, word(trace, word(trace, 0x10100024) + 0x3c) + 0x1bc)
        self.flags.services[0x805b0100] = word(trace, table + 4 * (0x805b - 0x10000))
        trace.put(u.owner + 0x58, 'I', OWNER_RESOURCE)
        assert trace.unpack(u.task + 0x24, '2I') == (u.handler | 1, UPPER_MASK)
        assert trace.unpack(u.dispatch_task + 0x24, '2I') == (u.dispatch_handler | 1, 3)
        assert trace.unpack(u.dispatch_task + 0x2c, '5I') == (
            u.dispatch_task + 0x44, 92, 60, 0, 0)
        trace.native_mutex_fields.add(u.dispatch_task + 0x40)
        # Original ROM table literal load and stack copy, followed by its
        # stock binder calls. The failed START additionally uses channel 1.
        if not recording_checkpoint:
            ensure_page(trace, u.binder_table + 0x190 + 0x30)
        first = u.bind - 0x38
        enter(trace, first, first + 0x1a, ORIGIN_STACK - 0x80, ())
        enter(trace, u.bind - 6, u.bind + (4 if recording_checkpoint else 0xe), ORIGIN_STACK - 0x80, ())
        assert trace.unpack(u.binder_table, '3I') == (1, int(not recording_checkpoint), 0)
        assert trace.unpack(u.binder_table + 0x10, '2I') == (0xf, 0)
        assert word(trace, u.binder_table + 0x30) == u.receive | 1
        self.higher = FlagTask(service, PRODUCER_TCB, PRODUCER_STACK, u.task, UPPER_MASK)
        self.dispatch = FlagTask(service, DISPATCH_TCB, DISPATCH_STACK, u.dispatch_task, 3)
        self.owner_dispatch = FlagTask(service, OWNER_TCB, OWNER_STACK, u.owner_task, 0xffff)
        # Model only the already-recording owner and dispatcher checkpoints.
        # Subsequent phase, callback and result are produced by firmware.
        assert trace.unpack(u.state + 1, 'B') == (0,)
        if recording_checkpoint:
            trace.put(u.state + 1, '2B', 1, 2)
            trace.put(u.dispatch_state + 0x12, '2B', 3, 2)
            trace.put(u.owner + 5, '3B', 2, 0, 3)
        trace.put(ORIGIN_TCB + 0x2b, 'B', 1)
        cpu.context_restore(old)
        select_task(trace, service.wait, current)

    def log(self, name, **details):
        self.timeline.append(dict(event=name, **details))

    def observe_code(self, cpu, pc, width, unused):
        u = self.u
        return_pc = cpu.reg_read(LR) & ~1
        if pc == u.dispatch_post:
            callback, payload, length = registers(cpu, R0, R1, R2)
            self.log('dispatch enqueue', pc=pc, return_pc=return_pc, callback=callback,
                     payload=bytes(cpu.mem_read(payload, length)).hex() if payload and length else '')
        elif pc == u.dispatch_call:
            payload, callback = registers(cpu, R0, R1)
            self.log('dispatch receive', pc=pc, callback=callback,
                     payload=bytes(cpu.mem_read(payload + 8, 2)).hex())
        elif pc in (u.emit, u.receive, u.owner_receives):
            notice, argument = registers(cpu, R0, R1)
            self.log({u.emit: 'higher emit', u.receive: 'dispatcher receives notice',
                      u.owner_receives: 'owner callback'}[pc],
                     pc=pc, return_pc=return_pc, notice=notice, argument=argument)
        elif pc == u.post80:
            self.log('higher 0x80 poster', pc=pc, return_pc=return_pc,
                     higher_state=self.trace.unpack(u.state + 1, 'B')[0],
                     dispatch_stage=self.trace.unpack(u.dispatch_state + 0x12, 'B')[0])
        elif pc in (u.handler, self.s.handler):
            self.log('higher handles' if pc == u.handler else 'movie handles',
                     pc=pc, bits=cpu.reg_read(R0))
        else:
            name = {
                u.owner_stop: 'owner STOP', u.post_stop: 'higher STOP poster',
                u.owner_stage6: 'owner stage-6 handler', u.stage6_api: 'stage-6 request',
                u.stage6_enqueue: 'stage-6 work enqueue', self.s.higher_teardown: 'common teardown',
            }[pc]
            self.log(name, pc=pc, return_pc=return_pc)

    @contextmanager
    def observe(self):
        u = self.u
        markers = (u.post_stop, u.post80, u.handler, u.emit, u.receive, u.dispatch_post, u.dispatch_call,
                   u.owner_stop, u.owner_receives, u.owner_stage6, u.stage6_api, u.stage6_enqueue,
                   self.s.handler, self.s.higher_teardown)
        with source_probe(self.trace), code_hooks(self.trace, dict.fromkeys(markers, self.observe_code)), \
                watch_writes(self.trace, [(u.owner + 7, 1), (u.dispatch_state + 0x12, 1),
                                          (u.state + 1, 1), (self.s.initial_state, 1)]) as transitions:
            self.transitions = transitions
            yield

    def stop_origin(self):
        trace, service, u = self.trace, self.service, self.u
        select_task(trace, service.wait, ORIGIN_TCB)
        enter(trace, u.owner_stop, STOP, ORIGIN_STACK, (5,))
        assert trace.unpack(u.owner + 7, 'B') == (5,)
        assert self.dispatch.pending() == 1
        assert self.dispatch.run() == (self.dispatch.handle, 3, 0x21)
        assert self.higher.pending() == 0x20

    def post_phase2(self):
        assert self.higher.run() == (self.phase_reply, 2, 1)
        self.producer_wait, self.producer_context = self.higher.wait, self.higher.context

    def start_stop(self):
        self.stop_origin()
        return super().start_stop()

    def finish_stop(self, resume_from):
        service, trace = self.service, self.trace
        emitted = []

        def notice(cpu, pc, width, unused):
            emitted.append(registers(cpu, R0, R1))

        with code_hooks(trace, {self.s.notify: notice}):
            trace.advance(resume_from, service.wait.parked)
        service.park(2, self.handle, self.mask, 0x21)
        producer_ack = self.higher.state()
        assert producer_ack['bits'] == 2 and emitted == [(0, STOP_NOTICE)]
        assert self.movie_posts() == [2] and self.snapshot()['state'] == 2
        self.log('AVC STOP and movie 0x02 acknowledged',
                 movie_state=2, producer_ack=producer_ack)
        assert self.higher.run() == (self.higher.handle, UPPER_MASK, 0x21)
        assert trace.unpack(self.u.state + 1, 'B') == (2,)
        assert self.dispatch.pending() == 1
        return dict(**self.snapshot(), notices=emitted, producer_ack=producer_ack,
                    movie_posts_at_return=self.movie_posts(), upper=self.higher.state())

    def reach_work(self):
        trace = self.trace
        assert self.dispatch.pending() == 1
        assert self.dispatch.run() == (self.dispatch.handle, 3, 0x21)
        assert trace.unpack(self.u.dispatch_state + 0x12, 'B') == (5,)
        assert self.owner_dispatch.pending() == 0x8000
        assert self.owner_dispatch.run() == (self.owner_dispatch.handle, 0xffff, 0x21)
        assert trace.unpack(self.u.owner + 7, 'B') == (6,)
        assert self.dispatch.pending() == 1
        assert self.dispatch.run() == (self.dispatch.handle, 3, 0x21)
        assert self.work.task.pending() == 0x100000

    def writer_phase4(self, alarm):
        service, trace, flags = self.service, self.trace, self.flags
        mux = self.mux
        before = tail_inventory(trace, self.build, service.ring)
        assert self.higher.wait['handle'] == self.phase_reply and self.higher.wait['mask'] == 4
        assert self.snapshot()['state'] == 2
        start = len(flags.calls)
        assert service.resume_to_park(2) == (mux.reply, 2, 1)
        dispatch = self.operations(start)
        assert dispatch == [(SET, mux.handle, 2), (WAIT, mux.reply, 2)]
        self.log('movie requests writer stop', operations=dispatch,
                 writer_latch_before=word(trace, MUX_STATE + 0x18))
        writer_start = len(flags.calls)
        mux.run_ready()
        deadline = None
        if wait_state(trace, flags, service.waits[2])['state'] == 2:
            deadline = mux.tick(alarm)
            mux.run_ready()
        assert wait_state(trace, flags, service.waits[2])['bits'] & 2
        self.log('writer ACK 2', operations=self.operations(writer_start), deadline=deadline,
                 writer_latch_after=word(trace, MUX_STATE + 0x18), close_returns=mux.close_returns.copy())
        assert service.resume_to_park(2) == (self.handle, self.mask, 0x21)
        assert self.snapshot()['state'] == 3 and tail_inventory(trace, self.build, service.ring) == before
        assert self.higher.pending() == 4
        self.log('movie ACK 4', movie_state=3, ack=self.higher.state())
        return dict(inventory=before, deadline=deadline, writer_latch=word(trace, MUX_STATE + 0x18),
                    close_returns=mux.close_returns.copy())

    def finish_upper(self, alarm, result):
        service, trace, flags = self.service, self.trace, self.flags
        if wait_state(trace, flags, self.mux.wait)['state'] == 1:
            self.mux.run_ready()
        assert self.dispatch.pending() == 1
        assert self.dispatch.run() == (self.dispatch.handle, 3, 0x21)
        initial = self.higher.pending()
        assert initial == (0x40 if result else 0x80)
        self.log('upper work result route', bits=initial, result=result)
        if initial == 0x40:
            assert self.higher.run() == (self.phase_reply, 4, 1)
            self.log('higher 0x40 posted movie 0x04', movie_posts=self.movie_posts())
            phase4 = self.writer_phase4(alarm)
            assert self.higher.run() == (self.phase_reply, 8, 1)
            self.log('higher 0x40 posted movie 0x08', movie_posts=self.movie_posts())
            start = len(flags.calls)
            assert service.resume_to_park(2) == (self.mux.reply, 4, 1)
            assert self.operations(start) == [(SET, self.mux.handle, 4), (WAIT, self.mux.reply, 4)]
            self.log('movie requests writer phase 4', operations=self.operations(start))
            start = len(flags.calls)
            self.mux.run_ready()
            assert wait_state(trace, flags, service.waits[2])['bits'] & 4
            self.log('writer ACK 4', operations=self.operations(start))
            assert service.resume_to_park(2) == (self.handle, self.mask, 0x21)
            assert self.higher.pending() == 8
            self.log('movie ACK 8', movie_state=self.snapshot()['state'], ack=self.higher.state())
            assert self.higher.run() == (self.higher.handle, UPPER_MASK, 0x21)
            assert self.dispatch.pending() == 1
            assert self.dispatch.run() == (self.dispatch.handle, 3, 0x21)
            assert self.higher.pending() == 0x80

        assert trace.unpack(self.u.dispatch_state + 0x12, 'B') == (7,)
        assert self.higher.run() == (self.phase_reply, 4, 1)
        self.log('higher common teardown posted movie 0x04', movie_posts=self.movie_posts())
        if initial == 0x40:
            old = len(flags.calls)
            assert service.resume_to_park(2) == (self.handle, self.mask, 0x21)
            assert self.operations(old) == [(SET, self.phase_reply, 4),
                                            (WAIT, self.handle, self.mask)]
            self.log('movie ACK 4 in state 3, no second writer request', ack=self.higher.state())
        else:
            phase4 = self.writer_phase4(alarm)
        assert self.higher.run() == (self.phase_reply, 0x10, 1)
        assert self.movie_posts() == ([2, 4, 8, 4, 0x10] if result else [2, 4, 0x10])
        self.log('common teardown posted movie 0x10', movie_posts=self.movie_posts())
        self.producer_wait, self.producer_context = self.higher.wait, self.higher.context
        request = self.begin_teardown(tail_inventory)
        inner = self.finish_inner_teardown(tail_inventory)
        outer = self.finish_outer_teardown(tail_inventory)
        closed = self.finish_teardown(self.mux)
        self.log('movie ACK 0x10', result=closed['phase10_output'], state=self.snapshot()['state'])
        higher_idle = self.finish_upper_cleanup(closed['higher_resume'], closed['phase10_output'])
        return dict(phase4=phase4, close_requested=request, inner=inner, outer=outer,
                    closed=closed, higher_idle=higher_idle)

    def finish_upper_cleanup(self, resume_pc, phase10):
        trace, u = self.trace, self.u
        command_sender, pool_allocator = 0x10100640, 0x101010de
        commands, requests = [], []

        def capture(cpu, pc, width, unused):
            r0, lr = registers(cpu, R0, LR)
            (commands if pc == command_sender else requests).append((r0, lr & ~1))

        with code_hooks(trace, dict.fromkeys((command_sender, pool_allocator), capture)):
            assert self.higher.continue_until_park(resume_pc, thumb=True) == (
                self.higher.handle, UPPER_MASK, 0x21)
        state = trace.unpack(u.state + 1, 'B')[0]
        assert state == 0 and self.higher.state()['state'] == 2
        assert commands[0][0] == 0x2e02 and requests[0][0] == 1
        assert phase10 in (0, 1)
        expected = [0x04180101, 0x04180003] if phase10 else [
            0x04180200, 0x04180203, 0x04180202, 0x04180003]
        assert [r['notice'] for r in self.timeline if r['event'] == 'higher emit'][-len(expected):] == expected
        final = dict(higher_state=state, higher_wait=self.higher.state(), media_table=u.media_table,
                     command_sender=command_sender, commands=commands, allocator=pool_allocator,
                     allocations=requests, free_head_field=u.free_message_head,
                     free_head=word(trace, u.free_message_head), pending_dispatch=self.dispatch.pending())
        self.log('higher handler reparked', **final)
        return final
