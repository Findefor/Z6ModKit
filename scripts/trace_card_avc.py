"""Replay the card task graph through its original AVC submission and consumer."""

from contextlib import contextmanager
from typing import NamedTuple

from unicorn.arm_const import UC_ARM_REG_R6 as R6, UC_ARM_REG_R9 as SB

from analyze_frame_producer import BASE, BUILDS, CFG, PIXELS
from trace_card_wait import CALL_ARGUMENT, CALLER, CARD_STACK, CARD_TASK, enter, replay, select_task
from trace_card_format import ALLOCATOR
from trace_frame_identity import AVC
from trace_iip_completion import F1, completion_fixture, parked_wait, register_card_receiver, wait_state
from trace_mipu_wait import (
    CTX, INFINITE, LR, R0, R1, R2, R4, R5, R7, R8, RAM, REGISTRATION, SITES, SP, STACK,
    WAIT, TIMEOUT, IP, R3, SURFACES, VIDEO, code_hooks, ensure_page, initialise_card_templates,
    prepare_job, registers, return_from_service, watch_writes, word,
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
        self.version = version
        self.terminal_mailbox = None
        self.os, self.wait = REGISTRATION[version], SITES[version]
        self.return_pc = self.sites.dispatch + 2
        self.graph, self.argument, self.frame = GRAPH, CALL_ARGUMENT, CTX
        self.activations, self.packets, self.calls, self.node_calls = [], [], [], []

    def prepare(self, final_constructor=None):
        self.prepare_scheduler(final_constructor)
        self.attach(GRAPH, CALL_ARGUMENT, CTX, 1)

    def attach(self, graph, argument, frame, cadence, *, allocate_graph=False):
        trace, cpu, sites = self.trace, self.trace.cpu, self.sites
        self.graph, self.argument, self.frame = graph, argument, frame
        config = word(trace, frame + 0x144)
        # Mode 0x12 selects the graph containing the caller from the previous
        # replay. Choose a cadence which admits the slot and leave the
        # alternate AVC transform disabled in both runs.
        trace.put(frame + 0xd, 'B', 0x12)
        trace.put(frame + 0x30, '2I', 1, cadence)
        trace.put(frame + 0x270, 'I', 1)
        trace.put(config + 0x4d6, 'B', 2)
        trace.put(config + 0x16bc, 'I', 1)
        start, stop = sites.select_graph
        if allocate_graph:
            # At the established incoming-frame checkpoint, let the controller
            # allocate its own graph and 0x3e44-byte argument from the modeled heap.
            blocks = iter(((0x2cc, graph), (0x3e44, argument)))

            def allocate(cpu, pc, width, unused):
                size, location = next(blocks)
                assert registers(cpu, R0, R1, R2) == (size, 0, 0x40) and location % 0x40 == 0
                cpu.reg_write(R0, location)
                return_from_service(cpu, pc, width, unused)

            aligned_heap = ENCODER[self.version].heap_alloc + 0x12
            with code_hooks(trace, {aligned_heap: allocate}):
                trace.run(start - 0x22, stop=stop, regs=((R4, frame), (R6, PARAMETER), (SB, 0)))
            assert next(blocks, None) is None
        else:
            trace.run(start, stop=stop, regs=((R4, frame), (R5, argument), (R7, graph),
                                              (R8, PARAMETER), (SB, 0)))
        assert trace.unpack(graph, '2I') == (argument, sites.table)
        assert trace.unpack(argument + 4, '3I') == (0, SCHEDULER, frame)

        # Begin at lane 0's pending card node. Firmware enters its normal
        # coordinator/worker path here and advances the cursor thereafter.
        trace.run(sites.list_init, graph + 8)
        trace.run(sites.list_init + 0x18, graph + 8, graph)
        trace.put(graph + 0x90, 'I', START_NODE)
        trace.run(sites.list_init + 0x5a, SCHEDULER + 0x2c, graph + 8)

    def prepare_scheduler(self, final_constructor=None):
        trace, cpu, sites = self.trace, self.trace.cpu, self.sites
        cpu.mem_map(RAM + 0x16000, 0x4000)
        trace.put(PARAMETER + 0x10, 'I', SCHEDULER)
        for head in (SCHEDULER + 0x2c, SCHEDULER + 0xb0):
            trace.run(sites.list_init, head)
        trace.put(SCHEDULER_TCB + 0x2b, 'B', 1)

        setup, register, task_creation, self.scheduler_loop = sites.register_scheduler
        trace.run(setup, stop=register, regs=((R4, SCHEDULER), (R6, 0x077ff7ff), (R8, PARAMETER)))
        trace.advance(register, task_creation, thumb=True)
        assert registers(cpu, R0, R1, R2) == (SCHEDULER, self.scheduler_loop | 1, PARAMETER)
        assert trace.unpack(SCHEDULER + 0x24, '2I') == (sites.scheduler_handler | 1, 0x077ff7ff)
        self.scheduler_handle = word(trace, SCHEDULER + 0x20)
        assert self.flags.bits(self.scheduler_handle) == 0

        constructor = sites.worker_constructor
        constructors = sites.constructors + ((final_constructor,) if final_constructor else ())
        for index, initializer in enumerate(constructors, START_NODE):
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
            index = word(trace, self.graph + 0x90)
            operation = word(trace, self.graph + 0x108)
            argument, target, table = registers(cpu, R0, R1, R2)
            assert argument == self.argument and word(trace, argument + 0xc) == self.frame
            assert target == word(trace, table + 12 * operation + 8)
            self.calls.append((pc, index, operation, argument, target, table))
        else:
            self.node_calls.append((pc, *registers(cpu, R0, R1, R2)))

    def send_node(self, index):
        trace, cpu, sites = self.trace, self.trace.cpu, self.sites
        assert word(trace, self.graph + 0x90) == index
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
        assert payload == (0, 2, packet, sites.complete | 1, GRAPH_COMMAND, self.graph + 0xe4, self.graph)
        assert trace.unpack(payload[5], '2I') == (self.argument, table)
        assert self.node_calls[-1] == (sites.construct, self.graph, 0, index)
        if queue == self.terminal_mailbox:
            trace.advance(self.os.os_send, sender_return & ~1, thumb=True)
            assert cpu.reg_read(R0) == 0
        else:
            cpu.reg_write(R0, 0)
        trace.advance(sender_return & ~1, sites.scheduler_sleep, thumb=True)
        return task, queue, packet, payload

    def run_node(self, index, stop):
        trace, cpu, sites = self.trace, self.trace.cpu, self.sites
        task, queue, packet, payload = self.send_node(index)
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
        if queue == self.terminal_mailbox:
            trace.advance(self.os.os_receive, receiver_return & ~1)
            assert cpu.reg_read(R0) == 0 and word(trace, output) == packet
        else:
            trace.put(output, 'I', packet)
        self.packets.append((index, task, queue, packet, output, payload))
        trace.advance(receiver_return & ~1, stop, thumb=True)

    def begin(self, entry):
        start, stop = self.sites.start_lane
        self.trace.run(start, stop=stop, regs=((SB, SCHEDULER),))
        self.run_node(START_NODE, entry)

    def continue_to_submit(self):
        trace, sites = self.trace, self.sites
        trace.advance(self.return_pc, sites.activate, thumb=True)
        for next_index in range(START_NODE + 1, AVC_NODE + 1):
            self.activate_next(next_index)
            self.run_node(next_index, sites.activate if next_index < AVC_NODE else trace.s.submit)

    def activate_next(self, index):
        trace, cpu, sites = self.trace, self.trace.cpu, self.sites
        assert registers(cpu, R0, R1) == (SCHEDULER, LANE_ZERO)
        assert self.node_calls[-1][:3] == (sites.complete, (index - 1) << 24, self.graph)
        assert word(trace, self.graph + 0x90) == index and self.flags.bits(self.scheduler_handle) == 0
        activation_call = (cpu.reg_read(LR) & ~1) - 4
        trace.advance(sites.activate, self.os.os_receive, thumb=True)
        assert self.flags.bits(self.scheduler_handle) == LANE_ZERO
        self.activations.append((activation_call, self.scheduler_handle, 0, LANE_ZERO, index))


def prepare_encoder(trace, version, *, create_flags=True):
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
    if create_flags:
        trace.run(sites.create_flags, sites.queue - 0xc)
        trace.put(AVC_ACTIVE, 'B', 1)  # Legacy single-submit checkpoint.
    else:
        assert trace.unpack(AVC_ACTIVE, 'B') == (0,)
    trace.put(ring + 0x258, '2I', 28, 28)
    return ring


def enqueue_slot(trace, version, slot):
    cpu, sites = trace.cpu, ENCODER[version]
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
    return submit_call, triple, packet, accepted


def consume(trace, flags, version, slot, ring):
    cpu, sites, avc = trace.cpu, ENCODER[version], AVC[version]
    submit_call, triple, packet, accepted = enqueue_slot(trace, version, slot)
    queue, lane = sites.queue, 0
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


class SeriesSites(NamedTuple):
    pool_init: int
    mode_switch: int
    mode_12: int
    backing_lookup: int
    configured: int
    populate: int
    backing_table_literal: int
    register_notification: int
    register_forward: int
    last_worker: int
    last_flag_create: int
    last_flag_array: int
    mailbox_free_init: int
    create_mailbox: int
    controller_gate: int


SERIES = {
    'C1.70': SeriesSites(0x10263ff4, 0x10266a5c, 0x10266c34, 0x10266c5e, 0x10266cc8,
                         0x10266d14, 0x1029a0ac, 0x103d0254, 0x10324c08, 0x1026bdc4,
                         0x10263c6e, 0xc235e0c0, 0x10112170, 0x103a6a64, 0x103d349e),
    'C1.62': SeriesSites(0x10263eb8, 0x10266920, 0x10266af8, 0x10266b22, 0x10266b8c,
                         0x10266bd8, 0x10299e80, 0x103cf424, 0x10324294, 0x1026bc88,
                         0x10263b32, 0xc235b480, 0x1011213c, 0x103a5d38, 0x103d266e),
}


def prepare_series_pool(trace, version):
    initialise_card_templates(trace)
    sites, avc, surface = SERIES[version], AVC[version], SURFACES[version]
    acquire = surface.frame_source + 0x80
    trace.run(acquire, stop=acquire + 4)
    pool = trace.cpu.reg_read(R1)
    resource = word(trace, sites.backing_table_literal) + 0x2f70 * 0x2c
    resource_table = word(trace, trace.s.slot + 0x3a)
    for address in (pool, pool + 0x1cf, word(trace, trace.s.pooled + 0x264),
                    word(trace, trace.s.pooled + 0x268), resource, resource + 0x2f6c,
                    resource_table, resource_table + 0x38 * 0x2c):
        ensure_page(trace, address)
    heap = RAM + 0x30000
    trace.cpu.mem_map(heap, 0x10000)

    def allocate(cpu, pc, width, unused):
        nonlocal heap
        size, arena = registers(cpu, R0, R1)
        assert size in (8, 0x14, 0x68, 0xf0 * 12) and arena == 0
        cpu.reg_write(R0, heap)
        heap += (size + 7) & ~7
        assert heap < RAM + 0x3f000
        return_from_service(cpu, pc, width, unused)

    locks = dict.fromkeys((trace.s.copy - 0x2c, trace.s.copy - 0x32), return_from_service)
    seeded = []

    def observe(cpu, pc, size, unused):
        slot, index, owner = registers(cpu, R0, R1, R2)
        assert owner == pool and index == len(seeded)
        seeded.append((slot, index, trace.unpack(slot + 0x2c, '2I')))

    with code_hooks(trace, {**locks, surface.heap_alloc: allocate, avc.seed_slot: observe}):
        # Reuse the reference's synthetic source/HDMI descriptors. Its scratch
        # card pointer is never admitted to this pool or passed to a request.
        trace.put(trace.pool_table + 4 * 0x2c, 'I', PIXELS)
        mode, kind, args, *_ = prepare_job(trace, VIDEO[version], 1, 0, 0)
        assert (mode, kind) == (0x10, 0x0a)
        trace.put(CTX + 0xa8, 'I', 0)
        trace.put(CTX + 0xd, 'B', 0x12)
        trace.put(CFG + 0x4d5, '2B', 2, 2)
        trace.cpu.reg_write(SP, STACK)
        trace.advance(sites.pool_init, sites.pool_init + 10, thumb=True)
        assert word(trace, pool + 0x18) == 0
        # Check the switch independently; omit unrelated auxiliary pools in
        # the selected case, then execute its card-backing and fill windows.
        trace.run(sites.mode_switch, stop=sites.mode_12, regs=((R4, CTX),))
        trace.run(sites.backing_lookup, stop=sites.configured, regs=((R4, CTX),))
        assert trace.cpu.reg_read(R0) == 1
        trace.cpu.reg_write(R4, CTX)
        trace.advance(sites.populate, sites.populate + 8, thumb=True)
        assert word(trace, pool + 0x18) == len(seeded) == 30
        assert len({pair for _, _, pair in seeded}) == len(seeded)
    # Bootstrap the original IIP port limits once; no probe claims ports
    # before the receiver, so no reset is needed between requests.
    allocator = ALLOCATOR[version]
    ensure_page(trace, word(trace, allocator + 0x428))
    trace.run(allocator - 0x4f8, stop=allocator - 0x474)
    return dict(pool=pool, list=args[0], seeded=seeded)


def prepare_terminal_worker(trace, flags, version, dispatch):
    sites, wait = SERIES[version], SITES[version]
    # The post-submit event calls two registered pointers. Both are taken
    # from the real callers' literals and installed through their setters.
    trace.run(sites.register_notification, stop=sites.register_notification + 6)
    trace.run(sites.register_forward, stop=sites.register_forward + 6)
    trace.run(sites.last_flag_create, stop=sites.last_flag_create + 10,
              regs=((R4, sites.last_flag_array), (R8, 3)))
    group = word(trace, sites.last_flag_array + 12)
    assert flags.bits(group) == 0

    # Later frames can send node 6 packets while its worker waits. One real
    # kernel mailbox suffices; its native linked message chain proves whether
    # later graph packets were actually accepted at that point.
    table = word(trace, word(trace, word(trace, 0x10100024) + 0x3c) + 0x1bc)
    for selector in (0x80320100, 0x80340200, 0x80350300):  # create, send, receive
        flags.services[selector] = word(trace, table + 4 * ((selector >> 16) - 0x10000))
    mailbox = RAM + 0x3f000
    state = wait.pool_state + 0x28
    trace.put(wait.names + 0x1c, 'I', RAM + 0x2c00)
    trace.put(state, '2I', 1, mailbox)
    trace.cpu.reg_write(R0, mailbox)
    trace.cpu.reg_write(R4, state)
    trace.advance(sites.mailbox_free_init, sites.mailbox_free_init + 0x50)
    task = word(trace, word(trace, dispatch.sites.table + 24) + 4)
    trace.run(sites.create_mailbox, task + 0x20)
    dispatch.terminal_mailbox = word(trace, task + 0x20)
    assert dispatch.terminal_mailbox == word(trace, mailbox + 8) == 0x1000001
    return group, mailbox


def run_request_series(data, version, missing_target, prepare_service, target_ordinal=3, *,
                       prepare_input=None, probe_after_third=None):
    with completion_fixture(data, version, prepare_card=prepare_series_pool, event_capacity=16) as fixture:
        trace, flags, source, job, bank, driver = fixture
        cpu, wait, sites = trace.cpu, SITES[version], SERIES[version]
        # Run the omitted upstream controller check on the incoming mode before
        # instantiating any graph. This branch reads the original controller and
        # writes only CPU registers. Preserve the production replay's context.
        context = cpu.context_save()
        gate = sites.controller_gate
        trace.run(gate, stop=gate + 0x18, regs=((R4, CTX),))
        controller = cpu.reg_read(R6)
        state, mode = trace.unpack(controller + 1, '2B')
        incoming_mode, = trace.unpack(CTX + 0xd, 'B')
        result = cpu.reg_read(R5)
        assert (state, mode, incoming_mode, result) == (0, 0, 0x12, 0)
        prefix = dict(gate=gate, controller=controller, state=state, mode=mode,
                      frame_mode=incoming_mode, rejected_at=gate + 0x18, result=result)
        cpu.context_restore(context)
        dispatch = CardDispatch(trace, flags, version)
        dispatch.prepare_scheduler(sites.last_worker)
        ring = prepare_encoder(trace, version, create_flags=False)
        service = prepare_service(trace, flags, version, ring)
        terminal_flag, mailbox = prepare_terminal_worker(trace, flags, version, dispatch)
        receiver = register_card_receiver(trace, version)
        pool = source['pool']
        input_surface, hdmi = word(trace, CTX + 0x94), word(trace, CTX + 0xa0)
        acquire = SURFACES[version].frame_source + 0x80
        graph_sites = dispatch.sites
        caller = CALLER[version]
        input_setup = prepare_input(trace, flags, version) if prepare_input is not None else None
        assert target_ordinal in (3, 6)
        rows, pending, blocked = [], [], None
        tail_wait = tail_context = None
        retries = []
        trace.cpu.mem_map(RAM + 0x40000, 0x20000)
        with code_hooks(trace, dict.fromkeys((graph_sites.construct, graph_sites.dispatch, graph_sites.complete),
                                              dispatch.observe)):
            for ordinal in range(1, 7):
                if ordinal == 4 and probe_after_third is not None:
                    # At this boundary the third card wait and final graph
                    # notification have run. No fourth fixture graph or slot
                    # exists. Both previous-job states enter the same probe.
                    previous = rows[-1]
                    assert target_ordinal == previous['ordinal'] == 3
                    owner = word(trace, bank + 0x28)
                    active, = trace.unpack(bank + 0x1e0, 'H')
                    assert (active, owner) == (int(missing_target), previous['request'] if missing_target else 0)
                    assert word(trace, caller.input_job + 0x738) == previous['slot']
                    prior = dict(request=previous['request'], slot=previous['slot'], input=caller.input_job,
                                 owner=owner, active=active, channel_bits=previous['channel_state']['bits'],
                                 saved_y=word(trace, result['field']))
                    if missing_target:
                        prior['parked'] = wait_state(trace, flags, parked_job)
                        assert prior['parked'] == previous['job_state']
                    card_calls = []

                    def observe_card_call(cpu, pc, width, unused):
                        card_calls.append(pc)

                    sites_to_watch = (caller.entry, caller.slot_into_job, caller.sender_call)
                    with code_hooks(trace, dict.fromkeys(sites_to_watch, observe_card_call)):
                        observation = probe_after_third(trace, flags, version)
                    assert not card_calls
                    inputs = [{k: row[k] for k in ('ordinal', 'frame', 'source_planes', 'slot', 'planes', 'request')}
                              for row in rows]
                    return dict(input_setup=input_setup, previous=prior, observation=observation,
                                prior_inputs=inputs, watched_card_calls=sites_to_watch, card_calls=card_calls,
                                owner_after=word(trace, bank + 0x28),
                                slot_after=word(trace, caller.input_job + 0x738))
                # Incoming frame, source and pending lane 0 node 3 are the
                # same upstream fixture boundary as the single-request replay.
                frame = RAM + 0x40000 + (ordinal - 1) * 0x5000
                graph, argument = frame + 0x800, frame + 0x1000
                for field, value in ((0, ordinal), (0x94, input_surface), (0xa0, hdmi), (0x144, CFG)):
                    trace.put(frame + field, 'I', value)
                dispatch.attach(graph, argument, frame, ordinal, allocate_graph=True)
                trace.run(acquire - 0x22, stop=acquire + 0x1a, regs=((R4, frame),))
                slot = word(trace, frame + 0xa8)
                index = word(trace, slot + 8)
                planes = trace.unpack(slot + 0x2c, '2I')
                assert source['seeded'][ordinal - 1] == (slot, index, planes)
                storage, = trace.unpack(slot + 4, 'I')
                base, length = trace.unpack(storage, '2I')
                source_planes = trace.unpack(input_surface + 0x2c, '2I')
                assert base == PIXELS + index * length and length == 0xc6cc00
                assert base <= planes[0] < planes[1] < base + length <= min(source_planes)
                assert word(trace, pool + 0x78) == 1
                if rows and rows[-1]['active_jobs']:
                    # The next snapshot would clear the still-bound request's
                    # input. Stop at its actual clear call with the original
                    # arguments, retaining the target bank and parked waiter.
                    last = rows[-1]
                    input_bank = caller.input_job
                    assert trace.unpack(last['request'] + 0x18, 'I') == (input_bank,)
                    dispatch.begin(caller.entry)
                    trace.advance(caller.entry, trace.s.clear, thumb=True)
                    dst, size = registers(cpu, R0, R1)
                    assert (dst, size) == (input_bank + 4, 0x784)
                    assert word(trace, input_bank + 0x738) == last['slot']
                    assert word(trace, bank + 0x28) == last['request']
                    assert wait_state(trace, flags, parked_job) == last['job_state']
                    clear_call = (cpu.reg_read(LR) & ~1) - 4
                    first_old = trace.unpack(dst, '4I')
                    trace.advance(trace.s.clear, trace.s.clear + 0x10, thumb=True)
                    assert cpu.reg_read(R0) == dst and registers(cpu, R2, R3, IP, LR) == (0, 0, 0, 0)
                    assert any(first_old) and trace.unpack(dst, '4I') == first_old
                    blocked = dict(ordinal=ordinal, frame=frame, slot=slot, planes=planes,
                                   call=clear_call, clear=(dst, size), first_store=trace.s.clear + 0x10,
                                   first_old=first_old, first_new=(0, 0, 0, 0),
                                   input_slot=(input_bank + 0x738, last['slot'], 0),
                                   bound_request=last['request'])
                    break
                card = dict(slot=slot, planes=planes, list=source['list'],
                            release_offsets=(0x70, 0x74, 0x78, 0x84),
                            ranges=((slot, 0x68), (pool, 0xf4), (frame + 0xa8, 4)))
                target = ordinal == target_ordinal
                missing = target and missing_target
                result = replay((trace, flags, card, job, bank, driver), version, True,
                                missing_channel=missing, card_dispatch=dispatch, receiver=receiver,
                                reset_probe_claims=False)
                dispatch.continue_to_submit()
                submit_pc, triple, packet, accepted = enqueue_slot(trace, version, slot)
                request = result['mailbox']['packet']
                parked_job = result['job_wait']
                assert word(trace, caller.input_job + 0x738) == slot
                assert word(trace, caller.input_job + 0x7e8) == frame
                assert word(trace, request + 0x18) == caller.input_job
                assert word(trace, bank + 0x28) == (request if missing else 0)
                assert trace.unpack(bank + 0x1e0, 'H') == (int(missing),)
                row = dict(ordinal=ordinal, target=target, frame=frame, graph=graph, slot=slot,
                           slot_index=index, planes=planes, crop=trace.unpack(slot + 0x26, 'H')[0],
                           request=request, input=caller.input_job, iip_job=job,
                           source_planes=source_planes, mailbox_words=result['mailbox']['words'],
                           channel_status=next(e['new'] for e in result['fixture_mailbox_and_mmio']
                                               if e['phase'] == 'IIP channel IRQ' and e['address'] == 0x2010001c),
                           channel_state=result['job_after_channels'], deadline=result['card_deadline'],
                           f1=[(site, regs[:2]) for site, regs in result['firmware_registers_r0_r1_r4_r5_r7_r8']
                               if site == F1[version].completion_call],
                           job_state=wait_state(trace, flags, parked_job) if missing else None,
                           active_jobs=int(missing), card_result=result['card_wrapper_result'],
                           submit=(submit_pc, triple, accepted), packet_hex=packet.hex())
                rows.append(row)
                row['avc'] = service.turn(row)
                if tail_wait is not None:
                    context = cpu.context_save()
                    current = word(trace, wait.current)
                    expired = wait_state(trace, flags, tail_wait)
                    assert (expired['state'], expired['result']) == (1, TIMEOUT)
                    select_task(trace, wait, tail_wait['task'])
                    cpu.context_restore(tail_context)
                    # The callback retries the first frame's node, even while
                    # the coordinator is dispatching later frame arguments.
                    dispatch.graph, dispatch.argument, dispatch.frame = first_graph
                    trace.advance(wait.restore_wait, wait.parked)
                    dispatch.graph, dispatch.argument, dispatch.frame = graph, argument, frame
                    tail_wait = parked_wait(trace, flags, terminal_flag, 2, 0,
                                            task=tail_wait['task'], timeout=5)
                    tail_context = cpu.context_save()
                    retries.append((ordinal, expired, wait_state(trace, flags, tail_wait)))
                    trace.on_irq_stack(wait.unlock, wait.lock, thumb=False)
                    cpu.context_restore(context)
                    select_task(trace, wait, current)
                if ordinal == 6:
                    break

                trace.advance(submit_pc + 4, graph_sites.activate, thumb=True)
                dispatch.activate_next(6)
                if ordinal == 1:
                    # Keep this finite wait live. Subsequent card runs advance
                    # the kernel clock; only the terminal receiver owns its
                    # stack. No later graph re-enters this parked receiver.
                    context = cpu.context_save()
                    dispatch.run_node(6, wait.parked)
                    first_graph = (graph, argument, frame)
                    final_task = GRAPH + 0x600
                    tail_wait = parked_wait(trace, flags, terminal_flag, 1 << ordinal, 0,
                                            task=final_task, timeout=5)
                    tail_context = cpu.context_save()
                    trace.on_irq_stack(wait.unlock, wait.lock, thumb=False)
                    cpu.context_restore(context)
                    select_task(trace, wait, SCHEDULER_TCB)
                else:
                    _, _, packet_address, _ = dispatch.send_node(6)
                    pending.append(packet_address)
                cursor = word(trace, mailbox + 0x14)
                for address in pending:
                    assert cursor == address
                    cursor = word(trace, cursor)
                assert cursor == 0
        assert len({row['planes'] for row in rows}) == len(rows)
        return dict(controller_prefix=prefix, requests=rows, blocked=blocked, pool=pool,
                    created_slots=len(source['seeded']),
                    terminal_wait=tail_wait, terminal_final_state=wait_state(trace, flags, tail_wait),
                    terminal_retries=retries, terminal_mail_queue=pending,
                    registration=getattr(service, 'registration', None))


class InputSupplierSites(NamedTuple):
    producer: int
    take_work: int
    work: int
    ready: int
    callbacks: int
    register_literal: int
    register_callback: int
    dispatcher: int
    semaphore_pool_init: int
    semaphore_init_call: int
    read_ready: int
    dispatch_frame: int
    capture: int
    session: int
    capture_lock_init: int
    mask_lock_init: int
    capture_event: int
    capture_feeder: int
    mask_event: int
    publish: int


INPUT_SUPPLIER = {
    'C1.70': InputSupplierSites(0x10234dda, 0x1022dc7c, 0xc25db254, 0xc25dad04,
                                0xc1887db0, 0x10324bd8, 0x10232b3e, 0x10323dc6,
                                0x1010df40, 0x1023292e, 0x10234e22, 0x10234f52,
                                0xc23dc9cc, 0xc1868bf0, 0x10324aea, 0x10324b44,
                                0x1031de54, 0x1031a28a, 0x1031900c, 0x10234b24),
    'C1.62': InputSupplierSites(0x10234d1a, 0x1022dbac, 0xc25d8594, 0xc25d8044,
                                0xc1887930, 0x10324264, 0x10232a7e, 0x10323452,
                                0x1010df0c, 0x1023286e, 0x10234d62, 0x10234e92,
                                0xc23d9d2c, 0xc1868770, 0x10324176, 0x103241d0,
                                0x1031d4e0, 0x10319916, 0x10318698, 0x10234a64),
}
SUPPLIER_STACK = RAM + 0xa1000


def prepare_input_supplier(trace, flags, version, *, extra_semaphores=0):
    """Initialize the supplier and feeder locks and the stock frame callback."""
    from analyze_frame_producer import STOP

    sites, kernel = INPUT_SUPPLIER[version], SITES[version]
    cpu = trace.cpu
    saved = cpu.context_save()
    ensure_page(trace, SUPPLIER_STACK - 1)
    storage = SUPPLIER_STACK + 0x1000
    for address in (sites.work, sites.ready - 0x20, sites.ready + 0x20, sites.callbacks, sites.session, sites.capture, storage):
        ensure_page(trace, address)
    # This producer serializes the work-list access using an atomic counter
    # and a kernel semaphore. Boot-time storage serves three real locks for
    # the work queue and its two producers. It contains no work records.
    lock = sites.callbacks + 0xa8
    locks = ((lock, sites.semaphore_init_call), (sites.session + 0x198, sites.capture_lock_init),
             (sites.session + 0x138, sites.mask_lock_init))
    if not any(word(trace, field) for field, setup in locks):
        pool = kernel.pool_state - 0x5c
        assert trace.unpack(pool, '2I') == (0, 0) and word(trace, kernel.names + 12) == 0
        capacity = len(locks) + extra_semaphores
        assert extra_semaphores >= 0 and capacity * (0x24 + 4) <= 0x1000
        trace.put(pool, '2I', capacity, storage)
        trace.put(kernel.names + 12, 'I', storage + capacity * 0x24)
        table = word(trace, word(trace, word(trace, 0x10100024) + 0x3c) + 0x1bc)
        for selector in (0x80220100, 0x80240200, 0x80250300):
            flags.services[selector] = word(trace, table + 4 * ((selector >> 16) - 0x10000))
        cpu.reg_write(R0, storage)
        cpu.reg_write(R4, pool)
        trace.advance(sites.semaphore_pool_init, sites.semaphore_pool_init + 0x50)
        for index, (field, setup) in enumerate(locks):
            enter(trace, setup, setup + 10, SUPPLIER_STACK, ())
            assert word(trace, field) == word(trace, storage + 0x24 * index + 8) == 0x1000001 + index
    assert all(word(trace, field) and word(trace, field + 4) == 0xffffffff for field, setup in locks)
    # Execute the startup caller's literal load, then its tail-called setter.
    # The intervening instruction pops the caller's frame, not callback data.
    enter(trace, sites.register_literal, sites.register_literal + 2, SUPPLIER_STACK, ())
    target = cpu.reg_read(R0)
    assert target == sites.dispatcher | 1
    enter(trace, sites.register_callback, STOP, SUPPLIER_STACK, (target,))
    assert word(trace, sites.callbacks + 0x14) == target
    cpu.context_restore(saved)
    return dict(semaphore=lock, handle=word(trace, lock), callback_field=sites.callbacks + 0x14,
                callback=target)


def probe_input_supplier(trace, flags, version):
    """Ask the stock 0x041A0009 supplier for a frame with its live lists."""
    from analyze_frame_producer import STOP

    s = INPUT_SUPPLIER[version]
    cpu = trace.cpu
    context = cpu.context_save()
    assert word(trace, s.callbacks + 0xa8) != 0 and word(trace, s.callbacks + 0x14) == s.dispatcher | 1
    mask = s.callbacks - 0x24
    lists = {'work': s.work, 'pending': s.ready - 0x20, 'ready': s.ready, 'selected': s.ready + 0x20}

    def snapshot():
        result = {}
        for name, address in lists.items():
            head, tail, count = trace.unpack(address, '3I')
            assert bool(head) == bool(tail) == bool(count)
            result[name] = dict(address=address, head=head, tail=tail, count=count,
                                first=word(trace, head + 8) if head else 0,
                                last=word(trace, tail + 8) if tail else 0)
        return result

    # Observe the missing producers separately. The zero-mask control adds no
    # event. The session callback may decline before the secondary producer;
    # the independent call to that producer tests its real capture-tail guard.
    capture_input = trace.unpack(s.capture, '3I')
    upstream = dict(capture_queue=(s.capture, capture_input), session=s.session,
                    work_and_frame=trace.unpack(s.session - 8, '2I'),
                    event_mask=word(trace, s.session + 0x7c),
                    capture_session_count=word(trace, s.session + 0x30))
    prior_lists = snapshot()
    observed = []

    def feeder_event(c, pc, width, unused):
        observed.append((pc, c.reg_read(R0)))

    feeder_sites = (s.mask_event + 0xaa, s.mask_event + 0xc4, s.capture_event + 0x20,
                    s.capture_feeder + 0x18, s.publish)
    with code_hooks(trace, dict.fromkeys(feeder_sites, feeder_event)):
        enter(trace, s.mask_event, STOP, SUPPLIER_STACK, (0,))
        enter(trace, s.capture_event, STOP, SUPPLIER_STACK, ())
        if upstream['capture_session_count'] == 0 and capture_input == (0, 0, 0):
            enter(trace, s.capture_feeder, STOP, SUPPLIER_STACK, ())
    upstream['feeder_observations'] = observed
    if (upstream['event_mask'], upstream['capture_session_count'], capture_input) == (0, 0, (0, 0, 0)):
        assert observed == [(s.mask_event + 0xaa, 0x200100), (s.capture_event + 0x20, 0),
                            (s.capture_feeder + 0x18, 0)]
        assert snapshot() == prior_lists
    events = []

    def observe(c, pc, width, unused):
        events.append((pc, *registers(c, R0, R1, R2)))

    before, initial_mask = snapshot(), word(trace, mask)
    entry_calls = len(flags.calls)
    landmarks = (s.take_work, s.producer + 8, s.read_ready, s.dispatch_frame, s.dispatcher)
    with code_hooks(trace, dict.fromkeys(landmarks, observe)):
        enter(trace, s.producer, STOP, SUPPLIER_STACK, ())
    result, final_mask, after = cpu.reg_read(R0), word(trace, mask), snapshot()
    cpu.context_restore(context)
    assert final_mask == (initial_mask & ~0x10)
    if before['work']['count'] == 0:
        assert [row[0] for row in events] == [s.take_work, s.producer + 8]
        assert events[0][1] == 0x10 and events[1][1] == result == 0 and after == before
    return dict(entry=s.producer, upstream=upstream, before=before, after=after, mask=(mask, initial_mask, final_mask),
                events=events, result=result, svc_calls=flags.calls[entry_calls:])


MUTEX_CREATE, MUTEX_LOCK, MUTEX_UNLOCK = 0x80270100, 0x80290200, 0x802a0100


def prepare_mutex_pool(trace, flags, version, capacity, storage):
    """Provide kernel storage and run the stock mutex free-list initializer."""
    pool, pool_init = {
        'C1.70': (0xc18aec04, 0x1010f540),
        'C1.62': (0xc18ac184, 0x1010f50c),
    }[version]
    names = SITES[version].names + 0x24  # Type 4 name slots.
    ensure_page(trace, storage)
    assert trace.unpack(pool, '2I') == (0, 0) and word(trace, names) == 0
    trace.put(pool, '2I', capacity, storage)
    trace.put(names, 'I', storage + capacity * 0x28)
    table = word(trace, word(trace, word(trace, 0x10100024) + 0x3c) + 0x1bc)
    for selector in (MUTEX_CREATE, MUTEX_LOCK, MUTEX_UNLOCK):
        flags.services[selector] = word(trace, table + 4 * ((selector >> 16) - 0x10000))
    trace.cpu.reg_write(R0, storage)
    trace.cpu.reg_write(R4, pool)
    trace.advance(pool_init, pool_init + 0x50)
    return pool


def prepare_factory_mutexes(trace, flags, version):
    """Run the stock five mutex constructors used in the camera frame factory."""
    from analyze_frame_producer import STOP

    pair, single, lists, fields = {
        'C1.70': (0x10324ac2, 0x1026c758, 0x10232910,
                  (0xc1868adc, 0xc1868ae0, 0xc18680e0, 0xc1887ce0, 0xc1887ce4)),
        'C1.62': (0x1032414e, 0x1026c61c, 0x10232850,
                  (0xc186865c, 0xc1868660, 0xc1867c68, 0xc1887860, 0xc1887864)),
    }[version]
    storage, stack = RAM + 0xc0000, RAM + 0xc3000
    for address in (*fields, stack - 1):
        ensure_page(trace, address)
    assert not any(word(trace, field) for field in fields)
    saved = trace.cpu.context_save()
    pool = prepare_mutex_pool(trace, flags, version, len(fields), storage)
    first = len(flags.calls)
    enter(trace, pair, pair + 0x16, stack, ())
    enter(trace, single, STOP, stack, ())
    enter(trace, lists, lists + 0x14, stack, ())
    handles = [word(trace, field) for field in fields]
    assert [event[1] for event in flags.calls[first:]] == [MUTEX_CREATE] * len(fields)
    assert handles == [0x1000001 + i for i in range(len(fields))]
    assert all(handle == word(trace, storage + i * 0x28 + 8) for i, handle in enumerate(handles))
    trace.native_mutex_fields.update(fields)
    trace.cpu.context_restore(saved)
    return dict(pool=pool, setup_calls=(pair, single, lists), fields=fields, handles=handles)


@contextmanager
def source_probe(trace):
    """Preserve the caller's CPU and fault in only master-declared zero-initialized RAM."""
    from unicorn import UC_HOOK_MEM_READ_UNMAPPED, UC_HOOK_MEM_WRITE_UNMAPPED

    _, base, length, clear = trace.unpack(0x100340c0, '4I')
    assert clear == 0x10020088

    def map_zi(cpu, access, addr, width, value, unused):
        last = addr + width - 1
        if not base <= addr <= last < base + length:
            return False
        ensure_page(trace, addr)
        if addr >> 12 != last >> 12:
            ensure_page(trace, last)
        return True

    cpu = trace.cpu
    context = cpu.context_save()
    hook = cpu.hook_add(UC_HOOK_MEM_READ_UNMAPPED | UC_HOOK_MEM_WRITE_UNMAPPED, map_zi)
    try:
        yield
    finally:
        cpu.hook_del(hook)
        cpu.context_restore(context)


class CaptureSites(NamedTuple):
    entry: int
    helper: int
    read: int
    bind: int
    lookup: int
    lookup_read: int
    table_literal: int
    field: int
    register: int
    callback: int
    callback_field: int


CAPTURE = {
    'C1.70': CaptureSites(0x10399ab8, 0x1026ee1c, 0x1030250e, 0x1026e8da, 0x102484aa,
                         0x103c21e0, 0x1024855c, 0xc18a77ac, 0x1023297e, 0x1022f17a, 0xc1868368),
    'C1.62': CaptureSites(0x10398da4, 0x1026ece0, 0x10301cd6, 0x1026e79e, 0x1024836e,
                         0x103c1444, 0x10248420, 0xc18a4d34, 0x102328be, 0x1022f0ba, 0xc1867ee8),
}


def probe_capture_event(trace, flags, version):
    """Run the capture event producer up to its first resource-backed read."""
    (entry, helper, read, bind, lookup, lookup_read, table_literal, field,
     register, callback, callback_field) = CAPTURE[version]
    stack = RAM + 0xc3000
    ensure_page(trace, stack - 1)
    descriptor = word(trace, table_literal) + 0x50 * 0x1c
    resource = trace.unpack(descriptor, '7I')
    assert resource == (0x50, 0, 0, 0x168000, 0, 0x20, 0)
    events = []

    def observe(cpu, pc, width, unused):
        events.append((pc, cpu.reg_read(R0)))

    sink = INPUT_SUPPLIER[version]
    checkpoints = (lookup, lookup_read, bind + 6, helper, read - 4, callback, sink.dispatcher)
    cpu = trace.cpu
    start = len(flags.calls)
    with source_probe(trace):
        # Native startup registers the first callback and publishes the
        # result of resource 0x50's lookup. The event producer takes no args.
        enter(trace, register, register + 6, stack, ())
        assert word(trace, callback_field) == callback | 1
        assert word(trace, sink.callbacks + 0x14) == sink.dispatcher | 1
        with code_hooks(trace, dict.fromkeys(checkpoints, observe)):
            enter(trace, bind, bind + 10, stack, ())
            assert word(trace, field) == resource[2]
            enter(trace, entry, read, stack, ())
        effective = cpu.reg_read(R0) + 0xf0
        assert events == [(lookup, 0x50), (lookup_read, descriptor), (bind + 6, 0),
                          (helper, stack - 0x1c), (read - 4, 0)]
        assert effective == 0xca0f0 and len(flags.calls) == start
    return dict(entry=entry, registration=register, callback=callback, dispatcher=sink.dispatcher,
                bind=bind, resource=descriptor, resource_fields=resource, pointer_field=field,
                checkpoints=events, next_read=(read, effective, 2),
                delivered_events=[event for pc, event in events if pc in (callback, sink.dispatcher)])
