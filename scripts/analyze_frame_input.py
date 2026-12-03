"""Trace AVC frame descriptors and initialize the native encoder for the card replay."""
import argparse
import json
import struct
import sys
from typing import NamedTuple

from fw_inspect import BASE, Firmware
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_PROT_EXEC, UC_PROT_READ
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
)

RAM = 0x20000000
WRAPPER, DESCRIPTOR, STACK, STOP = (RAM + n for n in (0x1000, 0x2000, 0xD000, 0xF000))
CONTEXT = 0xC1D41C40
RING = CONTEXT + 0x68
HANDLES = 0xC1808D50
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]


class NativeEncoderSites(NamedTuple):
    boot_alloc: int
    task_init: int
    create_driver_flag: int
    create_pools: int
    last_pool: int
    driver_init: int
    driver_table: int
    fixed_heap: int
    buffers: int
    cache_maintenance: int
    preset_caller: int
    setup: int
    consumer: int
    builder: int
    plane_writer: int
    register_store: int
    command_issue: int


NATIVE_ENCODER = {
    'C1.70': NativeEncoderSites(
        0x10760568, 0x1051f236, 0x1051f252, 0x104a4116, 0x104be038, 0x104bde8c, 0xc1cf16f0, 0xc1d4db0c,
        0x104a756a, 0x1034bde8, 0x104885da, 0x104a4cd0, 0x104a46e6,
        0x104d9cc4, 0x104bee26, 0x1051f25c, 0x104bdf14),
    'C1.62': NativeEncoderSites(
        0x1075da00, 0x1051b8da, 0x1051b8f6, 0x104a3246, 0x104ba57c, 0x104ba3d0, 0xc1ceec70, 0xc1d4b08c,
        0x104a669a, 0x1034aec4, 0x1048770a, 0x104a3e00, 0x104a3816,
        0x104d63d4, 0x104bb36a, 0x1051b900, 0x104ba458),
}
AVC_MMIO = 0x24070000


def prepare_native_encoder(trace, version):
    """Build the idle driver pools and supply the two platform work areas used by session open."""
    from trace_mipu_wait import R0, R1, R5, ensure_page, registers, word

    sites = NATIVE_ENCODER[version]
    ctx = word(trace, sites.setup + 0x22c)
    preset = word(trace, sites.preset_caller + 0x2aa)
    for address in (AVC_MMIO, ctx, preset, sites.driver_table, sites.driver_table + 0x190,
                    sites.driver_table + 0x118f, sites.fixed_heap, sites.fixed_heap + 0x1000,
                    sites.fixed_heap + 0x1fff):
        ensure_page(trace, address)

    # The boot allocator assigns real addresses from the fixed firmware heap.
    # Split at OS task construction. The driver event group is created natively.
    trace.run(sites.boot_alloc, stop=sites.task_init)
    trace.run(sites.create_driver_flag)
    # Enter the pool-sizing suffix with the controller register from its prologue.
    # Stop before the register pop and continue in its original final tail target.
    trace.run(sites.create_pools, stop=sites.create_pools + 0x12a, regs=((R5, HANDLES),))
    trace.run(sites.last_pool, *registers(trace.cpu, R0, R1))

    # Model the two independent encoder work areas provided by the platform.
    # Only address metadata is needed. The input planes have a different owner.
    trace.run(sites.buffers, 0, 0x80000000, 0x0c000000)
    trace.run(sites.buffers, 3, 0x90000000, 0x023a0800)
    return {'preset': preset, 'encoder_context': ctx, 'fixed_heap': sites.fixed_heap}


