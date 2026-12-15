"""Mode-6 frame construction and capture graph launch in the resident W8 bench."""

from typing import NamedTuple

from unicorn.arm_const import UC_ARM_REG_R11 as FP, UC_ARM_REG_LR as LR

from analyze_frame_input import SOURCE
from avc_producer_stream import frame_addresses
from avc_w8_graph import SCHED_STACK, WORK_BASE, states
from avc_w8_lifetime import GRAPH_QUEUE
from check_pool_origin import contents
from trace_card_avc import (CAPTURE, ENCODER, GRAPH_COMMAND, INPUT_SUPPLIER, PARAMETER, SCHEDULER,
                            SCHEDULER_TCB, SERIES, prepare_input_supplier, source_probe)
from trace_card_controller import SITES as CONTROLLER, open_controller
from trace_mipu_registration import SP, resume
from trace_resource50 import SITES as BOOT
from trace_card_wait import enter, select_task
from trace_mipu_wait import (R0, R1, R2, R4, R5, R7, SET, STOP, code_hooks, ensure_page,
                             registers, return_from_service, watch_writes, word)


# A full capture configuration outgrows the historical selector scratch.
# In particular +0x1580 there aliases event object 45 at 0x20002580.
CFG = 0x31600000


class AdmissionSites(NamedTuple):
    worker_startup: tuple
    worker: int
    worker_context: int
    callback: int
    setup: tuple
    decision: int
    graph_call: int
    constants: tuple
    owner_store: int
    launch_post: int
    service: int
    credits: int


SITES = {
    'C1.62': AdmissionSites((0x103ce7dc, 0x1035ba2e), 0x1035b9ec, 0xc2377ad4, 0x103ce250,
                            (0x1031f650, 0x1031d58c, 0x1031ed10), 0x10320e04, 0x10321372,
                            (0x103a6c54, 0x10224972), 0x10326c00, 0x103d29bc, 0x1034aebc, 0x102e8c88),
    'C1.70': AdmissionSites((0x103cf60c, 0x1035c982), 0x1035c940, 0xc237a754, 0x103cf080,
                            (0x1031ffc4, 0x1031df00, 0x1031f684), 0x10321778, 0x10321ce6,
                            (0x103a7980, 0x102249ba), 0x10327574, 0x103d37ec, 0x1034bde0, 0x102e8f94),
}
LAUNCH = 0x1000
STACK = WORK_BASE + 0x1000


def _prepare_controller(r):
    """Set up native handles and serialize the original open request in mode 6."""
    t, build = r.t, r.build
    s, c, q = SITES[build], CONTROLLER[build], GRAPH_QUEUE[build]
    locks = (*q.mutexes, q.capture_mutex, c.controller + 0x24, c.controller + 0x80, SCHEDULER + 0x1c4)
    for cell in locks:
        ensure_page(t, cell)
        if not word(t, cell):
            t.run(t.s.copy - 0x88, cell, 0)
    handles = [word(t, cell) for cell in locks]
    assert all(handles) and len(set(handles)) == len(locks)
    t.native_mutex_fields.update(locks)
    prepare_input_supplier(t, r.flags, build, extra_semaphores=getattr(r, 'extra_semaphores', 0))

    # Stop before kernel task creation; turn selection is provided by the
    # serialized bench. Firmware stores both the handle and the callback.
    t.cpu.reg_write(R4, 0xffffffff)
    enter(t, *s.worker_startup, STACK, ())
    group, callback, mask = t.unpack(s.worker_context + 0x20, '3I')
    assert group and callback == s.callback | 1 and mask & LAUNCH
    assert not r.flags.bits(group)

    # Use the same settings selected by the movie bench and also execute the
    # selector's production caller and its native RAM publication.
    t.run(c.configuration, stop=c.configuration + 0x10)
    publication = t.cpu.reg_read(FP) + 3
    t.run(c.select, stop=c.select + 0x10, regs=((R7, CFG),))
    mode = t.cpu.reg_read(R4)
    assert mode == r.src['mode'] == 6 and t.unpack(publication, 'B') == (mode,)
    opened = open_controller(t, build, {'mode': mode, 'global': publication})
    assert t.unpack(c.controller + 1, '2B') == (1, 6)

    # Attach the original graph controller to the bench's scheduler.
    assert not word(t, c.controller + 0x10)
    t.put(c.controller + 0x10, 'I', SCHEDULER)
    return dict(open=opened, source_mode=publication, worker_group=group,
                worker_callback=callback, worker_mask=mask, mutexes=tuple(zip(locks, handles)))


