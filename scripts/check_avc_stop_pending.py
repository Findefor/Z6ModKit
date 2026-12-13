"""Replay stock AVC STOP service, alarm expiry and client reply with pending work."""

import argparse
import json
from pathlib import Path
from struct import pack, pack_into, unpack_from
from typing import NamedTuple

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

from analyze_frame_input import CardPlaneUse, NATIVE_ENCODER, prepare_native_encoder
from analyze_frame_producer import ARG, BASE, BUILDS, STOP, load_master
from avc_stop_timer import ALARM_SITES, DELAY, START, StopAlarm
from trace_avc_service import CONTROLLER, TIMER_STACK, prepare_service
from trace_card_avc import AVC_ACTIVE, ENCODER, prepare_encoder
from trace_card_wait import CTX, enter, select_task
from trace_iip_completion import completion_fixture, wait_state
from trace_mipu_registration import R2, format_hex
from trace_mipu_wait import (
    CLEAR, IP, LR, R0, R1, R4, SET, SP, WAIT, code_hooks,
    ensure_page, registers, return_from_service, watch_writes, word,
)


class StopSites(NamedTuple):
    caller: int
    request: int
    handshake: int
    inlet_count: int
    inlet_peek: int
    arm_store: int
    codec_stop_call: int
    timeout_call: int
    unmodeled_svc: int
    callback_binding: tuple
    output_receiver: int
    output_stage_count: int


SITES = {
    'C1.62': StopSites(0x10488204, 0x10487f48, 0x10487d2c, 0x1054fe8e, 0x1054fe3c, 0x10487934,
                     0x104a4094, 0x104a40a0, 0x101048e0, (0x10487cd0, 0x10487cd8), 0x10487c0a, 0xc1d4ac98),
    'C1.70': StopSites(0x104890d4, 0x10488e18, 0x10488bfc, 0x10553a52, 0x10553a00, 0x10488804,
                     0x104a4f64, 0x104a4f70, 0x10104914, (0x10488ba0, 0x10488ba8), 0x10488ada, 0xc1d4d718),
}
LAST_TICK = 200
ENCODER_COMMAND = 0x24070454


def check_caller(data, sites):
    # The movie-control handler calls this client when its stop event (bit 1)
    # is set and its movie state is 1. Start at the original call target rather
    # than inventing the upstream movie task's state or directly posting bits.
    disasm = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    [call] = disasm.disasm(data[sites.caller - BASE:sites.caller - BASE + 4], sites.caller)
    assert (call.mnemonic, call.op_str) == ('bl', f'#{sites.request:#x}')


def ring_record(descriptor):
    pitch_y, pitch_c = unpack_from('<2H', descriptor, 2)
    width, height, crop = unpack_from('<3H', descriptor, 10)
    y, c = unpack_from('<2I', descriptor, 20)
    return pack('<HHIH2xIH2x', width, height, y + crop, pitch_y, c + crop, pitch_c)


