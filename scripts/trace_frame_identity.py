"""Probe completion and AVC descriptor boundaries on a verified local Z6 II master."""
import argparse
import hashlib
import json
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

from unicorn import UC_HOOK_CODE, UcError
from unicorn.arm_const import (UC_ARM_REG_LR as LR, UC_ARM_REG_PC as PC,
                               UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1, UC_ARM_REG_R2 as R2,
                               UC_ARM_REG_R4 as R4, UC_ARM_REG_R5 as R5, UC_ARM_REG_R6 as R6,
                               UC_ARM_REG_R8 as R8, UC_ARM_REG_R9 as R9)

from analyze_frame_producer import ARG, BUILDS, CTX, EVENT, JOB, OBJ, STACK, STOP, Trace, load_master
from compare_hdmi_card import SITES as VIDEO, prepare_job
from trace_card_format import assign_channels, ensure_page, write_terminal
from trace_mipu_surface import SITES as SURFACES


class MipuSites(NamedTuple):
    setup: int
    arm: int
    irq: tuple
    raw_branch: tuple
    mask_setup: int
    event_object: tuple
    event_service: int
    image_event: int
    counter: int


MIPU = {
    'C1.70': MipuSites(0x102e7234, 0x102e72d0, (0x1036baec, 0x1036bab0),
                       (0x102e722a, 0x102e7190), 0x102bf91c,
                       (0xc1d52938, 0xc1d52a8c), 0x10104844, 0x102646cc, 0xc1864860),
    'C1.62': MipuSites(0x102e6f28, 0x102e6fc4, (0x1036b2f0, 0x1036b2b4),
                       (0x102e6f1e, 0x102e6e84), 0x102bf568,
                       (0xc1d4feb8, 0xc1d5000c), 0x10104810, 0x10264590, 0xc18643e8),
}


class IipSites(NamedTuple):
    irq: int
    job_context: int
    set_callback: int
    get_callback: int


IIP = {
    'C1.70': IipSites(0x103bf564, 0x103b70dc, 0x103b705e, 0x1038bfbe),
    'C1.62': IipSites(0x103be7c8, 0x103b6380, 0x103b6302, 0x1038b2aa),
}


class AvcSites(NamedTuple):
    initialise_pool: int
    seed_slot: int
    ring_put: int
    ring_take: int
    wrapper: int


AVC = {
    'C1.70': AvcSites(0x102ccbba, 0x102ccc4a, 0x104a50ea, 0x104a518c, 0x104a43ca),
    'C1.62': AvcSites(0x102cc806, 0x102cc896, 0x104a421a, 0x104a42bc, 0x104a34fa),
}


@contextmanager
def code_hooks(trace, callbacks):
    hooks = [trace.cpu.hook_add(UC_HOOK_CODE, callback, begin=site, end=site)
             for site, callback in callbacks.items()]
    try:
        yield
    finally:
        for hook in hooks:
            trace.cpu.hook_del(hook)


def return_from_service(cpu, address, size, unused):
    cpu.reg_write(PC, cpu.reg_read(LR))


def skip_call(cpu, address, size, unused):
    assert size == 4
    cpu.reg_write(PC, (address+4) | 1)


def calls_to_event(trace, site, events):
    def event_service(cpu, address, size, unused):
        events.append((cpu.reg_read(R0), cpu.reg_read(R1)))
        return_from_service(cpu, address, size, unused)
    return code_hooks(trace, {site: event_service})


def initialise_ram(trace, address, size):
    """Copy this data block from the firmware's first startup copy record."""
    source, destination, length, routine = trace.unpack(0x10034000, '4I')
    assert routine == 0x1002006c and destination <= address
    assert address+size <= destination+length
    ensure_page(trace, address)
    ensure_page(trace, address+size-1)
    data = trace.cpu.mem_read(source+address-destination, size)
    trace.cpu.mem_write(address, bytes(data))