def bootstrap(r):
    """Use ROM resource offsets, not a supplied descriptor or warm-controller bit."""
    t, build, owner = r.t, r.build, r.src['owner']
    s, boot, cap = SITES[build], BOOT[build], CAPTURE[build]
    enter(t, 0x102000ba, 0x102000be, STACK, ())
    enter(t, boot.build_call, boot.builder + 0x90, STACK, ())
    arena = word(t, boot.arena)
    assert arena == 0xc7f00000
    t.cpu.mem_map(arena, 0x3a0000)  # zero storage, not installed Nikon data
    table = word(t, cap.table_literal)
    rows = {hex(i): t.unpack(table + 28*i + 8, '2I') for i in (0x27, 0x29, 0x50)}
    assert rows['0x29'] == (0xc815c500, 0xbaf8)
    assert all(arena <= p < p+n <= arena + 0x3a0000 for p, n in rows.values())
    enter(t, cap.bind, cap.bind + 10, STACK, ())
    assert word(t, cap.field) == rows['0x50'][0]
    for pc in s.constants:
        t.run(pc)

    # Keep the W8 replay's profile 2 unless this guest runs the selector.
    # Only visit entries for participating pools. Card backing is the old
    # Full HD arena, not a pre-constructed card or a second registration.
    param = WORK_BASE + 0x4400
    if getattr(r, 'select_profile', None):
        r.select_profile(param)
    else:
        t.put(param, 'I', owner.profile)
    a, b = owner.resource.common_loop
    start, stop = owner.resource.mode_loop
    entries = (0x10, 0x11, 0x12, 0x13, 0x14, 0x16, 0x17, 0x18,
               0x19, 0x1a, 0x1b, 0x1c, 0x1d, 0x20, 0x26, 0x27, 0x4a)
    entries = tuple(sorted((*entries, *getattr(r, 'additional_resources', ()))))
    for i in entries:
        t.cpu.reg_write(R4, i)
        enter(t, a, b, STACK, ())
        t.run(start-0x26, stop=start, regs=((R5, param),))
        t.run(start, stop=stop, regs=((R4, i),))
    t.run(stop+6, stop=stop+0x12, regs=((R5, param),))
    assert t.unpack(owner.profile_addr, 'B') == (owner.profile,)
    card, w8 = SERIES[build].pool_init, owner.s.pool_init
    enter(t, card, card+10, STACK, ())
    # The preceding ten bytes construct the +AC pool, not another W8 slot.
    start = w8-10 if getattr(r, 'companion_init', False) else w8
    enter(t, start, w8+10, STACK, ())
    enter(t, owner.origin.global_init, owner.origin.global_init_end, STACK, ())
    assert not word(t, owner.handle_addr) and not owner.members(0x10)
    return dict(zero_arena=(arena, 0x3a0000), rows=rows, builder=boot.builder, binds=s.constants,
                profile=owner.profile, entries=entries, card_backing=r.src['backing'])


