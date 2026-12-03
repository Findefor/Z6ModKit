"""Original controller mode publication, open request and metadata admission checks."""

from contextlib import contextmanager
from typing import NamedTuple

from unicorn.arm_const import UC_ARM_REG_R9 as SB, UC_ARM_REG_R11 as FP

from analyze_frame_producer import CFG, RAM, STOP
from compare_hdmi_card import SITES as VIDEO
from trace_card_avc import ENCODER, SERIES
from trace_card_wait import enter
from trace_mipu_wait import R0, R1, R4, R5, R7, code_hooks, ensure_page, registers, return_from_service, word


class ControllerSites(NamedTuple):
    configuration: int
    select: int
    selected_12: int
    open_request: int
    opener: int
    controller: int
    buffer_init_call: int
    buffer_init: int
    buffer_address: int
    ready: int
    capture: int
    process_frame: int
    fallback: int
    publication: int
    publish_pair: int
    resource_base: int
    surface_reader: int
    bss_pages: tuple


SITES = {
    'C1.70': ControllerSites(0x1031ed5e, 0x1031ee56, 0x10315946, 0x1031ef52, 0x103d2890,
                             0xc1864cd0, 0x10436d98, 0x10273dd0, 0x10273ea2, 0x10273f26,
                             0x102355c8, 0x1022edac, 0x1022ee16, 0x102744de, 0x10273fea, 0xc26ad4d8,
                             0x103aad24, (0xc2a4b000, 0xc1f7a000, 0xc26ad000, 0xc21de000, 0xc21df000)),
    'C1.62': ControllerSites(0x1031e3ea, 0x1031e4e2, 0x10314fd2, 0x1031e5de, 0x103d1a60,
                             0xc1864858, 0x10435eb0, 0x10273c94, 0x10273d66, 0x10273dea,
                             0x10235508, 0x1022ecec, 0x1022ed56, 0x102743a2, 0x10273eae, 0xc26aa818,
                             0x103a9ff8, (0xc2a48000, 0xc1f77000, 0xc26ab000, 0xc21db000, 0xc21dc000)),
}
STACK = RAM + 0xd4000
HEAP = RAM + 0xd0000


@contextmanager
def saved_cpu(trace):
    context = trace.cpu.context_save()
    ensure_page(trace, STACK - 0x1000)
    try:
        yield trace.cpu
    finally:
        trace.cpu.context_restore(context)


def publish_controller_mode(trace, version, config=CFG):
    """Use the production selector and its caller's store with the fixture's existing configuration."""
    s = SITES[version]
    visited = []

    def observe(cpu, pc, width, unused):
        visited.append(pc)

    with saved_cpu(trace) as cpu:
        # The prologue obtains the mode-state object from this master's literal.
        enter(trace, s.configuration, s.configuration + 0x10, STACK - 0x80, ())
        owner = cpu.reg_read(FP)
        before, = trace.unpack(owner + 3, 'B')
        cpu.reg_write(R7, config)
        with code_hooks(trace, {pc: observe for pc in (VIDEO[version].mode_selector, s.selected_12, s.select + 0xc)}):
            trace.advance(s.select, s.select + 0x10, thumb=True)
        mode = cpu.reg_read(R4)
        assert visited == [VIDEO[version].mode_selector, s.selected_12, s.select + 0xc]
        assert trace.unpack(owner + 3, 'B') == (mode,) == (0x12,)
        return {'config': config, 'previous': before, 'mode': mode, 'global': owner + 3,
                'selector': visited[0], 'mode_instruction': visited[1], 'writer': visited[2]}


def open_controller(trace, version, publication):
    """Issue the selected four-byte open request through its original caller's ABI window."""
    s = SITES[version]
    mode, slot = publication['mode'], publication['global']
    assert trace.unpack(slot, 'B') == (mode,)
    source, dest, length, routine = trace.unpack(0x10034000, '4I')
    assert routine == 0x1002006c and dest <= s.controller < dest + length - 2
    rom = source + s.controller + 1 - dest
    assert trace.unpack(rom, '2B') == trace.unpack(s.controller + 1, '2B') == (0, 0)
    observed = []

    def observe(cpu, pc, width, unused):
        observed.append((pc, cpu.reg_read(R0)))

    with saved_cpu(trace) as cpu:
        # R4 holds the selector's result at both native call sites in the configurator.
        # This window starts at request serialization, after the outer success branch.
        enter(trace, s.configuration, s.configuration + 0x10, STACK - 0x80, ())
        assert cpu.reg_read(SB) == 0
        cpu.reg_write(R4, mode)
        with code_hooks(trace, {pc: observe for pc in (s.opener, s.opener + 0x7a, s.opener + 0x90)}):
            enter(trace, s.open_request, s.open_request + 0xe, STACK - 0x40, ())
        assert observed == [(s.opener, STACK - 0x40), (s.opener + 0x7a, mode), (s.opener + 0x90, 1)]
        assert word(trace, STACK - 0x40) == mode and cpu.reg_read(R0) == 1
    assert trace.unpack(s.controller + 1, '2B') == (1, mode)
    return dict(controller=s.controller, startup_source=rom, initial=[0, 0], state=1, mode=mode,
                call=s.open_request + 0xa, opener=s.opener, mode_write=observed[1][0], state_write=observed[2][0])