def mipu_completion(trace, version, event_setter):
    sites = MIPU[version]
    state = 0xc18095cc
    callbacks = 0xc1801ed4
    initialise_ram(trace, state, 0x58)
    initialise_ram(trace, callbacks, 8)
    assert trace.unpack(state+0x18, '2I') == (0, 0)
    deliveries, raw_events = [], []
    for instance, irq in enumerate(sites.irq):
        mmio = 0x20380000 + (instance << 18)
        ensure_page(trace, mmio)
        handle = sites.event_object[instance]+0x14c
        ensure_page(trace, handle)
        trace.put(handle, 'I', instance+1)
        trace.put(OBJ+4, 'B', instance)
        trace.run(sites.setup, OBJ, 0, 0, stop=sites.setup+0x48)
        assert trace.unpack(callbacks+4*instance, 'I')[0] & 1
        guard = state+0x2c+4*instance
        events, counts = [], []
        with calls_to_event(trace, sites.event_service, events):
            for rearm, status in ((True, 0), (False, 2), (False, 2), (True, 2)):
                if rearm:
                    trace.run(sites.arm, stop=sites.arm+0x14, regs=((R4, OBJ), (R8, state)))
                    assert trace.unpack(guard, 'B') == (1,)
                trace.put(mmio+0x24, 'I', status)
                trace.run(irq)
                counts.append((len(events), trace.unpack(guard, 'B')[0]))
        assert counts == [(0, 1), (1, 0), (1, 0), (2, 0)]
        assert events == [(instance+1, 0x20)]*2
        deliveries.append(counts)

    trace.run(sites.mask_setup)
    assert trace.unpack(state+0x18, '2I') == (0x1402, 0x1402)
    for instance, irq in enumerate(sites.irq):
        mmio = 0x20380000 + (instance << 18)
        trace.put(mmio+0x24, 'I', 4)
        trace.run(irq)
        trace.put(mmio+0x24, 'I', 0x1000)
        trace.run(irq, stop=sites.raw_branch[instance])
        event = tuple(trace.cpu.reg_read(reg) for reg in (R0, R1, R2))
        assert event == (0x42190805, 0x1000, 0)
        raw_events.append(event)

    # Execute the image-task consumer separately. The IRQ's callback pointer
    # was zero in the startup state, so this call is a controlled injection.
    initialise_ram(trace, sites.counter-0x88, 0x120)
    first, = trace.unpack(sites.counter, 'I')
    assert trace.unpack(sites.counter+0x1c, 'I') == (0,)  # no suppression
    source = trace.unpack(sites.counter+0x84, '2I')
    flags, sequence = [], []
    message, status, _ = raw_events[0]
    with calls_to_event(trace, event_setter, flags):
        for raw in (0, status, status):
            trace.run(sites.image_event, message, raw)
            sequence.append(trace.unpack(sites.counter, 'I')[0])
    assert sequence == [first, first+1, first+2]
    assert [bits for _, bits in flags] == [0x400000, 8]*2
    assert trace.unpack(sites.counter+0x8c, '2I') == source
    return {'irq': [hex(site) for site in sites.irq], 'one_shot_counts_and_guards': deliveries,
            'raw_event_status_and_callback': [[hex(value) for value in row] for row in raw_events],
            'injected_message_counter': sequence}


def iip_completion(trace, version, event_setter):
    sites = IIP[version]
    register = trace.s.port_dispatch-0x17c
    trace.run(register+0x12, stop=register+0x16)
    assert (trace.cpu.reg_read(R0), trace.cpu.reg_read(R1)) == (0x66, sites.irq | 1)

    writer = trace.s.channel_writer+0x274
    driver, callbacks = trace.unpack(writer+0x262, '2I')
    initialise_ram(trace, driver, 0x150)
    ensure_page(trace, callbacks)
    scheduler, = trace.unpack(sites.get_callback+0xc6, 'I')
    ensure_page(trace, scheduler)
    ensure_page(trace, 0xc180953c)
    trace.put(0xc180953c+0xc, 'I', 1)  # platform device is already open
    channel = 0x35
    entry, settings, parser_arg = ARG+0x100, ARG+0x200, ARG+0x300
    trace.put(entry, 'BB10xI', 0x0a, channel, settings)
    index = channel-0x31
    raw, event_bit = trace.unpack(driver+0x18+8*index, '2I')
    assert (raw, event_bit) == (0x10, 0x10)
    events, flags = [], []
    parser = VIDEO[version].port_parser
    for job_slot in (0, 1):
        trace.run(sites.job_context, job_slot)
        job = trace.cpu.reg_read(R0)
        ensure_page(trace, job)
        trace.put(job+0x30, 'I', job_slot)
        trace.run(sites.set_callback, job)
        trace.put(scheduler+4*job_slot, 'I', job)
        trace.put(parser_arg+0x14, 'I', job_slot)
        trace.run(parser+0x132, stop=parser+0x13a,
                  regs=((R4, settings+0x1c), (R5, parser_arg)))
        expected, = trace.unpack(job+0x44, 'I')
        assert expected & 1 and trace.unpack(settings+0x8c, 'I') == (expected,)
        with code_hooks(trace, {writer+offset: skip_call for offset in (0x0e, 0x1c, 0x22)}):
            trace.run(writer, entry)
        assert trace.unpack(callbacks+4*index, 'I') == (expected,)

        with calls_to_event(trace, event_setter, events):
            for raw_status in ((0, raw, raw) if job_slot == 0 else (raw,)):
                trace.put(0x20100018, '3I', 0, raw_status, 0)
                trace.run(sites.irq)
        expected_events = [(job+0x2c, 0x20)] * (2 if job_slot == 0 else 1)
        assert events[len(flags):] == expected_events
        flags.extend(expected_events)
    return {'irq': hex(sites.irq), 'channel': hex(channel), 'raw_status': hex(raw),
            'event_targets_and_flags': [(hex(dst), hex(bits)) for dst, bits in events]}