def acquire_first(r, *, active=True):
    """From a bounded capture setup through one uninterrupted frame factory."""
    t, build = r.t, r.build
    s, f, c, q = SITES[build], SOURCE[build], CONTROLLER[build], GRAPH_QUEUE[build]
    frame, graph, arg = frame_addresses(1)
    assert r.case == 'column0' and not r.frames and r.capture['header'] == q.header
    assert not t.unpack(frame+0xc, 'H')[0] and not r.flags.bits(r.handle)
    evidence = r.admission = _prepare_controller(r)
    owner = r.src['owner']
    aligned_heap = ENCODER[build].heap_alloc + 0x12
    blocks = iter(((0x2c0, frame), (0x2cc, graph), (0x3e44, arg)))
    allocations, requests, visits, omitted = [], [], [], []
    heap_base, extent = 0x31400000, 0x60000
    cursor = heap_base
    t.cpu.mem_map(heap_base, extent)

    def allocate(cpu, pc, width, unused):
        nonlocal cursor
        size, arena = registers(cpu, R0, R1)
        assert not arena and size
        if pc == aligned_heap:
            expected, location = next(blocks)
            assert size == expected and not location % 0x40 and cpu.reg_read(R2) == 0x40
            allocations.append((cpu.reg_read(LR) & ~1, size, location))
        else:
            location = cursor
            cursor += (size+7) & ~7
            assert cursor <= heap_base + extent
            owner.allocations[location] = size
        cpu.reg_write(R0, location)
        return_from_service(cpu, pc, width, unused)

    def observe(cpu, pc, width, unused):
        a, b = registers(cpu, R0, R1)
        if pc == s.owner_store-0x18:
            if a == frame:
                requests.append(((cpu.reg_read(LR) & ~1)-4, b))
        elif pc == s.service:
            # Unsupported extended SVC 010B0211(3,2). The caller immediately
            # replaces R0 with R6. Do not write an assumed success result.
            link = cpu.reg_read(LR) & ~1
            assert link == owner.s.pool_ready+0xc and t.unpack(link, 'H') == (0x4630,)
            omitted.append((pc, link))
            return_from_service(cpu, pc, width, unused)
        else:
            visits.append((pc, a, b))

    ctx = q.capture_mutex-0x70
    watched = ((frame+12, 1), (arg+0x6c, 4), (ctx+1, 1), (ctx+0x8c, 4), (c.controller+0x40, 4))
    probes = (s.owner_store-0x18, s.service, s.launch_post, s.decision, s.graph_call,
              s.graph_call+4, f.resource_read)
    with source_probe(t), watch_writes(t, watched) as writes, code_hooks(t, {
        aligned_heap: allocate, ENCODER[build].heap_alloc: allocate, **dict.fromkeys(probes, observe),
    }):
        evidence['boot'] = bootstrap(r)
        enter(t, f.math_registration, f.math_registration+6, STACK, ())
        assert not word(t, c.controller+0x40) and not t.unpack(ctx+1, 'B')[0]
        # Execute caller literals and the state-table setter through STRB.
        # These are startup windows; no claim about their incoming events.
        first, second, end = s.setup
        enter(t, first, end, STACK, ())
        # Both callers write ctx+7. Withhold only the second transition BL.
        enter(t, second, end if active else second+6, STACK, ())
        assert t.unpack(ctx+7, 'B') == (3,)
        assert [x[-1] for x in writes if x[1] == ctx+1] == ([1, 8] if active else [1])
        begin = len(r.flags.calls)
        for reg, value in ((R0, CFG), (R1, 0), (SP, STACK), (LR, STOP | 1)):
            t.cpu.reg_write(reg, value)
        t.cpu.ctl_flush_tb()
        # Verify the original 0x2C0 clear before enabling surface watches.
        # Extra memory hooks in the Thumb IT/STM loop can perturb Unicorn.
        after_clear = f.factory + 0x11a
        resume(t, f.factory, after_clear, count=900000)
        assert registers(t.cpu, R0, R4) == (frame+0x2c0, frame)
        assert not any(t.cpu.mem_read(frame, 0x2c0))
        raw = 0xc269ce24 if build == 'C1.62' else 0xc269fae4
        interests = ((frame+0x94, 4), (frame+0xa8, 4), (frame+0x12c, 4), (frame+0x270, 4), (raw+0x98, 4))
        with watch_writes(t, interests) as output:
            t.cpu.ctl_flush_tb()
            resume(t, after_clear, STOP, count=900000)
        publication = [row for row in output if row[1] in (frame+0x94, frame+0xa8)]
        assert not publication
        assert word(t, frame+0x12c) == raw and word(t, frame+0x270) == 1, output
        descriptors = contents(t, raw+0x90)
        assert len(descriptors) == 1
        assert [row[1:] for row in output] == [(frame+0x270, 4, 0, 1),
                                              (raw+0x98, 4, 0, 1), (frame+0x12c, 4, 0, raw)]
        evidence.update(raw_list=raw, first_descriptors=descriptors, source_writes=output)
        supplier = INPUT_SUPPLIER[build]
        pending = supplier.ready-0x20
        assert contents(t, pending) == [frame] and not contents(t, supplier.ready)
        assert word(t, frame) == 1 and word(t, frame+0x144) == CFG
        mask, mode = t.unpack(frame+12, '2B')
        assert mode == 6 and word(t, ctx+0x8c) == frame and word(t, CFG+0x2f88) == 4
        assert not word(t, frame+0x94) and not word(t, frame+0xa8)
        sets = [args[:2] for _, op, args, _ in r.flags.calls[begin:] if op == SET]
        assert all(handle not in r.groups for handle, _ in sets)
        assert not r.flags.bits(r.handle)
        assert [v[1] for v in visits if v[0] == s.decision] == [int(not active)]
        assert [v[1] for v in visits if v[0] == f.resource_read] == [evidence['boot']['rows']['0x29'][0]]
        assert [v[1] for v in visits if v[0] == s.graph_call] == ([frame] if active else [])
        assert [v[1] for v in visits if v[0] == s.graph_call+4] == ([1] if active else [])
        assert [v[1:] for v in visits if v[0] == s.launch_post] == (
            [(s.worker_context, LAUNCH)] if active else [])
        assert [b for _, b in requests] == ([1, 2, 4] if active else [1, 4])
        assert [x for x in writes if x[1] == frame+12] == [
            (s.owner_store, frame+12, 1, before, after)
            for before, after in ([(0, 1), (1, 3), (3, 7)] if active else [(0, 1), (1, 5)])
        ]
        group = evidence['worker_group']
        evidence.update(setup=((first, end), (second, end if active else second+6)), capture_state=ctx+1,
                        factory=f.factory, config=CFG, scheduler_link=c.controller+0x10,
                        after_clear=after_clear, surface_writes=publication,
                        factory_return=t.cpu.reg_read(R0), frame=frame, owner=mask,
                        pending=pending, held_pair=(ctx+0x8c, word(t, ctx+0x8c)),
                        backlog=word(t, CFG+0x2f88), allocations=allocations, owner_requests=requests,
                        visits=visits, writes=writes, omitted_service=omitted, sets=sets,
                        capture_list=contents(t, q.header), controller_bits=r.flags.bits(group))
        if not active:
            assert mask == 5 and not contents(t, q.header) and not r.flags.bits(group) & LAUNCH
            assert len(allocations) == 1 and not omitted
            return None
        assert next(blocks, None) is None and len(omitted) == 1
        assert mask == 7 and word(t, c.controller+0x40) == 1
        assert word(t, owner.handle_addr) == 0x1a0000 and len(owner.members(0x10)) == 2
        evidence.update(identity=(frame, graph, arg), w8_pool=owner.members(0x10),
                        card_available=word(t, r.pool+0x18), w8_handle=word(t, owner.handle_addr))
        assert word(t, graph) == arg and word(t, graph+4)
        assert t.unpack(arg+8, '2I') == (SCHEDULER, frame)
        assert word(t, graph+0x2c8) == q.terminal | 1
        assert contents(t, q.header) == [graph] and word(t, arg+0x6c) == 1
        assert (group, LAUNCH) in sets and r.flags.bits(group) & LAUNCH
        # The native WAIT supplies the callback's bitmask. Stop before
        # the other pending controller event from OPEN (0x20000).
        received = []

        def capture_pending(cpu, pc, width, unused):
            received.append(cpu.reg_read(R0))

        first = len(r.flags.calls)
        pending = r.flags.bits(group)
        with code_hooks(t, {s.callback: capture_pending}):
            enter(t, s.worker, s.callback + 0xc, STACK, (s.worker_context,))
        assert received == [pending] == [0x21000] and not r.flags.bits(group) & LAUNCH
        assert r.flags.bits(r.handle) == 1
        assert word(t, SCHEDULER + 0x2c) == graph + 8
        assert states(t, graph) == [0] * 6 + [3] * 5
        assert not contents(t, q.header)
        assert contents(t, q.header + 0x40) == [graph]
        assert word(t, arg + 0x6c) == 4
        evidence['launch'] = dict(worker=s.worker, callback=s.callback,
                                  boundary=s.callback + 0xc, received=received[0],
                                  scheduler_pending=1, calls=r.flags.calls[first:])
    return frame, graph, arg