def prepare_controller_buffers(trace, version):
    """Run the boot constructor for the eight fixed-size, double-buffered metadata objects."""
    s, os = SITES[version], ENCODER[version]
    ensure_page(trace, s.resource_base)
    ensure_page(trace, HEAP)
    heap = HEAP
    allocations = []

    # Use the same heap and uncontended mutex boundaries as the card replay.
    def allocate(cpu, pc, width, unused):
        nonlocal heap
        size, arena = registers(cpu, R0, R1)
        assert arena == 0 and size > 0 and heap + size <= HEAP + 0x1000
        allocations.append((heap, size))
        cpu.reg_write(R0, heap)
        heap += (size + 7) & ~7
        return_from_service(cpu, pc, width, unused)

    with saved_cpu(trace) as cpu:
        assert not any(trace.cpu.mem_read(s.resource_base, 8 * 0x18))
        with code_hooks(trace, {os.heap_alloc: allocate, os.mutex_init: return_from_service}):
            enter(trace, s.buffer_init_call, s.buffer_init, STACK - 0x40, ())
            trace.advance(s.buffer_init, s.buffer_init_call + 4, thumb=True)
        assert [x[1] for x in allocations] == [2 * n for n in (4, 10, 11, 0x202, 0x202, 32, 20, 0x98)]
        rows = []
        for index in (1, 2):
            enter(trace, s.buffer_address, STOP, STACK - 0x40, (index,))
            buffer = cpu.reg_read(R0)
            count, backing = trace.unpack(buffer, '2I')
            assert (buffer, backing, 2 * count) == (s.resource_base + 0x18 * index, *allocations[index])
            assert word(trace, buffer + 0x14) == 0
            enter(trace, s.ready, STOP, STACK - 0x40, (index,))
            assert cpu.reg_read(R0) == 0
            rows.append(dict(index=index, object=buffer, length=count, backing=backing, published=0, ready=0))
    return dict(call=s.buffer_init_call, constructor=s.buffer_init, readiness=s.ready, buffers=rows)


def probe_controller_admission(trace, version, frame):
    """Enter the constructor on this frame and stop at its observed rejection before cleanup."""
    s = SITES[version]
    gate = SERIES[version].controller_gate
    constructor = gate - 0x3a
    state, mode = trace.unpack(s.controller + 1, '2B')
    assert (state, mode) in ((0, 0), (1, 0x12))
    assert trace.unpack(frame + 0xd, 'B') == (0x12,) and word(trace, frame + 0x270)
    stop = gate + 0x18 if state == 0 else constructor + 0x1dc
    returned = constructor + 0xc0
    allocations = (constructor + 0x106, constructor + 0x114)
    observed = {site: [] for site in (s.ready, returned, *allocations)}

    def observe(cpu, pc, width, unused):
        observed[pc].append(cpu.reg_read(R0))

    with saved_cpu(trace) as cpu:
        with code_hooks(trace, dict.fromkeys(observed, observe)):
            enter(trace, constructor, stop, STACK - 0x40, (frame,))
        assert cpu.reg_read(R5) == 0 and not any(observed[site] for site in allocations)
        assert (observed[s.ready], observed[returned]) == (([1], [0]) if state else ([], []))
    return dict(constructor=constructor, frame=frame, gate=gate, state=state, mode=mode,
                checked=observed[s.ready], readiness=observed[returned], stop=stop, allocation_calls=0)


