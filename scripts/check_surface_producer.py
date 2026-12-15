"""Replay stock frontend output setup and primary-pool reservation without a sensor."""

import argparse
import json
from pathlib import Path
from typing import NamedTuple

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UcError
from unicorn.arm_const import UC_ARM_REG_R5 as R5

from analyze_frame_producer import ARG, BASE, BUILDS, STACK, STOP, load_master
from check_pool_origin import SITES as POOL_SITES, contents, counts, run_case
from trace_card_format import ensure_page
from trace_card_wait import enter
from trace_frame_identity import code_hooks, return_from_service
from trace_mipu_registration import PC, R0, R1, R2, R4, format_hex, registers
from trace_mipu_wait import word


class Sites(NamedTuple):
    constructor: int
    key_store: int
    command_entry: int
    command_branch: int
    command_rejoin: int
    configure: int
    shape_pointer: int
    collect: int
    publish: int
    enable_call_args: int
    enable_store: int
    trigger_stores: tuple
    frame_store: int
    key_read: int
    config_ram: int
    bind_callback: int
    callback: int


SITES = {
    'C1.62': Sites(0x103062DA, 0x1030630A, 0x1023A91E, 0x1023AA94, 0x1023AAA6, 0x1023C596, 0x102396D0, 0x10239820, 0x10239828,
                   0x1023C5EC, 0x10209152, (0x1020AB26, 0x1020AB1E, 0x1020AAFA),
                   0x1023B9C0, 0x1023B9D2, 0xC269DE04, 0x10239304, 0x10239068),
    'C1.70': Sites(0x10306B12, 0x10306B42, 0x1023A9DE, 0x1023AB54, 0x1023AB66, 0x1023C656, 0x10239790, 0x102398E0, 0x102398E8,
                   0x1023C6AC, 0x10209156, (0x1020AB2A, 0x1020AB22, 0x1020AAFE),
                   0x1023BA80, 0x1023BA92, 0xC26A0AC4, 0x102393C4, 0x10239128),
}
MODULES = {'C1.62': 'eg1850_mas_0162a', 'C1.70': 'eg1850_mas_01700'}
REQUEST, FRONTEND, OUTPUT = ARG + 0x1000, 0x20069000, 0x20069A50
FORMAT, WIDTH, HEIGHT, PITCH, ENABLE = (0x20069514, 0x20069518, 0x2006951C,
                                        0x20069A08, 0x2006952C)
TRIGGERS = (0x20068100, 0x20068104, 0x20068008)
STATUS_MASK, STATUS_WORD, CALLBACK_CELL = 0x200682A0, 0x200682B0, 0xC18067E8


class BatchSites(NamedTuple):
    dispatch: int
    appended: int
    batch_list: int
    list_init: int
    collect: int
    item_popped: int
    load_desc: int
    after_store: int
    lock: int
    unlock: int
    aligned_alloc: int
    geometry_table: int
    property_pages: tuple
    sender_args: int
    notice_case: int


BATCH = {
    'C1.62': BatchSites(0x1031D5B0, 0x1031D964, 0xC23D8828, 0x1034AF68, 0x103187A4,
                       0x10318804, 0x103188CC, 0x103188DC, 0x103DDCC0, 0x103DDC82,
                       0x1034B2DE, 0xC1888618, (0xC253B000, 0xC20CF000, 0xC20D0000),
                       0x103D0B3E, 0x1031E01A),
    'C1.70': BatchSites(0x1031DF24, 0x1031E2D8, 0xC23DB4C8, 0x1034BE8C, 0x10319118,
                       0x10319178, 0x10319240, 0x10319250, 0x103DEB98, 0x103DEB5A,
                       0x1034C202, 0xC1888A98, (0xC253E000, 0xC20D2000),
                       0x103D196E, 0x1031E98E),
}


def initial_data(trace, address, length):
    """Read an initialized RAM range from this build's original scatter source."""
    src, dest, size, routine = trace.unpack(0x10034000, '4I')
    assert dest <= address and address + length <= dest + size and routine == 0x1002006C
    return bytes(trace.cpu.mem_read(src + address - dest, length))


