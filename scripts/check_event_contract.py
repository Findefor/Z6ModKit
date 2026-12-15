"""Replay normal prepared-list refill and an AVC timer wake with or without work."""
import argparse
import json
from pathlib import Path
from typing import NamedTuple

from analyze_frame_input import CardPlaneUse
from analyze_frame_producer import ARG, BUILDS, STOP, Trace, load_master
from check_frontend_handoff import OWNER, put_one
from trace_avc_service import TIMER_STACK
from trace_card_avc import ENCODER, prepare_encoder
from trace_card_wait import enter, select_task
from trace_frame_identity import code_hooks, return_from_service
from trace_iip_completion import completion_fixture, wait_state
from trace_mipu_registration import R0, R1, R4, format_hex, registers
from trace_mipu_wait import CLEAR, R5, SET, WAIT, word


class PreparedSites(NamedTuple):
    getter: int
    refill: int
    ready_add: int
    ready_pop: int


PREPARED = {
    'C1.62': PreparedSites(0x102ce0f8, 0x102ce02a, 0x102ce062, 0x102ce12a),
    'C1.70': PreparedSites(0x102ce4ac, 0x102ce3de, 0x102ce416, 0x102ce4de),
}


def empty_list(trace, head, node):
    sentinel = head + 0x14
    trace.put(head, '8I', 0, 0, 0, 1, node, node, node, 0)
    trace.put(node, '3I', sentinel, sentinel, 0)


def prepared_control(data, build, with_source):
    trace = Trace(data, BUILDS[build][1])
    sites, owner = PREPARED[build], OWNER[build]
    frame, pool, source, ready, processing, desc = (
        ARG + offset for offset in (0x1000, 0x1200, 0x1400, 0x1500, 0x1600, 0x2000))
    empty_list(trace, pool + 0x10, source)
    empty_list(trace, pool + 0x50, ready)
    empty_list(trace, pool + 0x70, processing)
    if with_source:
        put_one(trace, pool + 0x10, source, desc)
        trace.put(desc + 0x34, 'I', 0x81000200)
        trace.put(frame + 0x40, 'I', 1)

    def counts():
        return tuple(word(trace, pool + offset) for offset in (0x18, 0x58, 0x78))

    steps = []

    def observe(cpu, pc, width, unused):
        args = registers(cpu, R0) if pc == sites.ready_pop else registers(cpu, R0, R1)
        steps.append((pc, args, counts()))

    def mutex(cpu, pc, width, unused):
        assert cpu.reg_read(R0) == pool + 4
        return_from_service(cpu, pc, width, unused)

    start = counts()
    markers = dict.fromkeys((sites.refill, sites.ready_add, sites.ready_pop), observe)
    with code_hooks(trace, {**markers, owner.lock: mutex, owner.unlock: mutex}):
        if with_source:
            trace.run(owner.pick_head, stop=owner.match_call, regs=((R4, frame), (R5, pool)))
            assert word(trace, frame + 0x68) == desc
            assert trace.cpu.reg_read(R0) == 0x81000200
            assert steps == [(sites.refill, (0, pool), (1, 0, 0)),
                             (sites.ready_add, (pool + 0x50, desc), (1, 0, 0)),
                             (sites.ready_pop, (pool + 0x50,), (1, 1, 1))], steps
            assert word(trace, ready + 8) == 0  # Ready node returned to its node store.
        else:
            # The getter itself can report empty. Do not enter frame setup
            # without a descriptor; its caller has a separate admission gate.
            trace.run(sites.getter, 0, pool)
            assert trace.cpu.reg_read(R0) == 0
            assert [step[0] for step in steps] == [sites.refill, sites.ready_pop]
    assert counts() == ((1, 0, 1) if with_source else (0, 0, 1)), (counts(), steps)
    assert word(trace, processing + 8) == (desc if with_source else 0)
    return dict(start=start, steps=steps, end=counts(),
                frame_descriptor=word(trace, frame + 0x68), result=trace.cpu.reg_read(R0))


