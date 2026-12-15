"""Follow the registered movie task across its stock AVC STOP client."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from typing import NamedTuple

from trace_card_wait import enter, select_task
from trace_iip_completion import parked_wait, wait_state
from trace_mipu_registration import R2, R3, format_hex
from trace_mipu_wait import (
    CLEAR, LR, R0, R1, SET, SP, STOP, WAIT, code_hooks, ensure_page, registers, return_from_service, word,
)


class MovieSites(NamedTuple):
    task: int
    constructor: int
    handler: int
    initial_state: int
    stop_store: int
    notify: int
    notice_table: int
    phase_reply: int
    phase_init: int
    phase_receiver: int
    register: int
    higher_stop: int
    upper_cyclic_ref: int
    upper_cyclic_return: int
    higher_teardown: int
    phase4_call: int
    phase10_call: int
    higher_options: tuple
    clear_areas: int


SITES = {
    'C1.62': MovieSites(0xc1f565c8, 0x10488390, 0x104881ca, 0xc1811798, 0x10488208,
                       0x1057b32a, 0xc1f46d20, 0xc188a72c, 0x10491618, 0x10491620,
                       0x104916c8, 0x1045b61a, 0xc296b59c, 0x1045b632, 0x10459454, 0x10459462, 0x104594a6,
                       (0xc296ba90, 0xc296baa8, 0xc2971fa0, 0xc188a700), 0x104a3644),
    'C1.70': MovieSites(0xc1f59048, 0x10489260, 0x1048909a, 0xc1811798, 0x104890d8,
                       0x10580b0a, 0xc1f497a0, 0xc188abcc, 0x104924e8, 0x104924f0,
                       0x10492598, 0x1045c4ee, 0xc296e25c, 0x1045c506, 0x1045a328, 0x1045a336, 0x1045a37a,
                       (0xc296e750, 0xc296e768, 0xc2974c60, 0xc188aba0), 0x104a4514),
}
MOVIE_MASK = 0x771f
STOP_NOTICE = 0x43040101
PRODUCER_TCB = 0x20080400
PRODUCER_STACK = 0x20086800


class MovieTask:
    lower_checkpoint = True

    def __init__(self, service, build):
        self.build = build
        self.s = s = SITES[build]
        self.service = service
        self.trace, self.flags = service.trace, service.flags
        trace, cpu = self.trace, self.trace.cpu
        initial_cpu = cpu.context_save()
        initial_task = word(trace, service.wait.current)
        self.tcb = service.tasks[2]
        self.mask = MOVIE_MASK
        for address in (s.task, s.initial_state, s.notice_table, s.phase_reply, PRODUCER_TCB, PRODUCER_STACK - 1):
            ensure_page(trace, address)
        self.prepare_output_queue()
        trace.run(s.constructor, stop=service.s.task_start)
        assert registers(cpu, R0, R1) == (s.task, service.s.task_loop | 1)
        assert trace.unpack(s.task + 0x24, '2I') == (s.handler | 1, self.mask)
        self.handle = word(trace, s.task + 0x20)
        avc_handles = {service.reply, service.outer_reply, *(loop[1] for loop in service.loops)}
        assert self.handle not in avc_handles
        assert self.flags.bits(self.handle) == 0
        trace.run(s.phase_init)
        self.phase_reply = word(trace, s.phase_reply)
        assert self.phase_reply not in avc_handles | {self.handle}
        trace.run(s.register, 0)
        for index in range(11):
            assert trace.unpack(s.notice_table + 8 * index, '2I') == (
                0x43040100 + index, s.phase_receiver | 1)
        # The lower AVC session is natively opened by the caller fixture.
        # Supply the already-recording checkpoint for movie and its upstream
        # phase client (normally set after the distinct OPEN reply).
        assert trace.unpack(s.initial_state, 'B') == (0,)
        assert word(trace, s.phase_reply + 4) == 0
        if self.lower_checkpoint:
            trace.put(s.initial_state, 'B', 1)
            trace.put(s.phase_reply + 4, 'I', 1)
        trace.put(PRODUCER_TCB + 0x2b, 'B', 1)
        select_task(trace, service.wait, self.tcb)
        enter(trace, service.s.task_loop, service.wait.parked, service.stack[2], (s.task,))
        service.park(2, self.handle, self.mask, 0x21)
        assert wait_state(trace, self.flags, service.waits[2])['state'] == 2
        self.started_at = len(self.flags.calls)
        cpu.context_restore(initial_cpu)
        select_task(trace, service.wait, initial_task)

    def prepare_output_queue(self):
        service, trace = self.service, self.trace
        encoder = service.encoder
        output = encoder.queue + 0x24
        prepare = encoder.create_queue[1]
        # Execute the second AVC queue constructor after the first queue,
        # whose regular probe deliberately stops at this suffix.
        trace.run(prepare, stop=prepare + 0xa)
        args = registers(trace.cpu, R0, R1, R2, R3)
        assert args == (output + 0x28, 2, 20, 0x3f0)
        for page in range(encoder.queue_storage & ~0xfff, encoder.queue_storage + 0xe000, 0x1000):
            ensure_page(trace, page)
        heap = PRODUCER_STACK + 0x1000
        ensure_page(trace, heap)
        blocks = iter((heap, heap + 0x100))

        def allocate(cpu, pc, width, unused):
            assert registers(cpu, R0, R1) == (20 * 12, 0)
            cpu.reg_write(R0, next(blocks))
            return_from_service(cpu, pc, width, unused)

        # The surrounding original pop was outside the slice's entry;
        # start at its tail with the observed four argument registers.
        with code_hooks(trace, {encoder.heap_alloc: allocate, encoder.mutex_init: return_from_service}):
            trace.run(prepare + 0xe, *args)
        assert trace.unpack(output, '3I') == (2, 20, 0x3f0)
        trace.run(encoder.reset_queue, output)

    def snapshot(self):
        return dict(state=self.trace.unpack(self.s.initial_state, 'B')[0], handle=self.handle,
                    task=self.s.task, handler=self.s.handler, phase_reply=self.phase_reply)

    def operations(self, start):
        return [(selector, args[0], args[1]) for _, selector, args, _ in self.flags.calls[start:]]

    def movie_posts(self):
        return [mask for op, handle, mask in self.operations(self.started_at) if op == SET and handle == self.handle]

    def park_producer(self, mask):
        service, trace = self.service, self.trace
        self.producer_wait = parked_wait(trace, self.flags, self.phase_reply, mask, 1, task=PRODUCER_TCB)
        self.producer_context = trace.cpu.context_save()
        trace.on_irq_stack(service.wait.unlock, service.wait.lock, thumb=False)

    def post_phase2(self):
        service, trace = self.service, self.trace
        start = len(self.flags.calls)
        select_task(trace, service.wait, PRODUCER_TCB)
        enter(trace, self.s.higher_stop, service.wait.parked, PRODUCER_STACK, ())
        self.park_producer(2)
        assert self.operations(start) == [(SET, self.handle, 2), (WAIT, self.phase_reply, 2)]

    def resume_producer(self, mask, end):
        service, trace, flags = self.service, self.trace, self.flags
        state = wait_state(trace, flags, self.producer_wait)
        assert (state['state'], state['result'], state['bits']) == (1, 0, mask)
        select_task(trace, service.wait, PRODUCER_TCB)
        trace.cpu.context_restore(self.producer_context)
        trace.advance(service.wait.restore_wait, end)
        return state

    def start_stop(self):
        service, trace, flags = self.service, self.trace, self.flags
        waiting = wait_state(trace, flags, service.waits[2])
        assert waiting['state'] == 2 and waiting['bits'] == 0
        start = len(flags.calls)
        self.post_phase2()
        assert wait_state(trace, flags, service.waits[2])['state'] == 1
        visits = []

        def observe(cpu, pc, width, unused):
            visits.append(cpu.reg_read(R0))

        with code_hooks(trace, {self.s.handler: observe}):
            assert service.resume_to_park(2) == (service.outer_reply, 4, 1)
        assert visits == [2]
        assert self.operations(start) == [(SET, self.handle, 2), (WAIT, self.phase_reply, 2),
                                          (SET, service.loops[0][1], 2), (WAIT, service.outer_reply, 4)]
        assert self.snapshot()['state'] == 1
        return start

    def finish_stop(self, resume_from):
        service, trace, flags, s = self.service, self.trace, self.flags, self.s
        notices = []

        def observe(cpu, pc, width, unused):
            notices.append((pc, (cpu.reg_read(LR) & ~1) - 4, *registers(cpu, R0, R1)))

        with code_hooks(trace, {s.notify: observe}):
            trace.advance(resume_from, service.wait.parked)
        service.park(2, self.handle, self.mask, 0x21)
        posts_at_return = self.movie_posts()
        assert posts_at_return == [2] and len(self.owner.payloads) == 1
        assert notices == [(s.notify, s.stop_store + 10, 0, STOP_NOTICE)], notices
        assert self.snapshot()['state'] == 2
        assert wait_state(trace, flags, service.waits[2])['state'] == 2
        # The upper STOP helper tries to cancel its own unrelated cyclic
        # after consuming the phase-2 reply. In this already-recording
        # checkpoint that optional handle is absent; the real kernel
        # reports its native error, which the original caller ignores.
        upper = s.higher_options[0]
        for address in (upper, s.upper_cyclic_ref):
            ensure_page(trace, address)
            assert word(trace, address) == 0
        cyclic_result = []

        def capture_cyclic_result(cpu, pc, width, unused):
            cyclic_result.append(cpu.reg_read(R0))

        start = len(flags.calls)
        with code_hooks(trace, {s.upper_cyclic_return: capture_cyclic_result}):
            producer_ack = self.resume_producer(2, STOP)
        assert len(cyclic_result) == 1 and cyclic_result[0] != 0
        assert self.operations(start)[0] == (CLEAR, self.phase_reply, 0xfffffffd)
        assert [(action, args[0]) for _, action, args, _ in flags.calls[start:]] == [
            (CLEAR, self.phase_reply), (0x80560100, 0)]
        return dict(**self.snapshot(), notices=notices, movie_wait=wait_state(trace, flags, service.waits[2]),
                    movie_posts_at_return=posts_at_return, producer_ack=producer_ack,
                    upper_stop_return=STOP, optional_cyclic_result=cyclic_result[0])

    def finish_phase4(self, mux, alarm, inventory, *, hold):
        service, trace, flags = self.service, self.trace, self.flags
        assert self.snapshot()['state'] == 2
        # Service any already due writer cyclic generated by the clock scan
        # before comparing whether the subsequent movie event is delivered.
        if wait_state(trace, flags, mux.wait)['state'] == 1:
            cpu_context = trace.cpu.context_save()
            task = word(trace, service.wait.current)
            mux.run_ready()
            trace.cpu.context_restore(cpu_context)
            select_task(trace, service.wait, task)
        before = inventory(trace, self.build, service.ring)
        # Enter the confirmed upper teardown routine, not separate lower
        # phase setters. Its optional timing/power branches are inactive.
        # Its caller's upstream request is outside the replay.
        for address in self.s.higher_options:
            ensure_page(trace, address)
            assert word(trace, address) == 0
        start = len(flags.calls)
        select_task(trace, service.wait, PRODUCER_TCB)
        enter(trace, self.s.higher_teardown, self.s.phase4_call, PRODUCER_STACK, (PRODUCER_TCB + 0x100,))
        trace.advance(self.s.phase4_call, service.wait.parked, thumb=True)
        self.park_producer(4)
        assert self.operations(start) == [(SET, self.handle, 4), (WAIT, self.phase_reply, 4)]
        ready = wait_state(trace, flags, service.waits[2])
        pending = wait_state(trace, flags, self.producer_wait)
        assert (ready['state'], pending['state'], pending['bits']) == (1, 2, 0)
        at_delivery = dict(movie=self.snapshot(), movie_wait=ready, producer_wait=pending, inventory=before)
        if hold:
            # The independent writer's real cyclic still runs at the same
            # deadline. Do not schedule only the ready movie phase-4 handler.
            periodic_deadline = mux.tick(alarm)
            mux.run_ready()
            assert self.movie_posts() == [2, 4]
            assert wait_state(trace, flags, service.waits[2]) == ready
            assert wait_state(trace, flags, self.producer_wait) == pending
            assert inventory(trace, self.build, service.ring) == before
            return dict(at_delivery=at_delivery, periodic_deadline=periodic_deadline,
                        movie_held=self.snapshot(), producer_still_pending=pending)

        start = len(flags.calls)
        handler = []

        def observe(cpu, pc, width, unused):
            handler.append((pc, cpu.reg_read(R0)))

        with code_hooks(trace, {self.s.handler: observe}):
            assert service.resume_to_park(2) == (mux.reply, 2, 1)
        assert handler == [(self.s.handler, 4)]
        first_dispatch = self.operations(start)
        assert first_dispatch == [(SET, mux.handle, 2), (WAIT, mux.reply, 2)]
        assert self.snapshot()['state'] == 2 and inventory(trace, self.build, service.ring) == before
        mux.run_ready()
        periodic_deadline = None
        if wait_state(trace, flags, service.waits[2])['state'] == 2:
            periodic_deadline = mux.tick(alarm)
            mux.run_ready()
        mux_step = dict(task=mux.s.task, handler=mux.s.handler, reply=mux.reply,
                        periodic_deadline=periodic_deadline, **mux.close_status())
        assert wait_state(trace, flags, service.waits[2])['state'] == 1
        assert service.resume_to_park(2) == (self.handle, self.mask, 0x21)
        assert self.snapshot()['state'] == 3
        assert inventory(trace, self.build, service.ring) == before
        start = len(flags.calls)
        ack = self.resume_producer(4, self.s.phase10_call)
        trace.advance(self.s.phase10_call, service.wait.parked, thumb=True)
        self.park_producer(0x10)
        release = self.operations(start)
        assert release == [(CLEAR, self.phase_reply, 0xfffffffb), (SET, self.handle, 0x10),
                           (WAIT, self.phase_reply, 0x10)]
        return dict(at_delivery=at_delivery, handler=handler[0], first_dispatch=first_dispatch,
                    mux=mux_step, after_ack=self.snapshot(), producer_ack=ack,
                    continued_producer=release)

    def begin_teardown(self, inventory):
        service, trace, flags = self.service, self.trace, self.flags
        assert self.snapshot()['state'] == 3
        before = inventory(trace, self.build, service.ring)
        start = len(flags.calls)
        assert wait_state(trace, flags, self.producer_wait)['state'] == 2
        assert service.resume_to_park(2) == (service.outer_reply, 8, 1)
        assert service.resume_to_park(0) == (service.reply, 4, 1)
        assert self.snapshot()['state'] == 3 and inventory(trace, self.build, service.ring) == before
        expected = [(SET, service.loops[0][1], 4), (WAIT, service.outer_reply, 8),
                    (SET, service.loops[1][1], 4), (WAIT, service.reply, 4)]
        assert self.operations(start) == expected
        return dict(movie=self.snapshot(), requests=expected, inventory=before)

    def finish_inner_teardown(self, inventory):
        service, trace = self.service, self.trace
        start = len(self.flags.calls)
        lifecycle = []

        # Back the stock workspace spans that the inner reset clears. No
        # codec data or late completion is installed in those pages.
        staging, scratch = trace.unpack(self.s.clear_areas, '2I')
        for address, size in ((staging + 0x48, 0xb7cc), (scratch, 0x3f0)):
            for page in range(address & ~0xfff, address + size, 0x1000):
                ensure_page(trace, page)

        def observe(cpu, pc, width, unused):
            lifecycle.append(registers(cpu, R0, R1))

        # Match the uncontended ring-lock model used by the earlier STOP replay.
        markers = dict.fromkeys(service.encoder.ring_locks, return_from_service)
        from check_avc_stop_pending import SITES as AVC_STOP_SITES
        markers[AVC_STOP_SITES[self.build].output_receiver] = observe
        with code_hooks(trace, markers):
            inner = service.loops[1]
            assert service.resume_to_park(1) == (inner[1], inner[2], 0x21)
        snap = inventory(trace, self.build, service.ring)
        assert snap['inner'] == 0
        assert snap['ring'] == dict(read=0, write=0, entries=[])
        assert bytes(trace.cpu.mem_read(service.ring, 0x260)) == bytes(0x260)
        return dict(inventory=snap, operations=self.operations(start), lifecycle=lifecycle)

    def finish_outer_teardown(self, inventory):
        service, trace, flags = self.service, self.trace, self.flags
        outer = service.loops[0]
        start = len(flags.calls)
        assert wait_state(trace, flags, service.waits[0])['state'] == 1
        select_task(trace, service.wait, service.tasks[0])
        trace.cpu.context_restore(service.contexts[0])
        trace.advance(service.wait.restore_wait, service.wait.parked)
        # A lifecycle 0002 post set outer 0x100 while it waited for the
        # inner-close reply. Its first loop wait is therefore satisfied;
        # schedule that already-ready turn before parking the outer worker.
        _, selector, args, _ = flags.calls[-1]
        assert selector == WAIT and args[:3] == (outer[1], outer[2], 0x21)
        assert trace.unpack(service.tasks[0] + 0x2b, 'B') == (1,)
        assert word(trace, args[3]) == 0x100
        trace.advance(service.wait.parked, service.wait.parked + 4)
        trace.advance(service.wait.parked + 4, service.wait.parked)
        service.park(0, outer[1], outer[2], 0x21)
        ack = wait_state(trace, flags, service.waits[2])
        assert (ack['state'], ack['result'], ack['bits']) == (1, 0, 8)
        snap = inventory(trace, self.build, service.ring)
        assert not snap['inlet'] and snap['outer'] == 0 and snap['inner'] == 0
        return dict(inventory=snap, operations=self.operations(start), pending_lifecycle_mask=0x100,
                    ack=ack)

    def finish_teardown(self, mux):
        service, trace = self.service, self.trace
        start = len(self.flags.calls)
        assert service.resume_to_park(2) == (mux.reply, 8, 1)
        mux.run_ready()
        if wait_state(trace, self.flags, mux.fs_wait)['state'] == 1:
            mux.run_fs()
            mux.run_ready()
        assert service.resume_to_park(2) == (self.handle, self.mask, 0x21)
        assert self.snapshot()['state'] == 0
        outcome_start = len(self.flags.calls)
        ack = self.resume_producer(0x10, self.s.phase10_call + 4)
        assert self.operations(outcome_start) == [(CLEAR, self.phase_reply, 0xffffffef)]
        assert trace.unpack(self.s.phase_reply + 4, '2I') == (0, 0)
        return dict(movie=self.snapshot(), operations=self.operations(start), producer_ack=ack,
                    higher_resume=self.s.phase10_call + 4, phase10_output=word(trace, trace.cpu.reg_read(SP)))


def main():
    from analyze_frame_producer import BUILDS, load_master
    from check_avc_stop_pending import replay
    from movie_mux_worker import MovieMuxWorker
    from movie_tail_inventory import FirstRecordOwner, tail_inventory, watch_disposition

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without optimization to keep trace assertions enabled')
    data = load_master(args.master, args.build)

    def run(interleave=False, hold_phase4=False):
        def prepare(service, build):
            movie = MovieTask(service, build)
            movie.mux = MovieMuxWorker(service, build)
            movie.mux_open = movie.mux.open()
            movie.owner = FirstRecordOwner(service, build)
            stack.enter_context(movie.owner.observe())
            return movie

        def finish(movie, alarm):
            mux = movie.mux
            phase4 = movie.finish_phase4(mux, alarm, tail_inventory, hold=hold_phase4)
            if hold_phase4:
                return dict(mux_open=movie.mux_open, phase4=phase4)
            with watch_disposition(movie.service, args.build) as disposition:
                request = movie.begin_teardown(tail_inventory)
                inner = movie.finish_inner_teardown(tail_inventory)
                outer = movie.finish_outer_teardown(tail_inventory)
                closed = movie.finish_teardown(mux)
            assert movie.movie_posts() == [2, 4, 0x10]
            return dict(mux_open=movie.mux_open, phase4=phase4, close_requested=request,
                        inner=inner, outer=outer, closed=closed, disposition=disposition,
                        movie_posts=movie.movie_posts())

        with ExitStack() as stack:
            return replay(data, args.build, True, late_offer=True, clock_delivery='deliver',
                          interleave_service=interleave, movie_runner=prepare,
                          inventory=tail_inventory, movie_completion=finish)

    standard, interleaved, held = run(), run(interleave=True), run(hold_phase4=True)
    assert standard['inventory_after_stop'] == held['inventory_after_stop']
    assert standard['following_movie_phases']['phase4']['at_delivery'] == (
        held['following_movie_phases']['phase4']['at_delivery'])
    assert standard['following_movie_phases']['phase4']['mux']['periodic_deadline'] == (
        held['following_movie_phases']['phase4']['periodic_deadline'])
    report = dict(sha256=BUILDS[args.build][0], sites=SITES[args.build]._asdict(),
                  standard=standard, periodic_before_alarm=interleaved, phase4_held=held)
    print(json.dumps(format_hex(report), indent=2))
    print(f'{args.build} PASS: movie STOP, delayed phase 4, and native teardown of the marked queue records')
    print(f'{args.build} BLOCKED: physical buffer ownership, encoded samples and a finalized clip')


if __name__ == '__main__':
    main()