class CardPlaneUse:
    """Observe reads of ring copies, grouped descriptors and actual CPU stores to encoder MMIO."""
    def __init__(self, trace, flags, version, ring):
        from trace_avc_service import prepare_service

        self.trace, self.sites = trace, NATIVE_ENCODER[version]
        self.driver = prepare_native_encoder(trace, version)
        self.service = prepare_service(trace, flags, version, ring)
        self.service.open_session(self.sites)
        ctx = self.driver['encoder_context']
        mode = trace.unpack(self.driver['preset'], 'BB2H')
        assert mode == trace.unpack(ctx + 0xc, 'BB2H') == (0, 2, 1, 15)
        self.driver['group'] = mode[2]
        assert trace.unpack(ctx + 0x30, '2I') == (0x80000000, 0x0c000000)
        config, callback, wrapper = trace.unpack(HANDLES + 0x2c, '3I')
        assert self.sites.fixed_heap <= config < wrapper < self.sites.fixed_heap + 0x2000 and callback & 1
        assert trace.unpack(wrapper, '3I') == (config, callback, ctx + 0x50)
        assert trace.unpack(wrapper + 0xc, '4I') == (0, 0, 0, 0)
        self.driver.update(configuration=config, wrapper=wrapper)
        self.registration = dict(self.service.registration, encoder=self.driver)
        self.descriptors = {}

    def turn(self, row):
        from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
        from trace_mipu_wait import PC, R0, R1, R2, R3, SP, code_hooks, registers

        trace, sites = self.trace, self.sites
        cpu = trace.cpu
        read_y, read_c = sites.consumer + 0xaa, sites.consumer + 0xb4
        builder_inputs, built, uses, writes, issued, commands = [], [], [], [], [], []
        # Pixel memory stays inaccessible to the CPU. Check the actual active
        # row span of each plane, including padding between consecutive rows.
        packet = bytes.fromhex(row['packet_hex'])
        pitch_y, pitch_c = struct.unpack_from('<HH', packet, 2)
        width, rows = struct.unpack_from('<HH', packet, 10)
        for base, stride, count in zip(row['planes'], (pitch_y, pitch_c), (rows, rows // 2)):
            start = base + row['crop']
            end = start + (count - 1) * stride + width - 1
            assert not any(low <= end and high >= start for low, high, _ in cpu.mem_regions())

        def read_stack(cpu, access, addr, width, value, unused):
            pc = cpu.reg_read(PC)
            if pc in (read_y, read_c):
                assert width == 4 and addr == cpu.reg_read(SP) + (0x34 if pc == read_y else 0x3c)
                uses.append((pc, addr, trace.unpack(addr, 'I')[0]))

        def observe(cpu, pc, width, unused):
            if pc == sites.builder:
                _, stride, count, array = registers(cpu, R0, R1, R2, R3)
                assert count == 3 and stride == pitch_y
                builder_inputs.append([trace.unpack(array + 12 * i, '3I') for i in range(count)])
            elif pc == sites.consumer + 0x104:  # BL to builder has returned
                desc = cpu.reg_read(R0)
                assert desc and trace.unpack(desc, 'I') == (3,)
                built.append((desc, [trace.unpack(desc + 4 + 12 * i, '3I') for i in range(3)]))
            elif pc == sites.plane_writer:
                issued.append(registers(cpu, R0, R1, R2, R3))
            elif pc == sites.command_issue:
                commands.append((pc, *registers(cpu, R0, R1), len(writes)))

        def store(cpu, access, address, width, value, unused):
            assert width == 4 and cpu.reg_read(PC) == sites.register_store
            writes.append((address - AVC_MMIO, value))

        watch = cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=AVC_MMIO, end=AVC_MMIO + 0xfff)
        stack_top = self.service.stack[1]
        reads = cpu.hook_add(UC_HOOK_MEM_READ, read_stack, begin=stack_top - 0x1000, end=stack_top - 1)
        try:
            with code_hooks(trace, dict.fromkeys((sites.builder, sites.consumer + 0x104,
                                                  sites.plane_writer, sites.command_issue), observe)):
                event = self.service.turn(row)
        finally:
            cpu.hook_del(reads)
            cpu.hook_del(watch)
        assert builder_inputs == [triples for _, triples in built]
        entries = event['dequeued']
        assert len(uses) == 2 * len(entries)
        items = []
        for i, (cursor, ordinal, record) in enumerate(entries):
            raw = bytes.fromhex(record)
            size = int.from_bytes(raw[2:4], 'little') * int.from_bytes(raw[8:10], 'little') * 3 // 2
            y, c = (int.from_bytes(raw[j:j + 4], 'little') for j in (4, 12))
            assert [(pc, val) for pc, addr, val in uses[2*i:2*i+2]] == [(read_y, y), (read_c, c)]
            items.append((ordinal, (size, y, c)))
        assert len(items) == 3 * len(built)
        selection = []
        for i, (descriptor, triples) in enumerate(built):
            group = items[3*i:3*i+3]
            if self.driver['group'] == 3:
                group = [group[2], group[0], group[1]]
            assert triples == [entry for _, entry in group]
            self.descriptors[descriptor] = group
            selection.append((descriptor, group))
        programmed = []
        for bank, lane, desc, alternate in issued:
            mask = (0 if bank == 1 else 0x40) | (0x20 if lane else 0) | (2 if alternate else 0)
            for i, (ordinal, (_, y, c)) in enumerate(self.descriptors[desc]):
                index = mask + 4 * i
                programmed.extend(((0x438, index), (0x43c, y), (0x438, index + 1), (0x43c, c)))
        address_writes = [pair for pair in writes if pair[0] in (0x438, 0x43c)]
        assert address_writes == programmed
        for pc, offset, value, position in commands:
            assert writes[position:] == [(offset, value)] == [(0x454, 2)]
            assert [pair for pair in writes[:position] if pair[0] in (0x438, 0x43c)] == programmed
        event.update(cpu_descriptor_reads=uses, selected_descriptors=selection, writer_calls=issued,
                     address_registers=address_writes, command_issue=commands,
                     device_commands=[p for p in writes if p[0] in (0x454, 0xc00)])
        return event


def inspect_native_consumption(data, version):
    from analyze_frame_producer import BUILDS
    from trace_card_avc import run_request_series

    complete = run_request_series(data, version, False, CardPlaneUse, target_ordinal=6)
    missing_last = run_request_series(data, version, True, CardPlaneUse, target_ordinal=6)
    missing_third = run_request_series(data, version, True, CardPlaneUse, target_ordinal=3)
    runs = (complete, missing_last, missing_third)
    assert [len(case['requests']) for case in runs] == [6, 6, 3]
    assert all(case['created_slots'] == 30 and case['registration'] == complete['registration'] for case in runs)
    assert complete['blocked'] is missing_last['blocked'] is None
    blocked = missing_third['blocked']
    assert blocked['ordinal'] == 4 and blocked['bound_request'] == missing_third['requests'][2]['request']
    for case in runs:
        requests = case['requests']
        for reference, row in zip(complete['requests'], requests):
            # The request packet address is reused after release. Associate a
            # send with its frame, acquired slot and both copied addresses.
            for field in ('frame', 'graph', 'slot', 'slot_index', 'planes', 'request', 'input',
                          'iip_job', 'source_planes', 'packet_hex', 'mailbox_words', 'deadline', 'submit', 'avc'):
                assert row[field] == reference[field], (version, row['ordinal'], field)
            missing = case is not complete and row['target']
            assert row['active_jobs'] == int(missing) and row['card_result'] == int(not missing)
            assert row['channel_status'] == (0x71 if missing else 0xf1)
            assert row['channel_state']['bits'] == (0xe2 if missing else 0x1e2)
            assert len(row['f1']) == int(not missing)
        assert [x[3] for row in requests for x in row['avc']['consumers']] == (
            [1, 2, 3, 0] if len(requests) == 3 else [1, 2, 3, 0, 1, 2, 3])
        selected = [ordinal for row in requests for _, group in row['avc']['selected_descriptors']
                    for ordinal, triple in group]
        assert selected == list(range(1, len(requests) + 1))
        assert not any(row['avc']['address_registers'] or row['avc']['device_commands']
                       for row in requests[:5])
        if len(requests) == 6:
            final = requests[-1]['avc']
            assert len(final['writer_calls']) == 2 and len(final['address_registers']) == 24
            assert len(final['command_issue']) == 1 and final['device_commands'][-1] == (0x454, 2)
            assert final['driver_wait']['mask'] == 1 and final['driver_wait']['bits'] == 0
            assert final['driver_wait']['state'] == 2
    return {'source_sha256': BUILDS[version][0], 'load_base': BASE, 'all_completions': complete,
            'missing_target_6': missing_last, 'missing_target_3': missing_third}


class SourceSites(NamedTuple):
    factory: int
    source_handler: int
    math_registration: int
    mode_write: int
    cadence_write: int
    append_pending: int
    resource_get: int
    resource_read: int
    resource_literal: int
    allocator: int


SOURCE = {
    'C1.70': SourceSites(0x103215bc, 0x10322448, 0x103d00dc, 0x10321700, 0x1032172c, 0x102334f4,
                         0x10248658, 0x102132a4, 0x1024855c, 0x1034c202),
    'C1.62': SourceSites(0x10320c48, 0x10321ad4, 0x103cf2ac, 0x10320d8c, 0x10320db8, 0x10233434,
                         0x1024851c, 0x1021325c, 0x10248420, 0x1034b2de),
}


def trace_record_input(trace, flags, version):
    """Run the recording frame factory until its first resource-backed dereference."""
    from trace_card_avc import ENCODER, INPUT_SUPPLIER, prepare_factory_mutexes, source_probe
    from trace_card_wait import enter
    from trace_mipu_wait import PC, R0, R1, R2, R4, RAM, code_hooks, ensure_page, registers, return_from_service, word
    from analyze_frame_producer import CFG

    s, cpu = SOURCE[version], trace.cpu
    frame, link, stack = RAM + 0xb0000, RAM + 0xb0400, RAM + 0xb2000
    ensure_page(trace, frame)
    ensure_page(trace, stack - 1)
    heap_calls, events, timed_locks, cadence = [], [], [], []

    # Read the outer source handler's session and branch table. Do not send an
    # event or run the factory as evidence that the outer handler delivered it.
    handler = s.source_handler
    assert trace.unpack(handler + 4, 'H') == (0x4d59,)
    session = word(trace, handler + 0x16c)
    outer_state, = trace.unpack(session + 1, 'B')
    assert trace.unpack(session + 3, 'B') == (0x12,)
    table = handler + 0x42
    cfg_branch = handler + 0x11c
    # State 6 has the same TBB entry but the preceding CMP/BEQ rejects it.
    assert trace.unpack(handler + 0x1c, '2H') == (0x2806, 0xd077)
    accepted = [i + 2 for i, offset in enumerate(trace.unpack(table, '8B'))
                if table + 2 * offset == cfg_branch and i + 2 != 6]
    assert accepted == [2, 7, 8] and outer_state == 0
    source_call = dict(handler=handler, session=session, outer_state=outer_state,
                       cfg_branch=cfg_branch, branch_states=accepted, call=handler + 0x17c,
                       event_word_offset=0x10, event_word_fixture=0)

    def allocate(cpu, pc, width, unused):
        size, arena, align = registers(cpu, R0, R1, R2)
        if pc == s.allocator:
            assert not heap_calls and (size, arena, align) == (0x2c0, 0, 0x40)
            address = frame
        else:
            assert len(heap_calls) == 1 and (size, arena) == (12, 0)
            address = link
        heap_calls.append((pc, size, address))
        cpu.reg_write(R0, address)
        return_from_service(cpu, pc, width, unused)

    def marker(cpu, pc, width, unused):
        events.append((pc, *registers(cpu, R0, R1, R4)))
        if pc == s.cadence_write - 4:
            sequence, arg = registers(cpu, R0, R1)
            cadence.append((sequence, *trace.unpack(arg, '2I')))

    lookups = []

    def observe_lookup(cpu, pc, width, unused):
        lookups.append((pc, cpu.reg_read(R0)))

    def lock_result(cpu, pc, width, unused):
        timed_locks.append(cpu.reg_read(R0))

    encoder = ENCODER[version]
    mutexes = prepare_factory_mutexes(trace, flags, version)
    first_call = len(flags.calls)
    marker_pcs = (s.mode_write, s.cadence_write - 4, s.cadence_write, s.append_pending, s.resource_get)
    hooks = dict.fromkeys(marker_pcs, marker)
    lookup_sites = [s.resource_get + offset for offset in (0xa, 0xe, 0x1c, 0x20)]
    hooks.update(dict.fromkeys(lookup_sites, observe_lookup))
    hooks.update({s.allocator: allocate, encoder.heap_alloc: allocate, trace.s.copy - 0xe: lock_result})
    with source_probe(trace):
        # Execute the startup caller that registers the mathematical callback
        # used by this frame factory. Preserve the suspended task context.
        enter(trace, s.math_registration, s.math_registration + 6, stack, ())
        with code_hooks(trace, hooks):
            enter(trace, source_call['call'], s.factory, stack, (CFG, 0))
            trace.advance(s.factory, s.resource_read, thumb=True)
            assert cpu.reg_read(PC) == s.resource_read and cpu.reg_read(R0) == 0
    locks = [args[0] for _, svc, args, _ in flags.calls[first_call:] if svc == 0x80290200]
    releases = [args[0] for _, svc, args, _ in flags.calls[first_call:] if svc == 0x802a0100]
    assert sorted(locks) == sorted(releases) and set(locks) == set(mutexes['handles'])
    assert len(locks) == 12 and timed_locks == [0] * len(locks)
    assert [row[0] for row in events] == list(marker_pcs)
    assert events[0][3] == frame and events[2][1] == 1
    assert events[3][1:3] == (INPUT_SUPPLIER[version].ready - 0x20, frame)
    assert word(trace, link + 8) == frame
    frame_id, mode = word(trace, frame), trace.unpack(frame + 0xd, 'B')[0]
    source_yc, card_slot = word(trace, frame + 0x94), word(trace, frame + 0xa8)
    config, eligible = word(trace, frame + 0x144), word(trace, frame + 0x270)
    assert (frame_id, mode, source_yc, card_slot, config, eligible) == (1, 0x12, 0, 0, CFG, 1)
    sequence, period, phase = cadence[0]
    assert sequence == frame_id - 1 and period and sequence % period == phase
    assert trace.unpack(frame + 0x6c, '2I') == (0, 0)
    descriptor = word(trace, s.resource_literal) + 0x29 * 0x1c
    resource = trace.unpack(descriptor, '7I')
    assert resource[:4] == (0x29, 0x14500, 0, 0xbaf8)
    assert lookups == list(zip(lookup_sites, [0x29, 0, 0x29, 0]))
    return dict(entry=s.factory, caller=source_call, frame=frame, frame_id=frame_id, mode=mode, config=config,
                source_descriptor=source_yc, output_slot=card_slot, cadence=(sequence, period, phase, eligible),
                allocations=heap_calls,
                events=events, resource=descriptor, resource_fields=resource, lookups=lookups,
                next_load=(s.resource_read, 0x48), mutex_setup=mutexes,
                locks=locks, releases=releases, timed_mutex_returns=timed_locks)


def inspect_controller_input(data, version):
    from analyze_frame_producer import BUILDS
    from trace_card_avc import prepare_input_supplier, probe_capture_event, probe_input_supplier, run_request_series
    from trace_card_controller import (
        open_controller, prepare_controller_buffers, probe_configuration_prefix, probe_controller_admission,
        probe_metadata_producer, publish_controller_mode,
    )

    def setup(trace, flags, build, opened=True):
        producer = prepare_input_supplier(trace, flags, build)
        resources = prepare_controller_buffers(trace, build)
        mode = publish_controller_mode(trace, build)
        opening = open_controller(trace, build, mode) if opened else None
        return dict(producer=producer, resources=resources, mode=mode, opening=opening)

    def follow(trace, flags, build):
        creation = trace_record_input(trace, flags, build)
        # Observe the independently scheduled source while the frame is still
        # pending. No firmware response or continuation past the missing
        # resource is supplied. The constructor diagnostic ends this replay.
        supplier = probe_input_supplier(trace, flags, build)
        lists = supplier['before']
        assert lists['pending']['count'] == 1 and lists['pending']['first'] == creation['frame']
        assert all(lists[key]['count'] == 0 for key in ('ready', 'selected', 'work'))
        assert supplier['after'] == lists and supplier['result'] == 0
        gate = probe_controller_admission(trace, build, creation['frame'])
        return dict(factory=creation, supplier=supplier, direct_ctor_diagnostic=gate)

    def metadata(trace, flags, build):
        frame = trace_record_input(trace, flags, build)['frame']
        return probe_metadata_producer(trace, build, frame)

    def run(missing, init, probe):
        return run_request_series(data, version, missing, CardPlaneUse, target_ordinal=3,
                                  prepare_input=init, probe_after_third=probe)

    def matched(probe):
        complete = run(False, setup, probe)
        waiting = run(True, setup, probe)
        for result in (complete, waiting):
            prior = result['previous']
            assert result['slot_after'] == prior['slot'] and result['owner_after'] == prior['owner']
            assert prior['saved_y'] == 0
        assert complete['previous']['active'] == complete['previous']['owner'] == 0
        assert waiting['previous']['active'] == 1
        assert waiting['previous']['owner'] == waiting['previous']['request']
        assert waiting['previous']['parked']['state'] == 2
        assert complete['previous']['channel_bits'] == 0x1e2 and waiting['previous']['channel_bits'] == 0xe2
        assert complete['prior_inputs'] == waiting['prior_inputs'] and len(complete['prior_inputs']) == 3
        assert complete['input_setup'] == waiting['input_setup']
        assert complete['observation'] == waiting['observation']
        return dict(previous_completed=complete, previous_waiting=waiting)

    # Start the main pair at the same native event producer. A fresh pair at
    # the downstream factory call measures that boundary independently.
    capture = matched(probe_capture_event)
    factory = matched(follow)
    cold = run(False, lambda t, f, v: setup(t, f, v, opened=False), follow)
    publication = run(False, setup, metadata)
    return dict(load_base=BASE, source_sha256=BUILDS[version][0], capture_event=capture,
                factory_diagnostic=factory, cold_controller=cold['observation']['direct_ctor_diagnostic'],
                metadata_diagnostic=publication['observation'],
                configuration_prefix=probe_configuration_prefix(data, version))


class FrameTrace:
    def __init__(self, firmware):
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        size = (len(firmware) + 4095) & ~4095
        self.cpu.mem_map(BASE, size)
        self.cpu.mem_write(BASE, firmware)
        self.cpu.mem_protect(BASE, size, UC_PROT_EXEC | UC_PROT_READ)
        for page, size in [(RAM, 0x10000), (CONTEXT & ~4095, 4096),
                           (HANDLES & ~4095, 4096), (0xC1806000, 4096)]:
            self.cpu.mem_map(page, size)
        self.cpu.hook_add(UC_HOOK_CODE, self.hook)
        self.writes = []
        self.geometry = None
        self.allocation = DESCRIPTOR
        self.put(HANDLES + 0x34, WRAPPER)
        self.put(0xC1806FC0, 0x104D9AE9)  # Hardware writer resolved to the capture hook.
        self.put(RING + 0x258, 28, 28)     # Exercise the 29 -> 0 wrap.

    def put(self, address, *words):
        self.cpu.mem_write(address, struct.pack('<' + 'I' * len(words), *words))

    def words(self, address, count):
        return struct.unpack('<' + 'I' * count, self.cpu.mem_read(address, 4 * count))

    def hook(self, cpu, address, size, user_data):
        if address not in (0x1035D1EC, 0x1035D2DC, 0x103DEB78, 0x103DEB5A,
                           0x104D9ADE, 0x1054E720, 0x104D94CA, 0x104D9B02,
                           0x104D9AE8, 0x104BE39A):
            return
        a, b, c, d = [cpu.reg_read(r) for r in REGS]
        if address == 0x1035D1EC:
            assert c == 20
            cpu.mem_write(a, bytes(cpu.mem_read(b, c)))
        elif address == 0x1035D2DC:
            assert b == 20
            cpu.mem_write(a, bytes(b))
        elif address == 0x104D94CA:
            cpu.mem_write(b, bytes([1]))  # Synthetic active encoder bank.
            cpu.reg_write(REGS[0], 1)
        elif address == 0x1054E720:
            cpu.reg_write(REGS[0], self.allocation)
        elif address == 0x104D9AE8:
            self.writes.append((a, b))
        elif address == 0x104BE39A:
            self.geometry = (c, d)
            cpu.reg_write(REGS[0], 0)
        # Lock, context lookup and driver synchronization return immediately.
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def run(self, start, *args, stop=STOP):
        self.cpu.reg_write(UC_ARM_REG_SP, STACK)
        self.cpu.reg_write(UC_ARM_REG_LR, STOP | 1)
        for reg, arg in zip(REGS, args):
            self.cpu.reg_write(reg, arg)
        self.cpu.emu_start(start | 1, stop, count=10000)
        assert self.cpu.reg_read(UC_ARM_REG_PC) == stop
        return self.cpu.reg_read(REGS[0])

    def format_record(self, width, rows, pitch_a, pitch_b, displacement, first, second):
        # The adapter has already copied 32 bytes into its stack frame.
        raw = bytearray(32)
        for offset, value in [(2, pitch_a), (4, pitch_b), (10, width),
                              (12, rows), (14, displacement)]:
            struct.pack_into('<H', raw, offset, value)
        struct.pack_into('<II', raw, 20, first, second)
        self.cpu.mem_write(STACK + 0x28, bytes(raw))
        self.cpu.mem_write(STACK + 0x0C, bytes([0xA5]) * 20)
        # Stop at either the submission call or the diagnostic branch.
        self.cpu.reg_write(UC_ARM_REG_SP, STACK)
        accepted = width <= pitch_a == pitch_b
        endpoint = 0x10488286 if accepted else 0x1048827C
        self.cpu.emu_start(0x10488239, endpoint, count=100)
        assert self.cpu.reg_read(UC_ARM_REG_PC) == endpoint
        if accepted:
            record = bytes(self.cpu.mem_read(STACK + 0x0C, 20))
            assert struct.unpack('<HHIHHIHH', record) == (
                width, rows, first + displacement, pitch_a, 0, second + displacement, pitch_b, 0)
            self.cpu.mem_write(RAM + 0x3000, record)
            assert self.run(0x104A5210, RAM + 0x3000) == 1
        return accepted

    def frame_batch(self, width, rows, pitch, group, bank):
        self.put(CONTEXT + 0x0C, group << 16)
        expected = []
        for i in range(3):
            a, b = 0x50000000 + i * 0x1000000, 0x60000000 + i * 0x1000000
            delta = 16 * (i + 1)
            assert self.format_record(width, rows, pitch, pitch, delta, a, b)
            expected.append((rows * pitch * 3 // 2, a + delta, b + delta))
        if group == 3:
            expected = [expected[2], expected[0], expected[1]]
        assert self.run(0x104A46E6, bank, 0) == 1
        assert self.words(RING + 0x258, 2) == (1, 1)
        assert self.words(WRAPPER + (0x0C if bank == 1 else 0x14), 1) == (DESCRIPTOR,)
        assert self.words(DESCRIPTOR, 1) == (3,)
        assert self.words(DESCRIPTOR + 0x4C, 1) == (expected[-1][0],)
        assert self.cpu.mem_read(DESCRIPTOR + 0x50, 2) == struct.pack('<H', pitch)
        for i, entry in enumerate(expected):
            assert self.words(DESCRIPTOR + 4 + 12 * i, 3) == entry
        writes = [(0x464, 0x10)]
        for i, (_, a, b) in enumerate(expected):
            index = 4 * i + (0 if bank == 1 else 0x20)
            writes.extend([(0x438, index), (0x43C, a), (0x438, index + 1), (0x43C, b)])
        assert self.writes == writes
        return expected[-1][0]

    def slot_spacing(self, family, pixel_width, pixel_height, expected_spacing):
        self.cpu.mem_write(CONTEXT + 0x0C, bytes([family]))
        start = 0x40000000
        self.put(CONTEXT + 0x40, start)
        self.put(CONTEXT + 0x50, 0xA5A5A5A5, 0xA5A5A5A5, 0xA5A5A5A5)
        self.run(0x104A4CD0, stop=0x104A4E08)
        assert self.geometry == (pixel_width, pixel_height)
        assert self.cpu.reg_read(REGS[2]) == CONTEXT + 0x50
        slots = self.words(CONTEXT + 0x50, 3)
        assert slots == (start, start + expected_spacing, 0)
        # The preceding stop is the wrapper call site. Run the real constructor
        # with the captured arguments and choose the synthetic allocation.
        args = [self.cpu.reg_read(reg) for reg in REGS]
        self.allocation = WRAPPER
        self.cpu.mem_write(WRAPPER, bytes([0xA5]) * 0x44)
        assert self.run(0x104BE682, *args) == 0
        assert self.words(args[3], 1) == (WRAPPER,)
        assert self.words(WRAPPER + 8, 1) == (CONTEXT + 0x50,)
        self.cpu.reg_write(UC_ARM_REG_R4, WRAPPER)
        self.writes.clear()
        self.run(0x104BEF12, stop=0x104BEF2A)
        assert self.writes == [(0x404, slots[0]), (0x408, slots[1])]
        return slots[1] - slots[0]


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    if sys.flags.optimize:
        raise SystemExit('Run without -O so the trace assertions execute.')
    firmware = Firmware().data
    result = {}
    for label, width, rows, pitch, group, bank in [
            ('4k', 3840, 2160, 3840, 1, 1), ('fhd', 1920, 1080, 1920, 3, 2),
            ('hd', 1280, 720, 1280, 1, 2), ('padded', 1920, 1080, 2048, 3, 1)]:
        result[label + '_descriptor_size'] = FrameTrace(firmware).frame_batch(width, rows, pitch, group, bank)
    for family, width, height, spacing in [(0, 3840, 2160, 0xBDD800), (1, 1920, 1080, 0x2FD000),
                                           (2, 1280, 720, 0x2FD000)]:
        result['family_%d_slot_spacing' % family] = FrameTrace(firmware).slot_spacing(family, width, height, spacing)
    trace = FrameTrace(firmware)
    for pitch_a, pitch_b in [(1984, 1920), (1919, 1919)]:
        assert not trace.format_record(1920, 1080, pitch_a, pitch_b, 0, 0, 0)
    result['rejected_geometry_cases'] = 2
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
