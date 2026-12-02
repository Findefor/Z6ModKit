"""Replay the card task graph through its original AVC submission and consumer."""

from typing import NamedTuple

from unicorn.arm_const import UC_ARM_REG_R6 as R6, UC_ARM_REG_R9 as SB

from analyze_frame_producer import BASE, BUILDS
from trace_card_wait import CALL_ARGUMENT, CALLER, CARD_STACK, CARD_TASK, enter, replay, select_task
from trace_frame_identity import AVC
from trace_iip_completion import completion_fixture, wait_state
from trace_mipu_wait import (
    CTX, INFINITE, LR, R0, R1, R2, R4, R5, R7, R8, RAM, REGISTRATION, SITES, SP, STACK,
    WAIT, code_hooks, ensure_page, registers, return_from_service, watch_writes, word,
)


class GraphSites(NamedTuple):
    select_graph: tuple
    table: int
    list_init: int
    register_scheduler: tuple
    scheduler_handler: int
    scheduler_sleep: int
    start_lane: tuple
    activate: int
    constructors: tuple
    worker_constructor: int
    receiver: int
    worker: int
    construct: int
    dispatch: int
    complete: int


GRAPH_SITES = {
    'C1.70': GraphSites(
        (0x103d3584, 0x103d35a8), 0xc2ba8e98, 0x10370c00,
        (0x1024578c, 0x103a28b0, 0x103a28d4, 0x103a2890), 0x102456b6, 0x10245702,
        (0x10245848, 0x10245852), 0x103a28de, (0x1026bddc, 0x1026bef4, 0x1026be24),
        0x1029557a, 0x10295558, 0x1029a7d4, 0x102454b0, 0x1029a77c, 0x10245378),
    'C1.62': GraphSites(
        (0x103d2754, 0x103d2778), 0xc2ba8cec, 0x10370404,
        (0x10245650, 0x103a1b84, 0x103a1ba8, 0x103a1b64), 0x1024557a, 0x102455c6,
        (0x1024570c, 0x10245716), 0x103a1bb2, (0x1026bca0, 0x1026bdb8, 0x1026bce8),
        0x1029534e, 0x1029532c, 0x1029a5a8, 0x10245374, 0x1029a550, 0x1024523c),
}


class EncoderSites(NamedTuple):
    create_queue: tuple
    reset_queue: int
    heap_alloc: int
    mutex_init: int
    create_flags: int
    queue: int
    queue_storage: int
    enqueue: int
    after_enqueue: int
    consume: int
    ring_locks: tuple
    ring_depth_gate: tuple
    ring_worker_take: int


ENCODER = {
    'C1.70': EncoderSites(
        (0x10488a78, 0x10488a86), 0x10553852, 0x1034c1f0, 0x1035d164, 0x1035d32a,
        0xc1f58e04, 0xc1f3b728, 0x105538c2, 0x10488d0a, 0x104881de,
        (0x103deb78, 0x103deb5a), (0x104a46f6, 0x104a470e, 0x104a4804), 0x104a472e),
    'C1.62': EncoderSites(
        (0x10487ba8, 0x10487bb6), 0x1054fc8e, 0x1034b2cc, 0x1035c20c, 0x1035c3d2,
        0xc1f56384, 0xc1f38ca8, 0x1054fcfe, 0x10487e3a, 0x1048730e,
        (0x103ddca0, 0x103ddc82), (0x104a3826, 0x104a383e, 0x104a3934), 0x104a385e),
}
GRAPH, SCHEDULER, PARAMETER, SCHEDULER_TCB, OUTPUT = (
    RAM + n for n in (0x18000, 0x19000, 0x19500, 0x19600, 0x197c0))
START_NODE, AVC_NODE = 3, 5
GRAPH_COMMAND, LANE_ZERO = 0x43080001, 1
AVC_ACTIVE = 0xc181177c
# The original reader uses another task stack. Its two Y/C addresses remain
# unmapped throughout the replay.
AVC_STACK = RAM + 0x1c000