def timed_stop(service, alarm, *, deliver, before_expiry, after_ack, movie=None):
    trace, cpu, flags = service.trace, service.trace.cpu, service.flags
    outer, inner = service.loops
    client_task = service.tasks[2]
    client = service.waits[2]
    start = len(flags.calls)
    assert service.resume_to_park(1) == (inner[1], inner[2], 0x21)
    [arm_call] = [row for row in flags.calls[start:] if row[1] == START]
    assert arm_call[2][:2] == (alarm.handle, 3000)
    armed = alarm.snapshot()
    assert (armed['armed'], armed['deadline']) == (1, armed['now'] + 3000 + word(trace, alarm.s.kernel_clock))
    assert trace.unpack(CONTROLLER, 'B') == (5,)
    inner_wait = wait_state(trace, flags, service.waits[1])
    stop_wait = wait_state(trace, flags, client)
    assert inner_wait['state'] == stop_wait['state'] == 2
    if before_expiry is not None:
        before_expiry()
        inner_wait = wait_state(trace, flags, service.waits[1])
        assert alarm.snapshot() == armed
    assert not alarm.dispatch_at(armed['deadline'] - 1)
    assert wait_state(trace, flags, service.waits[1]) == inner_wait
    assert wait_state(trace, flags, client) == stop_wait

    alarm.set_time(armed['deadline'])
    start = len(flags.calls)
    visits = alarm.dispatch(pause_callback=True)
    assert len(flags.calls) == start
    assert wait_state(trace, flags, service.waits[1]) == inner_wait
    assert wait_state(trace, flags, client) == stop_wait
    at_deadline = dict(alarm=alarm.snapshot(), inner=inner_wait, client=stop_wait,
                       ready_callback=alarm.s.callback, expiry_queue_steps=visits)
    result = dict(creation=alarm.creation, services=alarm.handlers, arm_call=arm_call[0],
                  alarm=armed, at_deadline_before_dispatch=at_deadline, handle=alarm.handle)
    if not deliver:
        # Both sessions consumed the same timer node and entered its native
        # dispatch adapter. Only the registered application callback is held.
        return result

    alarm.resume_callback()
    assert wait_state(trace, flags, service.waits[1])['state'] == 1
    assert wait_state(trace, flags, client) == stop_wait
    assert service.resume_to_park(1) == (inner[1], inner[2], 0x21)
    assert trace.unpack(CONTROLLER, 'B') == (6,)
    assert wait_state(trace, flags, service.waits[0])['state'] == 1
    assert wait_state(trace, flags, client) == stop_wait
    assert service.resume_to_park(0) == (outer[1], outer[2], 0x21)
    ack = wait_state(trace, flags, client)
    assert (ack['state'], ack['result'], ack['bits']) == (1, 0, 4)
    operations = [(action, args[0], args[1]) for _, action, args, _ in flags.calls[start:]]
    expected = [(SET, inner[1], 0x100), (SET, outer[1], 0x80), (WAIT, inner[1], inner[2]),
                (SET, service.outer_reply, 4), (WAIT, outer[1], outer[2])]
    if movie is not None:
        # The clock scan may also dispatch the registered movie writer's
        # cyclic. Its same bit value belongs to a different object.
        mux_post = (SET, movie.mux.handle, 0x100)
        assert all(op == mux_post for op in operations if op[1] == movie.mux.handle)
        assert [op for op in operations if op[1] != movie.mux.handle] == expected, operations
    else:
        assert operations == expected, operations
    # Check admission after the state write, before the client consumes ACK.
    closed = after_ack()
    assert wait_state(trace, flags, client) == ack

    # Resume the original STOP waiter: it consumes its own reply, then uses
    # a distinct native timed-task delay, not the inner stop alarm.
    select_task(trace, service.wait, client_task)
    cpu.context_restore(service.contexts[2])
    start = len(flags.calls)
    trace.advance(service.wait.restore_wait, alarm.s.delay_park)
    assert trace.unpack(client_task + 0x2b, 'B') == (2,)
    assert flags.bits(service.outer_reply) == 0
    assert [(action, args[0], args[1] if action == CLEAR else None)
            for _, action, args, _ in flags.calls[start:]] == [
                (CLEAR, service.outer_reply, 0xfffffffb), (DELAY, 100, None)]
    delay_context = cpu.context_save()
    wake_at = trace.unpack(client_task + 0x60, 'Q')[0]
    assert wake_at == armed['deadline'] + 100 + word(trace, alarm.s.kernel_clock)
    trace.on_irq_stack(service.wait.unlock, service.wait.lock, thumb=False)
    assert not alarm.dispatch_at(wake_at)
    assert trace.unpack(client_task + 0x2b, 'B') == (1,)
    select_task(trace, service.wait, client_task)
    # Bypass only the SVC #8 task switch, which the fixture performed above.
    cpu.context_restore(delay_context)
    if movie is None:
        trace.advance(alarm.s.delay_resume, STOP)
        client_return = STOP
    else:
        result['movie_after_stop'] = movie.finish_stop(alarm.s.delay_resume)
        client_return = movie.s.stop_store
    result.update(expiry=(*visits, (alarm.s.callback, alarm.s.alarm)), ordered_events=operations, posted_ack=ack,
                  admission=closed,
                  client_delay_until=wake_at, client_return=client_return)
    return result