def probe_metadata_producer(trace, version, frame):
    """Trace the synchronous metadata path until a genuine return or missing input surface."""
    s = SITES[version]
    # These globals are in this master's zero-fill startup entry. Mapping a missing
    # page supplies only its reset contents; any already-live page is retained.
    _, base, length, clear = trace.unpack(0x100340c0, '4I')
    assert clear == 0x10020088
    for page in s.bss_pages:
        assert base <= page < base + length
        ensure_page(trace, page)
    first = s.process_frame + 0x24
    visited = []

    def observe(cpu, pc, width, unused):
        visited.append((pc, cpu.reg_read(R0)))

    with saved_cpu(trace) as cpu:
        pcs = (s.capture, first, s.fallback + 0xc, s.surface_reader, s.publication, s.publish_pair)
        with code_hooks(trace, dict.fromkeys(pcs, observe)):
            enter(trace, s.process_frame, first, STACK - 0x40, (frame,))
            predicate = cpu.reg_read(R0)
            stop = s.surface_reader + 0xc if predicate else STOP
            trace.advance(first, stop, thumb=True)
        config = word(trace, frame + 0x144)
        result = dict(frame=frame, entry=s.process_frame, first_predicate=s.capture, predicate_result=predicate,
                      publication_entry=s.publication, pair_writer=s.publish_pair, publication_calls=0)
        if predicate:
            assert visited == [(s.capture, frame), (first, 1), (s.surface_reader, frame)]
            assert word(trace, frame + 0x70) == cpu.reg_read(R0) == 0
            result.update(surface_field=frame + 0x70, surface=0, stop=stop, required_read=0x1e, width=2)
        else:
            assert visited == [(s.capture, frame), (first, 0), (s.fallback + 0xc, config)]
            assert word(trace, config + 0x2dd0) == 0
            result.update(fallback_field=config + 0x2dd0, value=0, branch=s.fallback + 0xc)
        assert all(word(trace, s.resource_base + 0x18 * i + 0x14) == 0 for i in (1, 2))
    return result


def probe_configuration_prefix(data, version):
    """Follow the configurator towards open, then check native transport IRQ registration separately."""
    from trace_card_avc import completion_fixture, prepare_series_pool

    s = SITES[version]
    transport, load, irq_return = {
        'C1.70': (0x1038aa6e, 0x1038a75a, 0x103a294a),
        'C1.62': (0x10389d5a, 0x10389a46, 0x103a1c1e),
    }[version]
    events = []

    def record(cpu, pc, width, unused):
        events.append((pc, *registers(cpu, R0, R1)))

    with completion_fixture(data, version, prepare_card=prepare_series_pool) as (trace, flags, *_):
        with saved_cpu(trace) as cpu:
            enter(trace, s.configuration, s.configuration + 0x10, STACK - 0x80, ())
            mode_field = cpu.reg_read(FP) + 3
            cpu.reg_write(R7, CFG)
            with code_hooks(trace, dict.fromkeys((s.select + 0xc, transport, s.opener), record)):
                trace.advance(s.select, load, thumb=True)
            holder = cpu.reg_read(R4)
            assert [pc for pc, *_ in events] == [s.select + 0xc, transport]
            assert trace.unpack(mode_field, 'B') == (0x12,) and events[-1][1:] == (4, 0x13)
            assert trace.unpack(holder, '2I') == (0, 0) and cpu.reg_read(R0) == 0
            prefix = dict(start=s.select, mode_field=mode_field, mode=0x12, transport=transport,
                          arguments=events[-1][1:], object_fields=holder, pointer=0,
                          stop=load, required_read=0, width=4, opener_calls=0)

            # The stock boot caller fetches the ROM IRQ description table and stores its address.
            # Resume the first transport initialization phase separately. Observe the actual SVC
            # result before the IRQ wrapper replaces R0 with its own constant return value.
            enter(trace, 0x1020004a, 0x102001aa, STACK - 0x40, ())
            irq_descriptors = word(trace, 0xc1800024)
            assert irq_descriptors == cpu.reg_read(R5) and irq_descriptors >= 0x10020000
            define_irq = 0x80430200
            vector = word(trace, 0x10100024)
            table = word(trace, word(trace, vector + 0x3c) + 0x1bc)
            kernel = word(trace, table + 4 * ((define_irq >> 16) - 0x10000))
            flags.services[define_irq] = kernel
            events.clear()
            with code_hooks(trace, dict.fromkeys((kernel, kernel + 0x14), record)):
                enter(trace, 0x10201444, irq_return, STACK - 0x40, (1,))
            assert len(events) == 2 and events[0][:2] == (kernel, 0x7f)
            flags_arg, handler = trace.unpack(events[0][2], '2I')
            count_field = events[1][1]
            status = cpu.reg_read(R0)
            assert word(trace, count_field) == 0 and status == 0xffef0000
            assert trace.unpack(s.controller + 1, '2B') == (0, 0)
            registration = dict(boot=0x10201444, descriptors=irq_descriptors, irq=0x7f,
                                attributes=flags_arg, handler=handler, service=define_irq, kernel=kernel,
                                irq_count_field=count_field, irq_count=0, stop=irq_return, result=status)
    return dict(selector_to_transport=prefix, native_irq_registration=registration)