class CardDispatch:
    """Deliver original graph packets at the OS mailbox boundary."""

    def __init__(self, trace, flags, version):
        self.trace, self.flags, self.sites = trace, flags, GRAPH_SITES[version]
        self.os, self.wait = REGISTRATION[version], SITES[version]
        self.return_pc = self.sites.dispatch + 2
        self.activations, self.packets, self.calls, self.node_calls = [], [], [], []

    def prepare(self):
        trace, cpu, sites = self.trace, self.trace.cpu, self.sites
        cpu.mem_map(RAM + 0x16000, 0x4000)
        config = word(trace, CTX + 0x144)
        # Mode 0x12 selects the graph containing the caller from the previous
        # replay. Choose a cadence which admits the slot and leave the
        # alternate AVC transform disabled in both runs.
        trace.put(CTX + 0xd, 'B', 0x12)
        trace.put(CTX + 0x30, '2I', 1, 1)
        trace.put(CTX + 0x270, 'I', 1)
        trace.put(config + 0x4d6, 'B', 2)
        trace.put(config + 0x16bc, 'I', 1)
        trace.put(PARAMETER + 0x10, 'I', SCHEDULER)
        start, stop = sites.select_graph
        trace.run(start, stop=stop, regs=((R4, CTX), (R5, CALL_ARGUMENT), (R7, GRAPH),
                                          (R8, PARAMETER), (SB, 0)))
        assert trace.unpack(GRAPH, '2I') == (CALL_ARGUMENT, sites.table)
        assert trace.unpack(CALL_ARGUMENT + 4, '3I') == (0, SCHEDULER, CTX)

        # Begin at lane 0's pending card node. Firmware enters its normal
        # coordinator/worker path here and advances the cursor thereafter.
        for head in (GRAPH + 8, SCHEDULER + 0x2c, SCHEDULER + 0xb0):
            trace.run(sites.list_init, head)
        trace.run(sites.list_init + 0x18, GRAPH + 8, GRAPH)
        trace.put(GRAPH + 0x90, 'I', START_NODE)
        trace.run(sites.list_init + 0x5a, SCHEDULER + 0x2c, GRAPH + 8)
        trace.put(SCHEDULER_TCB + 0x2b, 'B', 1)

        setup, register, task_creation, self.scheduler_loop = sites.register_scheduler
        trace.run(setup, stop=register, regs=((R4, SCHEDULER), (R6, 0x077ff7ff), (R8, PARAMETER)))
        trace.advance(register, task_creation, thumb=True)
        assert registers(cpu, R0, R1, R2) == (SCHEDULER, self.scheduler_loop | 1, PARAMETER)
        assert trace.unpack(SCHEDULER + 0x24, '2I') == (sites.scheduler_handler | 1, 0x077ff7ff)
        self.scheduler_handle = word(trace, SCHEDULER + 0x20)
        assert self.flags.bits(self.scheduler_handle) == 0

        constructor = sites.worker_constructor
        for index, initializer in enumerate(sites.constructors, START_NODE):
            node = word(trace, sites.table + 4 * index)
            task = word(trace, node + 4)
            ensure_page(trace, task)
            trace.run(initializer, PARAMETER, stop=constructor + 0xe)
            assert registers(cpu, R4, R6) == (task, sites.worker | 1)
            trace.advance(constructor + 0x12, constructor + 0x18, thumb=True)
            assert word(trace, task + 0x24) == sites.worker | 1
            # A distinct modeled OS mailbox is bound to each native queue field.
            trace.put(task + 0x20, 'I', 0x200 + index)

    def observe(self, cpu, pc, width, unused):
        trace, sites = self.trace, self.sites
        if pc == sites.dispatch:
            index = word(trace, GRAPH + 0x90)
            operation = word(trace, GRAPH + 0x108)
            argument, target, table = registers(cpu, R0, R1, R2)
            assert argument == CALL_ARGUMENT and word(trace, argument + 0xc) == CTX
            assert target == word(trace, table + 12 * operation + 8)
            self.calls.append((pc, index, operation, argument, target, table))
        else:
            self.node_calls.append((pc, *registers(cpu, R0, R1, R2)))

    def run_node(self, index, stop):
        trace, cpu, sites = self.trace, self.trace.cpu, self.sites
        assert word(trace, GRAPH + 0x90) == index
        assert self.flags.bits(self.scheduler_handle) == LANE_ZERO
        select_task(trace, self.wait, SCHEDULER_TCB)
        enter(trace, self.scheduler_loop, self.os.os_send, GRAPH + 0x2000, (SCHEDULER,))
        _, svc, args, timeout = self.flags.calls[-1]
        assert (svc, args[:3], timeout) == (WAIT, (self.scheduler_handle, 0x077ff7ff, 0x21), INFINITE)
        assert self.flags.bits(self.scheduler_handle) == 0

        node = word(trace, sites.table + index * 4)
        task, table = word(trace, node + 4), word(trace, node + 0x14)
        queue, packet, sender_return = registers(cpu, R0, R1, LR)
        payload = trace.unpack(packet, '7I')
        assert queue == word(trace, task + 0x20)
        assert payload == (0, 2, packet, sites.complete | 1, GRAPH_COMMAND, GRAPH + 0xe4, GRAPH)
        assert trace.unpack(payload[5], '2I') == (CALL_ARGUMENT, table)
        assert self.node_calls[-1] == (sites.construct, GRAPH, 0, index)
        cpu.reg_write(R0, 0)
        trace.advance(sender_return & ~1, sites.scheduler_sleep, thumb=True)

        if index == START_NODE:
            task_tcb, stack = CARD_TASK, CARD_STACK
        else:
            worker_index = index - START_NODE - 1
            task_tcb = GRAPH + 0x400 + 0x100 * worker_index
            stack = RAM + 0x17000 + 0x1000 * worker_index
            trace.put(task_tcb + 0x2b, 'B', 1)
        select_task(trace, self.wait, task_tcb)
        enter(trace, sites.receiver, self.os.os_receive, stack, (task,))
        receive_queue, output, receiver_return = registers(cpu, R0, R1, LR)
        assert receive_queue == queue and trace.unpack(packet, '7I') == payload
        trace.put(output, 'I', packet)
        self.packets.append((index, task, queue, packet, output, payload))
        trace.advance(receiver_return & ~1, stop, thumb=True)

    def begin(self, entry):
        start, stop = self.sites.start_lane
        self.trace.run(start, stop=stop, regs=((SB, SCHEDULER),))
        self.run_node(START_NODE, entry)

    def continue_to_submit(self):
        trace, cpu, sites = self.trace, self.trace.cpu, self.sites
        trace.advance(self.return_pc, sites.activate, thumb=True)
        for next_index in range(START_NODE + 1, AVC_NODE + 1):
            assert registers(cpu, R0, R1) == (SCHEDULER, LANE_ZERO)
            assert self.node_calls[-1][:3] == (sites.complete, (next_index - 1) << 24, GRAPH)
            assert word(trace, GRAPH + 0x90) == next_index and self.flags.bits(self.scheduler_handle) == 0
            activation_call = (cpu.reg_read(LR) & ~1) - 4
            trace.advance(sites.activate, self.os.os_receive, thumb=True)
            assert self.flags.bits(self.scheduler_handle) == LANE_ZERO
            self.activations.append((activation_call, self.scheduler_handle, 0, LANE_ZERO, next_index))
            self.run_node(next_index, sites.activate if next_index < AVC_NODE else trace.s.submit)