def replay(data, build, pending, *, late_offer=False, clock_delivery=None, interleave_service=False,
           movie_runner=None, inventory=None, movie_completion=None, event_capacity=None):
    sites = SITES[build]
    capacity = event_capacity if event_capacity is not None else (24 if movie_runner is not None else 16)
    with completion_fixture(data, build, event_capacity=capacity) as (trace, flags, card, _, _, _):
        cpu = trace.cpu
        encoder = ENCODER[build]
        ring = prepare_encoder(trace, build, create_flags=False)
        if clock_delivery is None:
            service = CardPlaneUse(trace, flags, build, ring).service
            alarm = None
        else:
            prepare_native_encoder(trace, build)
            service = prepare_service(trace, flags, build, ring)
            alarm = StopAlarm(service, build)
            # Run the literal loads and stock pair registrar. The surrounding
            # reset and unrelated callbacks are outside this bounded replay.
            trace.run(sites.callback_binding[0], stop=sites.callback_binding[1])
            assert trace.unpack(CONTROLLER + 8, '2I') == (sites.output_receiver | 1,) * 2
            service.open_session(NATIVE_ENCODER[build])
            # This zero-initialized counter has no completed codec output in
            # the fixture. The inner stop branch reads it before posting.
            ensure_page(trace, sites.output_stage_count)
            assert word(trace, sites.output_stage_count) == 0
        outer, inner = service.loops
        client_task = service.tasks[2]
        original_task = word(trace, service.wait.current)
        movie = movie_runner(service, build) if movie_runner is not None else None
        slot = card['slot']
        descriptor = bytes(cpu.mem_read(slot + 0x18, 28))
        request_at, late_descriptor_at = ARG + 0xd00, ARG + 0xd20
        trace.put(request_at, '3I', slot + 0x18, 1, 0)
        pool = card['ranges'][1][0]
        assert (word(trace, CTX + 0xa8), word(trace, pool + 0x78)) == (slot, 1)

        def inlet_count():
            select_task(trace, service.wait, original_task)
            trace.run(sites.inlet_count, encoder.queue, 0)
            return cpu.reg_read(R0)

        def states():
            return (*trace.unpack(AVC_ACTIVE, '2B'), trace.unpack(CONTROLLER, 'B')[0])

        def operations(start):
            return [(action, args[0], args[1]) for _, action, args, _ in flags.calls[start:]]

        def client_state():
            return wait_state(trace, flags, service.waits[2])

        def stopped_slot():
            return word(trace, CTX + 0xa8), word(trace, pool + 0x78)

        def cursors():
            return trace.unpack(ring + 0x258, '2I')

        def ring_bytes():
            return bytes(cpu.mem_read(ring, 0x258))

        def submit_probe():
            arguments, results = [], []

            def observe_submit(cpu, pc, width, unused):
                if pc == encoder.enqueue:
                    queue, lane, address = registers(cpu, R0, R1, R2)
                    assert queue == encoder.queue and lane == 0
                    arguments.append(bytes(cpu.mem_read(address, 32)))
                else:
                    results.append(cpu.reg_read(R0))

            with code_hooks(trace, {encoder.enqueue: observe_submit, encoder.after_enqueue: observe_submit}):
                trace.run(trace.s.submit, request_at)
            return arguments, results

        initial_ring = ring_bytes()
        expected_ring = bytearray(initial_ring)
        expected_write = 28 + int(pending)
        if pending:
            trace.run(trace.s.submit, request_at)
            expected_ring[-20:] = ring_record(descriptor)
        assert states() == (1, 0, 1) and inlet_count() == int(pending)
        assert cursors() == (28, 28)
        before_stop = dict(movie=movie.snapshot(), inventory=inventory(trace, build, ring)) if movie else None
        start = len(flags.calls)
        visits, reads, packets, depth_checks, closing, output_events = [], [], [], [], [], []

        def observe(cpu, pc, width, unused):
            if pc == sites.handshake:
                visits.append((pc, (cpu.reg_read(LR) & ~1) - 4))
            elif pc == encoder.consume + 0x42:
                reads.append(cpu.reg_read(R0))
            elif pc == trace.s.adapter:
                packets.append(bytes(cpu.mem_read(cpu.reg_read(SP) + 0x28, 32)))
            elif pc == service.s.consumer:
                depth_checks.append(registers(cpu, R0, R1))
            elif pc == encoder.ring_depth_gate[1]:
                depth_checks.append(cpu.reg_read(R4))
            elif pc in (sites.codec_stop_call, sites.codec_stop_call + 4, sites.timeout_call):
                closing.append((pc, *registers(cpu, R0, R1)))
            elif pc == sites.output_receiver:
                output_events.append((pc, *registers(cpu, R0, R1)))
            else:
                raise AssertionError(f'unexpected encoder command/dequeue at {pc:#x}')

        markers = (sites.handshake, encoder.consume + 0x42, trace.s.adapter, service.s.consumer,
                   encoder.ring_depth_gate[1], encoder.ring_worker_take + 4,
                   NATIVE_ENCODER[build].command_issue, sites.codec_stop_call, sites.codec_stop_call + 4,
                   sites.timeout_call, sites.output_receiver)
        with code_hooks(trace, {**dict.fromkeys(markers, observe),
                                **dict.fromkeys(encoder.ring_locks, return_from_service)}), watch_writes(
                trace, [(AVC_ACTIVE, 4), (ring + 0x258, 8), (ENCODER_COMMAND, 4), *card['ranges']]) as writes:
            if movie is None:
                select_task(trace, service.wait, client_task)
                enter(trace, sites.request, service.wait.parked, service.stack[2], ())
                service.park(2, service.outer_reply, 4, 1)
            else:
                start = movie.start_stop()
            assert service.resume_to_park(0) == (outer[1], outer[2], 0x21)
            assert visits == [(sites.handshake, sites.request + 6)]
            assert states() == (1, 1, 1) and inlet_count() == int(pending)
            assert cursors() == (28, 28) and ring_bytes() == initial_ring
            stop_wait = client_state()
            assert stop_wait['state'] == 2 and stop_wait['bits'] == 0
            arm_operations = operations(start)
            expected_arm = [(SET, outer[1], 2), (WAIT, service.outer_reply, 4), (WAIT, outer[1], outer[2])]
            if movie is not None:
                expected_arm[:0] = [(SET, movie.handle, 2), (WAIT, movie.phase_reply, 2)]
            assert arm_operations == expected_arm

            tick_operations = [(SET, outer[1], 0x10), (SET, inner[1], 0x10), (WAIT, service.reply, 0x10),
                               (SET, service.reply, 0x10), (WAIT, inner[1], inner[2]),
                               (CLEAR, service.reply, 0xffffffef), (WAIT, outer[1], outer[2])]
            for tick in range(1, LAST_TICK + 1):
                start, read_start, depth_start = len(flags.calls), len(reads), len(depth_checks)
                trace.put(service.timer_status, 'I', 1)
                enter(trace, service.irq_handler, STOP, TIMER_STACK, ())
                assert service.resume_to_park(0) == (service.reply, 0x10, 1)
                assert service.resume_to_park(1) == (inner[1], inner[2], 0x21)
                assert service.resume_to_park(0) == (outer[1], outer[2], 0x21)
                fired_stop = tick == LAST_TICK
                expected = tick_operations
                if fired_stop:
                    expected = tick_operations[:-1] + [(SET, inner[1], 2), tick_operations[-1]]
                assert operations(start) == expected
                assert reads[read_start:] == ([1, 0] if pending and tick == 1 else [0])
                assert depth_checks[depth_start:] == [(1, 0), int(pending)]
                assert states() == (2 if fired_stop else 1, 1, 1)
                assert client_state() == stop_wait
                assert cursors() == (28 + int(pending), 28) and ring_bytes() == expected_ring
                if tick == 1:
                    first_tick = dict(operations=expected, inlet=inlet_count(), cursors=cursors(),
                                      depth=int(pending), client=client_state())
                    assert first_tick['inlet'] == 0

            assert packets == ([descriptor + bytes(4)] if pending else [])
            assert all(wait_state(trace, flags, service.waits[i])['state'] == expected
                       for i, expected in ((0, 2), (1, 1), (2, 2)))
            final_tick = dict(number=LAST_TICK, operations=expected, states=states(),
                              inlet=inlet_count(), cursors=cursors(), client=client_state())
            assert final_tick['inlet'] == 0 and stopped_slot() == (slot, 1)

            late_report = None
            if late_offer:
                # After outer state 2 but before allowing inner close to run,
                # the same stock submit gets a second packet identity.
                late = bytearray(descriptor)
                pack_into('<2I', late, 20, *(plane + 0x01000000 for plane in card['planes']))
                cpu.mem_write(late_descriptor_at, bytes(late))
                trace.put(request_at, '3I', late_descriptor_at, 1, 0)
                late_packet = bytes(late) + bytes(4)
                assert submit_probe() == ([late_packet], [1])
                assert inlet_count() == 1 and ring_bytes() == expected_ring
                assert states() == (2, 1, 1) and client_state() == stop_wait
                late_report = dict(outer_state=states()[0], inlet_before=0, inlet_after=1,
                                   enqueue_result=1, submit=trace.s.submit, packet=late_packet.hex(),
                                   offered_planes=unpack_from('<2I', late, 20),
                                   cursors=cursors(), client=client_state())
                if alarm is None:
                    return late_report

            if alarm is None:
                # Original control: preserve the old boundary with no timer
                # constructed, without supplying a success for that SVC.
                select_task(trace, service.wait, service.tasks[1])
                cpu.context_restore(service.contexts[1])
                trace.advance(service.wait.restore_wait, sites.unmodeled_svc)
                assert word(trace, sites.unmodeled_svc) == 0xef000006
                assert cpu.reg_read(IP) == START and cpu.reg_read(R0) == 0
                assert states() == (2, 1, 1) and client_state() == stop_wait
                tail = dict(stop_before_svc=(sites.unmodeled_svc, START, 0))
            else:
                def service_before_alarm():
                    # The normal AVC periodic IRQ is independent of the
                    # kernel alarm. Let it service B once while alarm pending.
                    start, read_start, depth_start = len(flags.calls), len(reads), len(depth_checks)
                    trace.put(service.timer_status, 'I', 1)
                    enter(trace, service.irq_handler, STOP, TIMER_STACK, ())
                    assert service.resume_to_park(0) == (service.reply, 0x10, 1)
                    assert service.resume_to_park(1) == (inner[1], inner[2], 0x21)
                    assert service.resume_to_park(0) == (outer[1], outer[2], 0x21)
                    assert operations(start) == tick_operations
                    assert reads[read_start:] == [1, 0] and depth_checks[depth_start:] == [], (
                        reads[read_start:], depth_checks[depth_start:])
                    assert states() == (2, 1, 5) and client_state() == stop_wait
                    late_report.update(interleaved_periodic_irq=service.irq, cursors_after_service=cursors())

                if interleave_service:
                    assert late_offer and pending
                    # Entry zero follows entry 29 in the 30-record ring.
                    expected_ring[:20] = ring_record(late)
                    expected_write = 0

                def check_closed_admission():
                    assert output_events == [(sites.output_receiver, 0x420c0001, 0)]
                    assert states() == (3, 1, 6)
                    # State 3 is a native admission gate. Offer another
                    # separately tagged descriptor; no native enqueue runs.
                    denied = bytearray(descriptor)
                    pack_into('<2I', denied, 20, *(plane + 0x02000000 for plane in card['planes']))
                    cpu.mem_write(late_descriptor_at, bytes(denied))
                    trace.put(request_at, '3I', late_descriptor_at, 1, 0)
                    select_task(trace, service.wait, original_task)
                    assert submit_probe() == ([], [])
                    return dict(closed_state=states()[0], denied_packet=(bytes(denied) + bytes(4)).hex(),
                                stock_close_event=output_events[0], queue_depth=inlet_count())

                before_expiry = service_before_alarm if interleave_service else None
                tail = timed_stop(service, alarm, deliver=clock_delivery == 'deliver',
                                  before_expiry=before_expiry, after_ack=check_closed_admission, movie=movie)
                if clock_delivery == 'delay':
                    assert not output_events and states() == (2, 1, 5) and client_state() == stop_wait
                assert inlet_count() == int(late_offer and not interleave_service)
                if interleave_service:
                    assert packets[-1] == late_packet
                    late_report.update(final_inlet_depth=0, final_ring_entry=0,
                                       final_ring_record=ring_record(late).hex())
                elif late_offer:
                    trace.run(sites.inlet_peek, encoder.queue, 0, request_at)
                    assert cpu.reg_read(R0) == 1
                    payload = word(trace, request_at)
                    assert bytes(cpu.mem_read(payload, 32)) == late_packet
                    assert inlet_count() == 1
                    late_report.update(final_inlet_packet=late_packet.hex(), final_inlet_depth=1)
                tail.update(late=late_report, final_states=states(), final_cursors=cursors())
                if movie is not None:
                    tail.update(before_stop=before_stop, inventory_after_stop=inventory(trace, build, ring),
                                final_movie=movie.snapshot())

            assert [row[0] for row in closing] == [sites.codec_stop_call, sites.codec_stop_call + 4, sites.timeout_call]
            assert closing[1][1] == 4  # No matching active codec wrapper in this fixture.
            assert closing[-1][2] == 3000
            assert cursors() == (expected_write, 28) and ring_bytes() == expected_ring
            assert stopped_slot() == (slot, 1)

        protected = [row for row in writes if any(start <= row[1] < start + size
                     for start, size in [(ENCODER_COMMAND, 4), *card['ranges']])]
        if movie is None:
            assert not protected, protected
        else:
            if not movie.owner.subscribed:
                assert not protected and not movie.owner.payloads, protected
            else:
                tail['source_owner'] = movie.owner.verify_transfer(slot, pool, protected, packets[0])
        active_writes = [row for row in writes if AVC_ACTIVE <= row[1] < AVC_ACTIVE + 4]
        assert active_writes[0] == (sites.arm_store, AVC_ACTIVE + 1, 1, 0, 1)
        assert any(row[1:] == (AVC_ACTIVE, 1, 1, 2) for row in active_writes)
        assert any(row[1:] == (AVC_ACTIVE, 1, 2, 3) for row in active_writes) == (clock_delivery == 'deliver')
        ring_writes = [row for row in writes if ring + 0x258 <= row[1] < ring + 0x260]
        expected_ring_writes = [(ring + 0x258, 4, 28, 29)] if pending else []
        if interleave_service:
            expected_ring_writes.extend(((ring + 0x258, 4, 29, 30), (ring + 0x258, 4, 30, 0)))
        assert [row[1:] for row in ring_writes] == expected_ring_writes
        if movie_completion is not None:
            assert movie is not None and clock_delivery == 'deliver'
            tail['following_movie_phases'] = movie_completion(movie, alarm)
            if not getattr(movie, 'follows_source_worker', False):
                assert stopped_slot() == (slot, 1)
                assert movie.owner.snapshot(slot, pool) == tail['source_owner']
        return dict(start_inlet=int(pending), arm=arm_operations, first_tick=first_tick, last_tick=final_tick,
                    packet=packets[0].hex() if pending else None,
                    ring_record=ring_record(descriptor).hex() if pending else None,
                    active_writes=active_writes, ring_writes=ring_writes,
                    model_slot_unchanged=stopped_slot(), codec_stop_and_timeout=closing, **tail)


