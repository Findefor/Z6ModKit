"""Does an armed STOP prevent the first complete AVC input group from being selected?"""

import argparse
import json
from pathlib import Path
from struct import pack_into, unpack_from

from analyze_frame_input import CardPlaneUse, NATIVE_ENCODER
from analyze_frame_producer import ARG, BASE, BUILDS, STOP, load_master
from check_avc_stop_pending import SITES, ring_record
from trace_avc_service import TIMER_STACK
from trace_card_avc import AVC_ACTIVE, ENCODER, prepare_encoder
from trace_card_wait import enter, select_task
from trace_iip_completion import completion_fixture, wait_state
from trace_mipu_wait import R0, R1, R4, SP, code_hooks, return_from_service, word


def threshold(data, build):
    gate = ENCODER[build].ring_depth_gate[1] - BASE
    compare, branch = unpack_from('<HH', data, gate - 2)
    assert compare >> 8 == 0x2c and branch >> 8 == 0xd3  # cmp r4,#imm8; blo
    return compare & 0xff


def first_stop_turn(data, build, count, group_size):
    enc, native = ENCODER[build], NATIVE_ENCODER[build]
    with completion_fixture(data, build, event_capacity=16) as (trace, flags, card, _, _, _):
        cpu = trace.cpu
        ring = prepare_encoder(trace, build, create_flags=False)
        service = CardPlaneUse(trace, flags, build, ring).service
        outer, inner = service.loops
        source, request = ARG + 0xd20, ARG + 0xd00
        trace.put(request, '3I', source, 1, 0)
        template = bytes(cpu.mem_read(card['slot'] + 0x18, 28))
        accepted, expected, appended, selected, groups, depths = [], [], [], [], [], []

        def enqueue_result(cpu, pc, width, unused):
            accepted.append(cpu.reg_read(R0))

        with code_hooks(trace, {enc.after_enqueue: enqueue_result}):
            for ordinal in range(count):
                # Reuse the same request and descriptor addresses. Each generation
                # gets distinct payload tags, copied through the real inlet.
                desc = bytearray(template)
                pack_into('<2I', desc, 20, *(a + ordinal * 0x1000000 for a in card['planes']))
                expected.append(ring_record(desc))
                cpu.mem_write(source, bytes(desc))
                trace.run(trace.s.submit, request)
        assert accepted == [1] * count
        trace.run(SITES[build].inlet_count, enc.queue, 0)
        assert cpu.reg_read(R0) == count
        select_task(trace, service.wait, service.tasks[2])
        enter(trace, SITES[build].request, service.wait.parked, service.stack[2], ())
        service.park(2, service.outer_reply, 4, 1)
        assert service.resume_to_park(0) == (outer[1], outer[2], 0x21)
        assert trace.unpack(AVC_ACTIVE, '2B') == (1, 1)
        start = trace.unpack(ring + 0x258, '2I')
        assert start == (28, 28)

        def observe(cpu, pc, width, unused):
            if pc == trace.s.adapter + 0x52:
                cursor = word(trace, ring + 0x258)
                assert cpu.reg_read(R0) == 1
                appended.append(bytes(cpu.mem_read(ring + cursor * 20, 20)))
            elif pc == native.consumer:
                assert cpu.reg_read(R1) == 0  # Ordinary depth gate, not a flush override.
            elif pc == enc.ring_depth_gate[1]:
                depths.append(cpu.reg_read(R4))
            elif pc == enc.ring_worker_take + 4:
                assert cpu.reg_read(R0) == 1
                selected.append(bytes(cpu.mem_read(cpu.reg_read(SP) + 0x30, 20)))
            elif pc == native.consumer + 0x104:
                bank = cpu.reg_read(R0)
                assert word(trace, bank) == group_size
                groups.append([trace.unpack(bank + 8 + 12 * i, '2I') for i in range(group_size)])
            else:
                raise AssertionError(f'unexpected encoder issue at {pc:#x}')

        points = (trace.s.adapter + 0x52, native.consumer, enc.ring_depth_gate[1],
                  enc.ring_worker_take + 4, native.consumer + 0x104, native.plane_writer,
                  native.command_issue)
        with code_hooks(trace, {**dict.fromkeys(points, observe),
                                **dict.fromkeys(enc.ring_locks, return_from_service)}):
            trace.put(service.timer_status, 'I', 1)
            enter(trace, service.irq_handler, STOP, TIMER_STACK, ())
            assert service.resume_to_park(0) == (service.reply, 0x10, 1)
            assert service.resume_to_park(1) == (inner[1], inner[2], 0x21)
            assert service.resume_to_park(0) == (outer[1], outer[2], 0x21)
        assert appended == expected
        full = count == group_size
        planes = [(unpack_from('<I', r, 4)[0], unpack_from('<I', r, 12)[0]) for r in expected]
        assert depths == ([count, 0] if full else [count])
        assert selected == (expected if full else []) and groups == ([planes] if full else [])
        assert wait_state(trace, flags, service.waits[2])['state'] == 2
        cursors = trace.unpack(ring + 0x258, '2I')
        assert cursors == ((start[0] + count) % 30, (start[1] + len(selected)) % 30)
        return dict(tagged_planes=planes, accepted=len(accepted), depths=depths,
                    selected=len(selected), grouped=groups, cursors=cursors)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without optimization to keep trace assertions enabled')
    data = load_master(args.master, args.build)
    size = threshold(data, args.build)
    assert 1 < size < 30
    results = [first_stop_turn(data, args.build, count, size) for count in (size - 1, size)]
    print(json.dumps(dict(build=args.build, sha256=BUILDS[args.build][0], threshold=size,
                          below=results[0], at_threshold=results[1]), indent=2))
    print(f'{args.build} PASS: first service turn with STOP armed, below versus at stock group size')