def prepare_encoder(trace, version):
    sites, avc = ENCODER[version], AVC[version]
    ring = word(trace, avc.ring_take + 0x4c) + 0x5c
    index_heap = RAM + 0x1a000
    for address in (AVC_ACTIVE, sites.queue, sites.queue + 0x200, sites.queue_storage,
                    sites.queue_storage + 0xa00, ring, ring + 0x25c, word(trace, avc.wrapper + 0x116),
                    index_heap, AVC_STACK - 1):
        ensure_page(trace, address)
    blocks = iter((index_heap, index_heap + 0x300))

    def allocate_indices(cpu, pc, width, unused):
        assert registers(cpu, R0, R1) == (60 * 12, 0)
        cpu.reg_write(R0, next(blocks))
        return_from_service(cpu, pc, width, unused)

    # Native queue construction, payload allocator and array reset. The
    # kernel heap for the two index lists and uncontended mutexes are modeled.
    with code_hooks(trace, {sites.heap_alloc: allocate_indices, sites.mutex_init: return_from_service}):
        enter(trace, *sites.create_queue, STACK, ())
    trace.run(sites.reset_queue, sites.queue)
    trace.run(sites.create_flags, sites.queue - 0xc)
    trace.put(AVC_ACTIVE, 'B', 1)
    trace.put(ring + 0x258, '2I', 28, 28)
    return ring