def empty_timer_wake(service, depth):
    trace, flags = service.trace, service.flags
    ring_before = bytes(trace.cpu.mem_read(service.ring, 0x260))
    outer, inner = service.loops
    inner_wait = wait_state(trace, flags, service.waits[1])
    assert inner_wait['state'] == 2 and inner_wait['bits'] == 0
    context = trace.cpu.context_save()
    task = word(trace, service.wait.current)
    cursor = len(flags.calls)
    visited = []

    enc = service.encoder
    queue_read_result = enc.consume + 0x42
    depth_gate = enc.ring_depth_gate[1]

    def observe(cpu, pc, width, unused):
        args = registers(cpu, R0, R1) if pc == service.s.consumer else ()
        value = cpu.reg_read(R4 if pc == depth_gate else R0)
        visited.append((pc, args or (value,)))

    markers = (service.external_callback, queue_read_result, trace.s.adapter, service.s.consumer, depth_gate)
    with code_hooks(trace, {**dict.fromkeys(markers, observe),
                            **dict.fromkeys(enc.ring_locks, return_from_service)}):
        trace.put(service.timer_status, 'I', 1)
        enter(trace, service.irq_handler, STOP, TIMER_STACK, ())
        assert service.resume_to_park(0) == (service.reply, 0x10, 1)
        assert service.resume_to_park(1) == (inner[1], inner[2], 0x21)
        assert service.resume_to_park(0) == (outer[1], outer[2], 0x21)

    operations = [(action, args[0], args[1]) for _, action, args, _ in flags.calls[cursor:]
                  if args[0] in (outer[1], inner[1], service.reply)]
    assert operations == [(SET, outer[1], 0x10), (SET, inner[1], 0x10), (WAIT, service.reply, 0x10),
                          (SET, service.reply, 0x10), (WAIT, inner[1], inner[2]),
                          (CLEAR, service.reply, 0xffffffef), (WAIT, outer[1], outer[2])]
    assert visited == [(service.external_callback, (1,)), (queue_read_result, (0,)),
                       (service.s.consumer, (1, 0)), (depth_gate, (depth,))], visited
    assert bytes(trace.cpu.mem_read(service.ring, 0x260)) == ring_before
    assert wait_state(trace, flags, service.waits[1]) == inner_wait
    assert all(flags.bits(handle) == 0 for handle in (outer[1], inner[1], service.reply))
    trace.cpu.context_restore(context)
    select_task(trace, service.wait, task)
    return dict(operations=operations, visited=visited, cursors=trace.unpack(service.ring + 0x258, '2I'))


def avc_controls(data, build):
    with completion_fixture(data, build, event_capacity=16) as (trace, flags, card, _, _, _):
        ring = prepare_encoder(trace, build, create_flags=False)
        service = CardPlaneUse(trace, flags, build, ring).service
        empty = empty_timer_wake(service, depth=0)
        slot = card['slot']
        packet = bytes(trace.cpu.mem_read(slot + 0x18, 28)) + bytes(4)
        packet_at = ARG + 0xd00
        trace.cpu.mem_write(packet_at, packet)
        encoder = ENCODER[build]
        trace.run(encoder.enqueue, encoder.queue, 0, packet_at)
        assert trace.cpu.reg_read(R0) == 1
        row = dict(ordinal=1, planes=card['planes'], crop=trace.unpack(slot + 0x26, 'H')[0],
                   packet_hex=packet.hex())
        normal = service.turn(row)
        assert normal['driver_wait'] is None and not normal['dequeued']
        assert [x[3] for x in normal['consumers']] == [1]
        repeat = empty_timer_wake(service, depth=1)
        assert normal['initial_cursors'] == empty['cursors'] == (28, 28)
        assert normal['final_cursors'] == repeat['cursors'] == (29, 28)
        return dict(initially_empty=empty, normal=normal, repeat_without_packet=repeat)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=PREPARED)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without optimization to keep trace assertions enabled')
    data = load_master(args.master, args.build)
    report = dict(sha256=BUILDS[args.build][0], prepared=prepared_control(data, args.build, True),
                  no_source=prepared_control(data, args.build, False), avc=avc_controls(data, args.build))
    print(json.dumps(format_hex(report), indent=2))
    print(f'{args.build} PASS: native ready-list refill, empty source, timer service ACK, empty AVC inlet on repeat')


if __name__ == '__main__':
    main()