def avc_slots(trace, version, lock, unlock):
    sites = AVC[version]
    surface = SURFACES[version]
    acquire = surface.frame_source+0x80
    trace.run(acquire, stop=acquire+4)
    pool = trace.cpu.reg_read(R1)
    ensure_page(trace, pool)
    ensure_page(trace, pool+0xf0)
    heap = ARG+0x2000

    def allocate(cpu, address, size, unused):
        nonlocal heap
        size = cpu.reg_read(R0)
        assert size in (0, 12), size
        cpu.reg_write(R0, heap if size else 0)
        heap += 16 if size else 0
        return_from_service(cpu, address, size, unused)

    def copy_record(cpu, address, size, unused):
        dst, src, count = (cpu.reg_read(reg) for reg in (R0, R1, R2))
        assert count == 20
        cpu.mem_write(dst, bytes(cpu.mem_read(src, count)))
        skip_call(cpu, address, size, unused)

    def copy_at_adapter(cpu, address, size, unused):
        append_results.append(cpu.reg_read(R0))

    def stop_adapter(cpu, address, size, unused):
        cpu.emu_stop()

    ring = trace.unpack(sites.ring_take+0x4c, 'I')[0]+0x5c
    lock_state = trace.unpack(sites.wrapper+0x116, 'I')[0]
    for address in (ring, ring+0x25c, lock_state):
        ensure_page(trace, address)
    counter = ARG+0x1a00
    trace.put(counter+0xcc, 'I', 0xffffffff)
    trace.put(ring+0x258, '2I', 28, 28)
    trace.put(EVENT+0xc, 'I', CTX)
    video = VIDEO[version]
    adapter = trace.s.adapter
    append_results, accepted_counts, iip_planes = [], [], []

    def take():
        out = ARG+0x900
        trace.run(sites.ring_take, out)
        assert trace.cpu.reg_read(R0) == 1
        read, = trace.unpack(ring+0x25c, 'I')
        assert bytes(trace.cpu.mem_read(ring+20*read, 20)) == bytes(20)
        return read, bytes(trace.cpu.mem_read(out, 20))

    def offer(*, draw_slot=True, accepted=True):
        if draw_slot:
            trace.run(acquire, stop=acquire+0x0e, regs=((R4, CTX),))
        selected, = trace.unpack(CTX+0xa8, 'I')
        if draw_slot:
            trace.run(video.snapshot, CTX, JOB+4)
            assert trace.unpack(JOB+0x738, 'I') == (selected,)
            trace.run(video.job_builder, JOB, *job_args, stop=video.job_builder+0xf4)
            nodes, count = trace.unpack(job_args[0], 'IB')
            terminal = nodes+21*16
            assert count == 28 and trace.unpack(terminal+2, 'B') == (0x15,)
            assign_channels(trace, version, nodes, count)
            words = write_terminal(trace, terminal)
            assert words[4:6] == (3984, 3984) and words[9:11] == trace.unpack(selected+0x2c, '2I')
            iip_planes.append([hex(addr) for addr in words[9:11]])
        trace.run(trace.s.event_a8, EVENT, stop=trace.s.submit)
        args = trace.cpu.reg_read(R0)
        assert trace.unpack(args, '3I') == (selected+0x18, 1, 0)
        # Model the asynchronous transfer of the three-word request and of
        # the worker's resulting stack record to the AVC adapter.
        handoff = ARG+0xa00
        trace.cpu.mem_write(handoff, bytes(trace.cpu.mem_read(args, 12)))
        copy = trace.s.copy_to_queue
        trace.run(copy, stop=copy+0x18, regs=((R8, handoff), (R9, 0)))
        packet = bytes(trace.cpu.mem_read(STACK, 32))
        assert packet[:28] == bytes(trace.cpu.mem_read(selected+0x18, 28))
        trace.cpu.mem_write(STACK+0x28, packet)
        trace.run(adapter, stop=adapter+0x4e, regs=((R4, counter), (R6, 0)))
        record_at = trace.cpu.reg_read(R0)
        width, height, y, pitch_y, _, c, pitch_c, _ = trace.unpack(record_at, 'HHIHHIHH')
        crop, = trace.unpack(selected+0x26, 'H')
        assert ((width, height), (pitch_y, pitch_c)) == ((3840, 2160), (3984, 3984))
        assert (y, c) == tuple(addr+crop for addr in trace.unpack(selected+0x2c, '2I'))
        record = bytes(trace.cpu.mem_read(record_at, 20))
        before, = trace.unpack(counter+4, 'I')
        trace.cpu.emu_start((adapter+0x4e) | 1, STOP, count=5000)
        assert append_results[-1] == int(accepted)
        assert trace.cpu.reg_read(PC) == adapter+(0x78 if accepted else 0x82)
        after, = trace.unpack(counter+4, 'I')
        assert after == before+int(accepted)
        accepted_counts.append(after)
        index, = trace.unpack(selected+8, 'I')
        return index, record, [hex(y), hex(c)]

    hooks = {lock: return_from_service, unlock: return_from_service,
             surface.heap_alloc: allocate, surface.heap_free: return_from_service,
             sites.wrapper+8: skip_call, sites.wrapper+0x22: skip_call,
             sites.ring_put+0x42: copy_record, sites.ring_take+0x2c: copy_record,
             adapter+0x52: copy_at_adapter, adapter+0x78: stop_adapter, adapter+0x82: stop_adapter}
    with code_hooks(trace, hooks):
        trace.run(sites.initialise_pool, pool, 0, 0)
        for offset, index in ((0x400, 1), (0x500, 2)):
            trace.construct(2, False, index)
            slot = ARG+offset
            slot_base, = trace.unpack(ARG, 'I')
            trace.cpu.mem_write(slot, bytes(trace.cpu.mem_read(OBJ, 0x68)))
            trace.put(slot+4, 'I', slot+0x70)
            trace.put(slot+0x70, 'I', slot_base)
            trace.run(sites.seed_slot, slot, index, pool)

        mode, job, job_args, *_ = prepare_job(trace, video, 1, 0, 0)
        assert (mode, job) == (0x10, 0x0a)
        first, second = offer(), offer()
        assert (first[0], second[0]) == (1, 2) and first[1] != second[1]
        assert [take(), take()] == [(29, first[1]), (0, second[1])]
        repeated = offer(draw_slot=False)
        assert repeated == second and take() == (1, second[1])
        reused = offer()
        assert reused == first and take() == (2, first[1])
        trace.run(sites.ring_take, ARG+0x900)
        assert trace.cpu.reg_read(R0) == 0

        # Fill through the original append to exercise real full detection.
        frame = ARG+0x980
        trace.cpu.mem_write(frame, first[1])
        for _ in range(29):
            trace.run(sites.ring_put, frame)
            assert trace.cpu.reg_read(R0) == 1
        full_ring = bytes(trace.cpu.mem_read(ring, 0x260))
        offer(draw_slot=False, accepted=False)
        assert bytes(trace.cpu.mem_read(ring, 0x260)) == full_ring
    assert append_results == [1, 1, 1, 1, 0]
    assert trace.unpack(counter+4, 'I') == (4,)
    return {'put_take': [hex(sites.ring_put), hex(sites.ring_take)], 'ring_positions': [29, 0, 1, 2],
            'pool_indices': [first[0], second[0], repeated[0], reused[0]],
            'iip_plane_pairs': iip_planes, 'avc_plane_pairs': [first[2], second[2]],
            'append_results': append_results, 'adapter_accepted_counts': accepted_counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('version', choices=tuple(MIPU))
    parser.add_argument('source', type=Path, help='Original EG master or supported local C1.62 package.')
    args = parser.parse_args()
    if not __debug__:
        print(f'BLOCKED {args.version} — run without -O to enable trace assertions')
        return 1
    try:
        data = load_master(args.source, args.version)
    except (ImportError, OSError, ValueError) as exc:
        print(f'BLOCKED {args.version} — {exc}')
        return 1

    sites = BUILDS[args.version][1]
    event_setter = sites.clear+0x98
    lock, unlock = sites.copy-0x2c, sites.copy-0x32
    result = {'master_sha256': hashlib.sha256(data).hexdigest()}
    try:
        result['mipu'] = mipu_completion(Trace(data, sites), args.version, event_setter)
        result['iip'] = iip_completion(Trace(data, sites), args.version, event_setter)
        result['avc'] = avc_slots(Trace(data, sites), args.version, lock, unlock)
    except (AssertionError, UcError):
        print(f'FAIL {args.version} — a completion or queue control did not match', flush=True)
        raise
    print(f'PASS {args.version} — {json.dumps(result, sort_keys=True)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