def consume(trace, flags, version, slot, ring):
    cpu, sites, avc = trace.cpu, ENCODER[version], AVC[version]
    submit_call = (cpu.reg_read(LR) & ~1) - 4
    triple = trace.unpack(cpu.reg_read(R0), '3I')
    assert submit_call == trace.s.event_a8 + 0x52 and triple == (slot + 0x18, 1, 0)
    descriptor = bytes(cpu.mem_read(triple[0], 28))
    trace.advance(trace.s.submit, sites.enqueue, thumb=True)
    queue, lane, payload_at = registers(cpu, R0, R1, R2)
    packet = bytes(cpu.mem_read(payload_at, 32))
    assert (queue, lane, packet) == (sites.queue, 0, descriptor + bytes(4))
    trace.advance(sites.enqueue, sites.after_enqueue, thumb=True)
    accepted = cpu.reg_read(R0)
    assert accepted == 1
    # Successful insertion returns without setting the queue-full notification.
    # Preserve the emitted bytes across the modeled consumer task switch.
    trace.advance(sites.after_enqueue, submit_call + 4, thumb=True)
    handle = word(trace, queue - 0xc)
    assert flags.bits(handle) == 0
    avc_tcb = SCHEDULER_TCB + 0x100
    trace.put(avc_tcb + 0x2b, 'B', 1)
    select_task(trace, SITES[version], avc_tcb)
    adapter = trace.s.adapter
    depth_start, depth_branch, below_minimum = sites.ring_depth_gate
    with code_hooks(trace, dict.fromkeys(sites.ring_locks, return_from_service)):
        enter(trace, sites.consume, adapter, AVC_STACK, ())
        assert bytes(cpu.mem_read(cpu.reg_read(SP) + 0x28, 32)) == packet
        trace.advance(adapter, adapter + 0x4e, thumb=True)
        record_at = cpu.reg_read(R0)
        width, height, y, pitch_y, _, c, pitch_c, _ = trace.unpack(record_at, 'HHIHHIHH')
        active_w, active_h, crop = trace.unpack(slot + 0x22, '3H')
        assert (width, height) == (active_w, active_h) == (3840, 2160)
        assert pitch_y == pitch_c == 3984
        assert (y, c) == tuple(plane + crop for plane in trace.unpack(slot + 0x2c, '2I'))
        record = bytes(cpu.mem_read(record_at, 20))
        trace.advance(adapter + 0x4e, adapter + 0x52, thumb=True)
        assert cpu.reg_read(R0) == 1 and trace.unpack(ring + 0x258, '2I') == (29, 28)
        trace.run(depth_start, stop=depth_branch)
        depth = cpu.reg_read(R4)
        assert depth == 1
        trace.advance(depth_branch, below_minimum, thumb=True)

        # Diagnostic read of the record. The original worker's depth test
        # above skipped its own call to the ring reader with only one entry.
        trace.run(avc.ring_take, OUTPUT)
        assert cpu.reg_read(R0) == 1 and trace.unpack(ring + 0x258, '2I') == (29, 29)
        assert bytes(cpu.mem_read(OUTPUT, 20)) == record
    return {'submit_call': submit_call, 'submit': trace.s.submit, 'triple': triple,
            'queue': (queue, lane), 'queue_full_notification': (handle, flags.bits(handle)),
            'queue_packet_hex': packet.hex(),
            'queue_result': accepted, 'adapter': adapter, 'avc_record_hex': record.hex(),
            'image_size': (width, height), 'pitches': (pitch_y, pitch_c), 'crop': crop, 'avc_planes': (y, c),
            'ring': ring, 'ring_depth_test': (depth_branch, depth, 3, below_minimum, sites.ring_worker_take),
            'diagnostic_dequeue': avc.ring_take}