def dispatch_first(r, graph):
    """Run the already-posted graph through its first native scheduler turn."""
    t, g = r.t, r.gs
    assert r.case == 'column0' and not r.tasks and r.flags.bits(r.handle) == 1
    table = word(t, graph + 4)
    for lane in range(4):
        t.run(g.list_init, SCHEDULER + 0xb0 + lane * 12)
        node = word(t, table + 60 * lane)
        task = word(t, node + 4)
        ensure_page(t, task)
        t.run(g.worker + 0x3c, task, PARAMETER, stop=g.worker_constructor + 0x1e)
        queue, worker = t.unpack(task + 0x20, '2I')
        assert worker == g.worker | 1 and queue == 0x1000001 + lane
        r.tasks[lane] = (task, queue)
    init = SITES[r.build].credits
    pool = word(t, init + 0x264)
    ensure_page(t, pool)
    assert t.unpack(pool + 0x40, '15I') == (0,) * 15
    with code_hooks(t, {t.s.copy - 0x88: return_from_service}):
        enter(t, init, init + 0x60, WORK_BASE + 0x4000, ())
    assert t.unpack(pool + 0x40, '15I') == (0xffffffff,) * 15
    select_task(t, r.wait, SCHEDULER_TCB)
    first = len(r.flags.calls)
    enter(t, r.loop, g.scheduler_sleep, SCHED_STACK, (SCHEDULER,))
    assert not r.flags.bits(r.handle)
    assert states(t, graph) == [1] * 4 + [0] * 2 + [3] * 5
    for lane in r.tasks:
        packet = graph + 0xec + lane * 0x2c
        node = word(t, table + 60 * lane)
        assert t.unpack(packet - 8, '2I') == (word(t, graph), word(t, node + 0x14))
        assert t.unpack(packet + 8, '5I') == (packet, g.complete | 1, GRAPH_COMMAND, packet - 8, graph)
        r.queued[lane] = [packet]
        r.verify_queue(lane)
    r.admission['dispatch'] = dict(credits=init, pool=pool, states=states(t, graph),
                                   queues={lane: list(r.queued[lane]) for lane in r.tasks},
                                   calls=r.flags.calls[first:])
    return r.admission['dispatch']