def trace_batch(trace, build, frame):
    """Follow normal frame admission and the count seed, without delivering a completion."""
    b, cpu = BATCH[build], trace.cpu
    state = POOL_SITES[build].notice_state
    ensure_page(trace, b.batch_list)
    frame_message = ARG + 0x200
    trace.put(frame_message + 8, 'I', frame)
    # Bootstrap the mode table from this master's own scatter row. The listed
    # property pages are covered by its BSS clear; no running-camera overrides.
    cpu.mem_write(b.geometry_table, initial_data(trace, b.geometry_table, 0x180))
    _, start, size, clear = trace.unpack(0x100340C0, '4I')
    for page in b.property_pages:
        assert clear == 0x10020088 and start <= page and page + 4096 <= start + size
        ensure_page(trace, page)

    allocations = []

    def allocate(cpu, pc, width, unused):
        size, kind, alignment = registers(cpu, R0, R1, R2)
        assert len(allocations) < 2 and alignment == 64
        assert (size, kind) == ((0x1584, 0), (0x33E8, 1))[len(allocations)]
        address = 0x34000000 + len(allocations) * 0x4000
        cpu.mem_map(address, 0x4000)
        allocations.append(address)
        cpu.reg_write(R0, address)
        return_from_service(cpu, pc, width, unused)

    def lock(cpu, pc, width, unused):
        cpu.reg_write(R0, 1)
        return_from_service(cpu, pc, width, unused)

    count_stores = []

    def count_store(cpu, access, address, width, value, unused):
        assert address == state + 0xA8 and width == 4
        count_stores.append((cpu.reg_read(PC), address, value))

    with code_hooks(trace, {b.lock: lock, b.unlock: return_from_service, b.aligned_alloc: allocate}):
        trace.run(b.list_init, b.batch_list, 1)
        assert cpu.reg_read(PC) == STOP
        assert not contents(trace, b.batch_list)
        enter(trace, b.dispatch, b.appended, STACK, (0x041A0008, frame_message))
        assert contents(trace, b.batch_list) == [frame]
        hook = cpu.hook_add(UC_HOOK_MEM_WRITE, count_store, begin=state + 0xA8, end=state + 0xAB)
        try:
            enter(trace, b.collect, b.item_popped, STACK, ())
        finally:
            cpu.hook_del(hook)
        assert not contents(trace, b.batch_list) and cpu.reg_read(R5) == frame
        phase, = trace.unpack(state + 6, 'B')
        expected, received = trace.unpack(state + 0xA8, '2I')
        assert (phase, expected, received) == (3, 1, 0)
        assert len(count_stores) == 1 and count_stores[0][2] == expected
        trace.advance(b.item_popped, b.after_store, thumb=True)
        record = cpu.reg_read(R4)
        descriptor = word(trace, frame + 0x68)
        assert record == allocations[0] and word(trace, record + 0x310) == descriptor
        assert word(trace, record + 0x360) == word(trace, frame + 0x70)
        # Two isolated windows, not a call chain. At the sender we supply only
        # the record register. Capture the native args before the indirect call;
        # don't install a success callback or dispatch a completion.
        callback_base = 0xC1864CD0 if build == 'C1.70' else 0xC1864858
        ensure_page(trace, callback_base)
        assert initial_data(trace, callback_base + 0x14, 4) == bytes(4)
        trace.run(b.sender_args, stop=b.sender_args + 8, regs=((R4, record),))
        assert cpu.reg_read(PC) == b.sender_args + 8
        event, argument, target = registers(cpu, R0, R1, R2)
        assert (event, argument, target) == (0x041B0003, record, 0)
        enter(trace, b.dispatch, b.notice_case, STACK, (event, argument))
        assert cpu.reg_read(R4) == record
        assert trace.unpack(state + 0xA8, '2I') == (expected, received)
        assert contents(trace, POOL_SITES[build].pool + 0x30) == [descriptor]
    return dict(admission_event=0x041A0008, list=b.batch_list, member=frame,
                collector_pc=b.collect, phase=phase, expected=expected, received=received,
                expected_count_stores=count_stores,
                record=record, load_pc=b.load_desc, descriptor_at_record_310=descriptor,
                separate_sender_window=dict(args_pc=b.sender_args, event=event, argument=argument,
                                            callback_cell=callback_base + 0x14, target=target),
                separate_decoder_window=dict(case_pc=b.notice_case, receiver='not executed'))