def run_case(data, version, missing_channel):
    with completion_fixture(data, version) as fixture:
        trace, flags, card, job, bank, _ = fixture
        dispatch = CardDispatch(trace, flags, version)
        dispatch.prepare()
        ring = prepare_encoder(trace, version)
        sites = dispatch.sites
        cadence, gates = [], {}
        cadence_entry = trace.s.event_a8 + 0x3c

        def capture_cadence(cpu, pc, width, unused):
            cadence.append((pc, *registers(cpu, R0, R1)))

        def capture_admission(cpu, pc, width, unused):
            argument = cpu.reg_read(R0)
            frame = word(trace, argument + 0xc)
            config = word(trace, frame + 0x144)
            gates.update(argument=argument, frame=frame, argument_4=word(trace, argument + 4),
                         argument_74=trace.unpack(argument + 0x74, 'B')[0], frame_30=word(trace, frame + 0x30),
                         frame_10=word(trace, frame + 0x10), config_2795=trace.unpack(config + 0x2795, 'B')[0])

        hooks = dict.fromkeys((sites.construct, sites.dispatch, sites.complete), dispatch.observe)
        hooks[cadence_entry] = hooks[cadence_entry + 4] = capture_cadence
        hooks[trace.s.event_a8] = capture_admission
        with code_hooks(trace, hooks):
            result = replay(fixture, version, True, missing_channel=missing_channel, card_dispatch=dispatch)
            # The dispatcher resumes the card callback and later graph nodes
            # in the same machine instance. Processor and payload state persist.
            with watch_writes(trace, card['ranges']) as slot_writes:
                dispatch.continue_to_submit()
                slot = card['slot']
                request = result['mailbox']['packet']
                original_input = result['mailbox']['words'][6]
                assert word(trace, original_input + 0x738) == word(trace, CTX + 0xa8) == slot
                assert word(trace, original_input + 0x7e8) == CTX
                assert trace.unpack(request, '8I') == result['mailbox']['words']
                assert trace.unpack(slot + 0x2c, '2I') == card['planes']
                active, = trace.unpack(bank + 0x1e0, 'H')
                bound_request = word(trace, bank + 0x28)
                assert active == int(missing_channel) and bound_request == (request if missing_channel else 0)
                final_wait = wait_state(trace, flags, result['job_wait']) if missing_channel else None
                assert final_wait == (result['job_after_channels'] if missing_channel else None)
                avc = consume(trace, flags, version, slot, ring)
        assert not slot_writes
        assert cadence[0][:3] == (cadence_entry, 2, 1) and cadence[1][:2] == (cadence_entry + 4, 1)
        assert gates == {'argument': CALL_ARGUMENT, 'frame': CTX, 'argument_4': 0, 'argument_74': 0,
                         'frame_30': 1, 'frame_10': 0, 'config_2795': 0}
        assert [row[1:3] for row in dispatch.calls] == [
            (3, 0), (3, 1), (3, 2), (4, 0), (4, 1), (5, 0), (5, 1), (5, 2)]
        assert dispatch.calls[0][4] == CALLER[version].entry | 1
        final_call = dispatch.calls[-1]
        assert final_call[:5] == (sites.dispatch, AVC_NODE, 2, CALL_ARGUMENT, trace.s.event_a8 | 1)
        source, dest, length, _ = trace.unpack(0x10034020, '4I')
        entry = final_call[-1] + 0x20
        assert dest <= entry < dest + length
        rom_entry = source + entry - dest
        assert word(trace, rom_entry) == trace.s.event_a8 | 1
        result['graph'] = {
            'control': GRAPH, 'scheduler': SCHEDULER, 'schedule_event': (
                dispatch.scheduler_handle, flags.object(dispatch.scheduler_handle)),
            'graph_table': sites.table, 'event_a8_entry_rom_ram': (rom_entry, entry),
            'packets': dispatch.packets, 'dispatcher_calls': dispatch.calls,
            'native_constructor_and_completion_args': dispatch.node_calls,
            'activations': dispatch.activations, 'admission_fields': gates, 'cadence': cadence,
        }
        result['at_submit'] = {'request': request, 'card_input': original_input, 'job': job,
                               'slot': slot, 'planes': card['planes'], 'active_jobs': active,
                               'bound_request': bound_request, 'job_wait': final_wait,
                               'remembered_input_y': word(trace, result['field']),
                               'slot_and_pool_writes_after_wait': slot_writes}
        assert result['at_submit']['remembered_input_y'] == 0
        result['avc'] = avc
        return result


def inspect_card_avc(data, version):
    complete = run_case(data, version, False)
    missing = run_case(data, version, True)
    for field in ('mailbox', 'card_wait', 'job_wait', 'graph', 'avc'):
        assert complete[field] == missing[field], field
    return {'source_sha256': BUILDS[version][0], 'load_base': BASE,
            'all_channel_statuses': complete, 'missing_channel_0x38': missing}