def alarm_control(data, build):
    with completion_fixture(data, build, event_capacity=16) as (trace, flags, *_):
        ring = prepare_encoder(trace, build, create_flags=False)
        service = prepare_service(trace, flags, build, ring)
        return StopAlarm(service, build).rearm_control()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    parser.add_argument('--prefix-only', action='store_true', help='reproduce the three controls before timer setup')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without optimization to keep trace assertions enabled')
    data = load_master(args.master, args.build)
    sites = SITES[args.build]
    check_caller(data, sites)
    report = dict(sha256=BUILDS[args.build][0], static_sites=sites._asdict(),
                  pending=replay(data, args.build, True), empty=replay(data, args.build, False),
                  late_offer=replay(data, args.build, True, late_offer=True))
    if not args.prefix_only:
        delivered = replay(data, args.build, True, late_offer=True, clock_delivery='deliver')
        delayed = replay(data, args.build, True, late_offer=True, clock_delivery='delay')
        assert delivered['at_deadline_before_dispatch'] == delayed['at_deadline_before_dispatch']
        assert delivered['ring_record'] == delayed['ring_record']
        assert delivered['late']['final_inlet_packet'] == delayed['late']['final_inlet_packet']
        interleaved = replay(data, args.build, True, late_offer=True, clock_delivery='deliver',
                             interleave_service=True)
        report.update(alarm_sites=ALARM_SITES[args.build]._asdict(), delivered=delivered, delayed=delayed,
                      periodic_before_alarm=interleaved, alarm_api_control=alarm_control(data, args.build))
    print(json.dumps(format_hex(report), indent=2))
    print(f'{args.build} PASS: native AVC STOP prefix, pending/empty inputs and state-2 late offer')
    if args.prefix_only:
        print(f'{args.build} BLOCKED in original fixture: no STOP alarm object')
    else:
        print(f'{args.build} PASS: native alarm create/rearm/cancel, delayed callback, STOP reply and input gate')
        print(f'{args.build} BLOCKED: tracked inputs did not reach encoder completion, release or output')


if __name__ == '__main__':
    main()