def run_registered(trace, build, frame, rows, enable):
    """Use the initializer's own descriptors, not a seeded ready-list member."""
    s, pool_sites = SITES[build], POOL_SITES[build]
    cpu, pool = trace.cpu, pool_sites.pool
    first_descriptor = rows[0]['descriptor']
    descriptors = [row['descriptor'] for row in rows]
    backing = [row['backing'] for row in rows]
    descriptor_reads, mmio_writes, backing_access = [], [], []
    sites_hit = []
    phase = 'frontend configuration'

    def hit(cpu, pc, width, unused):
        sites_hit.append((pc, registers(cpu, R0, R1, R4)))

    def record_read(cpu, access, address, width, value, unused):
        if width == 4:
            descriptor_reads.append((phase, cpu.reg_read(PC), address, word(trace, address)))

    def record_mmio(cpu, access, address, width, value, unused):
        if address in (FORMAT, WIDTH, HEIGHT, PITCH, ENABLE, STATUS_MASK, *TRIGGERS) or OUTPUT <= address < OUTPUT + 32:
            assert width == 4
            mmio_writes.append((phase, cpu.reg_read(PC), address, value))

    def record_backing(cpu, access, address, width, value, unused):
        backing_access.append((cpu.reg_read(PC), address, width))

    # Mode-0 command and geometry pointer stand in for the preceding controller.
    # The array at config_ram+0x24 and frontend register values are not seeded.
    command_table = REQUEST + 0x80
    trace.put(command_table + 0x1c, 'I', REQUEST)
    trace.put(REQUEST + 0x18, 'I', first_descriptor)
    for address in (0xC18096C4, 0xC1806798, s.config_ram, 0x20068000, FRONTEND):
        ensure_page(trace, address)
    # Restore the original selector/mask table, not a made-up mapping from
    # the enable to a status bit. MMIO itself still has no device backend.
    for address, size in ((0xC1806798, 0x234), (0xC18096C4, 0x28)):
        cpu.mem_write(address, initial_data(trace, address, size))
    assert word(trace, CALLBACK_CELL) == 0
    enter(trace, s.bind_callback, s.bind_callback + 10, STACK, ())
    assert word(trace, CALLBACK_CELL) == s.callback | 1
    cpu.mem_write(s.config_ram + 0x24, b'\xA5' * 16)
    cpu.mem_write(OUTPUT, b'\xA5' * 32)
    assert word(trace, frame + 0x68) == 0
    hooks = [cpu.hook_add(UC_HOOK_MEM_READ, record_read, begin=first_descriptor, end=descriptors[-1] + 0x37),
             cpu.hook_add(UC_HOOK_MEM_WRITE, record_mmio, begin=0x20068000, end=FRONTEND + 0xFFF),
             cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, record_backing,
                          begin=backing[0], end=backing[-1] + rows[-1]['span'] - 1)]
    markers = dict.fromkeys((s.command_branch, s.configure, s.shape_pointer, s.collect, s.publish,
                             s.enable_call_args, s.frame_store, s.key_read, s.callback), hit)
    try:
        with code_hooks(trace, markers):
            # Both runs execute the same Nikon command decoder; only its optional
            # output-configuration bit differs. Stop at the common continuation.
            cpu.reg_write(R2, command_table)
            enter(trace, s.command_entry, s.command_rejoin, STACK, (0x200 if enable else 0, 0))
            assert cpu.reg_read(R4) == 1
            assert word(trace, frame + 0x68) == 0
            status_after_command = word(trace, STATUS_WORD)
            ready = contents(trace, pool + 0x50)
            assert ready == (descriptors if enable else [])
            # Do not replace either the prepared entries or the stock empty-list refill.
            phase = 'frame assignment'
            trace.put(frame + 0x40, 'I', 1)
            trace.put(frame + 0x2C, 'I', 1)
            trace.run(pool_sites.select_pool, stop=pool_sites.frame_end, regs=((R4, frame),))
            assert cpu.reg_read(PC) == pool_sites.frame_end
    finally:
        for hook in hooks:
            cpu.hook_del(hook)

    selected = word(trace, frame + 0x68)
    assert selected == first_descriptor
    assert contents(trace, pool + 0x30) == [selected]
    assert selected not in contents(trace, pool + 0x10)
    hit_regs = dict(sites_hit)
    assert s.command_branch in hit_regs and (s.configure in hit_regs) == enable
    assert (s.enable_call_args in hit_regs) == enable and s.callback not in hit_regs
    assert hit_regs[s.frame_store][0] == selected and s.key_read in hit_regs
    output_writes = [(pc, address, value) for step, pc, address, value in mmio_writes
                     if step == 'frontend configuration' and OUTPUT <= address < OUTPUT + 32]
    source_reads = [(pc, address, value) for step, pc, address, value in descriptor_reads
                    if step == 'frontend configuration' and address in [desc + 0xC for desc in descriptors]]
    if enable:
        assert hit_regs[s.configure][0] == hit_regs[s.shape_pointer][2] == REQUEST
        assert hit_regs[s.collect][:2] == (pool, 0)
        assert hit_regs[s.publish][0] == s.config_ram
        assert trace.unpack(s.config_ram + 0x24, '4I') == tuple(backing)
        assert [(address, value) for _, address, value in output_writes] == list(
            zip(range(OUTPUT, OUTPUT + 32, 4), backing + [0] * 4))
        assert [(address, value) for _, address, value in source_reads] == list(
            zip([descriptor + 0xC for descriptor in descriptors], backing))
    else:
        assert trace.unpack(s.config_ram + 0x24, '4I') == (0xa5a5a5a5,) * 4
        assert trace.unpack(OUTPUT, '8I') == (0xa5a5a5a5,) * 8
        assert not source_reads and not output_writes
    assert any(step == 'frame assignment' and pc == s.key_read and address == selected + 0x34 and value == backing[0]
               for step, pc, address, value in descriptor_reads)
    assert not backing_access

    tag, _, pitch, width, height, _, _, _, _, base = trace.unpack(selected + 0x24, '2B7HI')
    assert (tag, pitch, width, height) == (2, 2272, 1514, 1006)
    assert base == backing[0]
    assert trace.unpack(selected + 0x18, '3I') == (0xA5A5A5A5,) * 3
    if enable:
        assert [word(trace, address) for address in (FORMAT, WIDTH, HEIGHT, PITCH)] == [6, width << 16, height << 16, pitch]
    assert (width * 3 // 2 + 15) & ~15 == pitch  # The native tag-2 pitch path.
    extent = pitch * height
    assert extent <= rows[0]['span']
    activation = [(pc, address, value) for _, pc, address, value in mmio_writes if address in (ENABLE, *TRIGGERS)]
    expected_activation = zip((s.enable_store, *s.trigger_stores), (ENABLE, *TRIGGERS),
                              (2, 0x80, 0x80, 0x200))
    assert activation == (list(expected_activation) if enable else [])
    if enable:
        written_addresses = [address for _, _, address, _ in mmio_writes]
        assert written_addresses.index(OUTPUT + 28) < written_addresses.index(ENABLE)
    mask_writes = [(pc, address, value) for _, pc, address, value in mmio_writes if address == STATUS_MASK]
    # The common command prologue sets 0x7 even with mask zero; selector
    # 0x200 adds bits 26/27, preserving those unrelated enables.
    assert [value for _, _, value in mask_writes] == ([7, 0x0C000007] if enable else [7])
    assert word(trace, 0xC18067E4 + 0x4C) == word(trace, STATUS_MASK)
    assert status_after_command == word(trace, STATUS_WORD) == 0

    result = dict(
        command_mask=0x200 if enable else 0, decoder_pc=s.command_entry, gate_pc=s.command_branch,
        ready_descriptors_before_issue=ready,
        object=dict(frame=frame, assignment_pc=s.frame_store, descriptor=selected, reserve_key_pc=s.key_read,
                    pool=pool, list_counts_after_reservation=counts(trace, pool)),
        surface=dict(constructor_pc=s.constructor, key_store_pc=s.key_store,
                     backing_pair=word(trace, selected + 4), ordinal=word(trace, selected + 8),
                     raw_base_at_0c=word(trace, selected + 0xC), tag=tag, pitch_bytes=pitch,
                     active_size=[width, height], backing_base=base, slot_capacity=rows[0]['span'],
                     row_extent=[base, base + extent], shape_offset=0x24, base_offset=0x34),
        request=dict(entry_pc=s.configure, command_table=command_table,
                     parameters=REQUEST, geometry_reference=first_descriptor,
                     shape_pointer_pc=s.shape_pointer, collect_call_pc=s.collect,
                     publish_call_pc=s.publish, configuration=s.config_ram, output_descriptor_reads=source_reads,
                     output_register_writes=output_writes,
                     geometry_register_writes=[(pc, address, value) for _, pc, address, value in mmio_writes
                                               if address in (FORMAT, WIDTH, HEIGHT, PITCH)]) if enable else None,
        launch=dict(activation_stores=activation) if enable else None,
        callback_registration=dict(caller_pc=s.bind_callback, selector=0x200, cell=CALLBACK_CELL,
                                   target=s.callback, status_mask_writes=mask_writes,
                                   status_register=STATUS_WORD, status_after_configuration=status_after_command,
                                   device_irq_source='not modeled',
                                   guest_readback_entries=[pc for pc, _ in sites_hit if pc == s.callback]),
        configuration_and_assignment_cpu_backing_accesses=backing_access,
        device_writes=None, corresponding_completion=None)
    result['batch'] = trace_batch(trace, build, frame)
    return result


def replay(data, build):
    def run(enable):
        return run_case(data, build, True, continue_from_registration=lambda trace, frame, rows:
                        run_registered(trace, build, frame, rows, enable))

    enabled, withheld = run(True), run(False)
    assert enabled['object']['descriptor'] == withheld['object']['descriptor']
    assert enabled['surface'] == withheld['surface']
    assert enabled['batch'] == withheld['batch']
    assert withheld['request'] is None and withheld['launch'] is None
    return dict(build=build, module=MODULES[build], master_sha256=BUILDS[build][0], load_base=BASE,
                status='PASS', hypothesis='frontend output programming and enable supported; device fill open',
                question='Do stock output registers and the enable target the same backing later selected at frame+0x68?',
                control='same pool and frame flags, stock decoder mask zero instead of 0x200',
                substitutions=['mode-0 configuration, selecting first native descriptor as request geometry reference',
                               'backing catalog/range, caller frame flags, heap, uncontended locks',
                               'driver selector table and handles from stock scatter; frontend MMIO as RAM',
                               'externally delivered admission message with issued frame; single-CPU collection',
                               'geometry bootstrap words from stock scatter; properties at their BSS state',
                               'separate software event decoder entry only, no synthetic completion',
                               'no sensor data, frontend DMA, scheduler, or device IRQ in this window'],
                evidence_levels=dict(output_request_and_enable='observed in guest',
                                     device_pixel_writes='not observed',
                                     matching_device_completion='not observed',
                                     input_frame_identity='not established', exposure_identity='not established'),
                first_missing='frontend device consumes the programmed slot and writes samples after enable',
                enabled=enabled, command_absent=withheld)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    parser.add_argument('--check', type=Path, help='compare with the saved two-build JSON trace')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without optimization to keep trace assertions enabled')
    try:
        data = load_master(args.master, args.build)
    except (OSError, ValueError, ImportError) as error:
        print(json.dumps(dict(build=args.build, status='BLOCKED', error=str(error))))
        return 2
    try:
        result = replay(data, args.build)
    except (AssertionError, UcError) as error:
        print(json.dumps(dict(build=args.build, status='FAIL', error=str(error))))
        raise
    observed = format_hex(result)
    if args.check:
        try:
            expected = json.loads(args.check.read_text(encoding='utf-8'))[args.build]
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f'{args.build} BLOCKED: cannot read saved trace: {error}')
            return 2
        if expected != observed:
            print(f'{args.build} FAIL: replay differs from saved trace')
            return 1
        print(f'{args.build} PASS: matched saved surface and batch trace')
    else:
        print(json.dumps(observed, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
