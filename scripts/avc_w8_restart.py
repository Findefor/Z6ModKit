"""Probe stock mode-2 START after the completed Full HD STOP, on the same guest."""

from typing import NamedTuple

from unicorn.arm_const import UC_ARM_REG_R6 as R6

from analyze_frame_producer import BUILDS, CFG
from avc_pixel_planes import digest
from movie_mode2_upper import ORIGIN_STACK, ORIGIN_TCB, UPPER_MASK
from trace_card_avc import AVC_ACTIVE, prepare_mutex_pool
from trace_card_wait import enter, select_task
from trace_mipu_registration import initialise
from trace_mipu_wait import (R0, R1, R4, SP, STOP, REGISTRATION, SITES as WAIT, NativeFlags,
                             WaitTrace, code_hooks, ensure_page, registers, word)


class Sites(NamedTuple):
    start: int
    caller: int
    argument_literal: int
    argument_store: int
    snapshot_literal: int
    compare: int
    missing: int
    refuse: int
    result: int
    parameter_receiver: int
    valid_store: int


# Runtime addresses. START is the veneer called by the mode-2 dispatch
# tail; it is not the lower AVC/writer OPEN used to set up the first clip.
SITES = {
    'C1.62': Sites(0x10665b64, 0x10318f4a, 0x10319238, 0xc296bab8, 0x1045936c,
                  0x10458f8a, 0x10458fb0, 0x10458c10, 0x104597ca, 0x10459fbe, 0x1045a358),
    'C1.70': Sites(0x10662e50, 0x103198be, 0x10319bac, 0xc296e778, 0x1045a240,
                  0x10459e5e, 0x10459e84, 0x10459ae4, 0x1045a69e, 0x1045ae92, 0x1045b22c),
}


def property_control(data, build):
    """Separate parameter-receiver slices. Do not repair the live START."""
    site = SITES[build]
    trials = []
    for key in (0x187d, 0x1b0b, 0x1b0c, 0x1b0d):
        t = WaitTrace(data, BUILDS[build][1])
        initialise(t, REGISTRATION[build])
        flags = NativeFlags(t, WAIT[build])
        prepare_mutex_pool(t, flags, build, 1, 0x200c0000)
        mutex = word(t, ((site.parameter_receiver+6+4) & ~3) + 0x50)
        ensure_page(t, mutex)
        t.run(t.s.copy-0x88, mutex)
        assert word(t, mutex)
        message = 0x20008000
        snapshot = word(t, site.snapshot_literal)
        field = snapshot + 0x18c
        ensure_page(t, field)
        assert not t.unpack(field, 'B')[0]
        t.put(message+4, 'III', 1, key, 0x55)
        stores = []

        def observe(cpu, pc, width, unused):
            stores.append((pc, cpu.reg_read(R0)))

        with code_hooks(t, {site.valid_store: observe}):
            t.run(site.parameter_receiver, 0, message, stop=site.valid_store+4)
        expected = key == 0x1b0c
        value = t.unpack(field, 'B')[0]
        assert stores == ([(site.valid_store, 0x55)] if expected else [])
        assert value == (0x55 if expected else 0)
        trials.append(dict(key=hex(key), stores=stores, value=value))
    return dict(entry=site.parameter_receiver, mutex=mutex, field=field, supplied_byte=0x55, trials=trials)


def drain_previous_dispatch(movie):
    """Scheduling control: finish the pending STOP notice before offering START."""
    t, flags, task = movie.trace, movie.flags, movie.dispatch
    assert task.pending() == 1
    start = len(flags.calls)
    selector = 0x80470400
    vector = word(t, 0x10100024)
    table = word(t, word(t, vector + 0x3c) + 0x1bc)
    kernel = word(t, table + 4 * (0x8047 - 0x10000))
    invalid_handle = kernel + 0x5c
    rejected = []

    def capture(cpu, pc, width, unused):
        rejected.append(pc)

    # Route the omitted service to the original kernel handler. R0 comes
    # from guest RAM; neither the resource handle nor its result is supplied.
    previous = flags.services.get(selector)
    assert previous in (None, kernel)
    flags.services[selector] = kernel
    try:
        with code_hooks(t, {invalid_handle: capture}):
            assert task.run() == (task.handle, 3, 0x21)
    finally:
        if previous is None:
            del flags.services[selector]
    calls = [(pc, args) for pc, op, args, _ in flags.calls[start:] if op == selector]
    assert len(calls) == 1 and calls[0][1][0] == 0 and rejected == [invalid_handle]
    assert task.pending() == 0
    return dict(selector=selector, handler=kernel, calls=calls, invalid_handle=invalid_handle)


def restart(p, model, movie, alarm, planes, flow, outcome, *, dispatch_first=False):
    """Use the resident caller arguments; stop at the missing parameter snapshot.

    This is distinct from reopening the lower workers directly. The first
    clip had no upper START parameter publication and proves nothing about
    the hardware's power-on or settings state.
    """
    t, s, u, mux = p.t, p.service, movie.u, movie.mux
    site = SITES[p.build]
    argument = word(t, site.argument_literal)
    snapshot = word(t, site.snapshot_literal)
    valid = snapshot + 0x18c
    mode, = t.unpack(u.dispatch_state + 0x13, 'B')
    up = planes.up

    def state():
        return dict(higher=t.unpack(u.state + 1, 'B')[0], movie=movie.snapshot()['state'],
                    avc=t.unpack(AVC_ACTIVE, '4B'), dispatch=movie.dispatch.pending(),
                    higher_pending=movie.higher.pending(), model_frames=model.frames,
                    model_events=len(model.events), clock=alarm.snapshot(),
                    mipu=dict(counter=word(t, up.ctx + 0xa4), gate=word(t, up.ctx + 0x8c),
                              selector=up.lib.w8_read(0xfc), active=word(t, up.reg.request_base + 4),
                              generation=up.lib.w8_generation(), row_hits=up.lib.w8_hits()),
                    w8=planes.retire.snapshot(), file=digest(mux.path.read_bytes()))

    before = state()
    assert mode == 2 and outcome['upper_state'] == before['higher'] == before['movie'] == 0
    assert before['higher_pending'] == 0 and not before['avc'][0] and not model.armed
    assert mux.fd is mux.media_fd is mux.prefix is None
    argument_digest = digest(t.cpu.mem_read(argument, 0x90))
    snapshot_digest = digest(t.cpu.mem_read(snapshot, 0x190))
    validity, = t.unpack(valid, 'B')
    visits = {}

    def capture(cpu, pc, width, unused):
        assert pc not in visits
        r0, r1, r4, r6, sp = registers(cpu, R0, R1, R4, R6, SP)
        if pc == site.compare:
            visits[pc] = (r1, t.unpack(sp + 0x18c, 'B')[0])
        elif pc == site.missing:
            visits[pc] = (r0, r4)
        elif pc == site.refuse:
            visits[pc] = (r0, r1)
        elif pc == site.result:
            visits[pc] = t.unpack(r6, '2I')
        else:
            raise AssertionError(f'Unexpected second OPEN at {pc:#x}')

    calls = len(s.flags.calls)
    first_timeline, movie.timeline = movie.timeline, []
    previous_dispatch = None
    try:
        if dispatch_first:
            previous_dispatch = drain_previous_dispatch(movie)
            previous_dispatch['timeline'] = movie.timeline
            assert [r['notice'] for r in movie.timeline if r['event'] == 'owner callback'] == [0x0416001c]
            movie.timeline = []
            calls = len(s.flags.calls)
            old_pending = state()
            assert before['dispatch'] == 1 and old_pending['dispatch'] == 0
            assert all(old_pending[key] == before[key] for key in before if key != 'dispatch')
        select_task(t, s.wait, ORIGIN_TCB)
        enter(t, site.start, STOP, ORIGIN_STACK, (mode, argument))
        pending = movie.higher.pending()
        assert pending == 0x10 and word(t, site.argument_store) == argument
        markers = (site.compare, site.missing, site.refuse, site.result, s.s.opener, mux.s.opener)
        with code_hooks(t, dict.fromkeys(markers, capture)):
            assert movie.higher.run() == (movie.higher.handle, UPPER_MASK, 0x21)
        timeline = movie.timeline
    finally:
        # Only the host log sink is restored, not guest CPU, RAM or queues.
        movie.timeline = first_timeline

    assert list(visits) == list(markers[:4])
    assert visits[site.compare] == (validity, validity) == (0, 0)
    assert visits[site.missing][0] == 0 and word(t, visits[site.missing][1]) == 0
    assert visits[site.refuse] == (0x80000000, 0)
    assert visits[site.result] == (0, 0x80000000)
    assert digest(t.cpu.mem_read(argument, 0x90)) == argument_digest
    assert digest(t.cpu.mem_read(snapshot, 0x190)) == snapshot_digest
    after = state()
    # The upper self-post 0x4000 changes its own phase even on refusal.
    # Neither phase change nor 0x04180000 is a completed movie OPEN.
    assert [r['bits'] for r in timeline if r['event'] == 'higher handles'] == [0x10, 0x4000]
    assert after['higher'] == 2 and after['higher_pending'] == 0
    for key in ('movie', 'avc', 'model_frames', 'model_events', 'clock', 'mipu', 'w8', 'file'):
        assert before[key] == after[key], key
    assert mux.fd is mux.media_fd is mux.prefix is None
    return dict(run='PASS', second_start='BLOCKED', second_stop='not reached', entry=site.start,
                caller=site.caller, args=(mode, argument), argument_sha256=argument_digest,
                native_pending=pending, snapshot_sha256=snapshot_digest,
                first_missing=dict(address=valid, value=validity, branch=site.compare,
                                   taken=site.missing, property_id=0x1b0c,
                                   parameter_receiver=site.parameter_receiver, valid_store=site.valid_store),
                visits={hex(pc): value for pc, value in visits.items()},
                lower_openers=(), previous_dispatch=previous_dispatch,
                flags=movie.operations(calls), timeline=timeline,
                before=before, after=after)


def acquire_again(planes, frames):
    """Separate post-STOP control: offer fresh frame metadata to the same pool.

    The caller supplies unused, mapped, zeroed frame workspaces after the
    unaltered #27 STOP, before any experimental disposal. This tests the
    native W8 readiness list, not movie START or DMA.
    """
    u, monitor = planes.up, planes.retire
    owner, t = u.owner, planes.t
    assert len(frames) == len(set(frames)) == 4
    assert not set(frames).intersection(row['frame'] for row in owner.issued)
    prior = list(owner.issued)
    before = monitor.snapshot()
    old_refs = [word(t, row['frame'] + 0x94) for row in prior]
    assert len(before['ready_10']) == 2 and before['handle']
    handles = (word(t, owner.handle_addr), word(t, owner.catalog + 4))
    lane = {offset: owner.members(offset) for offset in (0x70, 0x90)}
    gate = word(t, u.ctx + 0x8c)
    for frame in frames:
        assert not any(t.cpu.mem_read(frame, 0x148))
        t.put(frame + 0xd, 'B', 6)
        t.put(frame + 0x144, 'I', CFG)
        owner.acquire(frame)
    after = monitor.snapshot()
    assert after['ready_10'] != before['ready_10']
    assert handles == (word(t, owner.handle_addr), word(t, owner.catalog + 4))
    assert old_refs == [word(t, row['frame'] + 0x94) for row in prior]
    assert gate == word(t, u.ctx + 0x8c)
    rows = owner.issued[len(prior):]
    objects = [r['object'] for r in rows]
    assert objects[:2] == before['ready_10']
    assert objects[2:] == [r['replacement'] for r in rows[:2]]
    assert [r['index'] for r in rows] == [0, 1, 0, 1]
    assert all(owner.members(offset) == members + objects for offset, members in lane.items())
    return dict(run='PASS', frame_fixture=frames, objects=objects,
                records=[r['allocation'] for r in rows], spans=[r['span'] for r in rows],
                readiness_before=before['ready_10'], readiness_after=after['ready_10'],
                queue_depths_before=before['queue_depths'], queue_depths_after=after['queue_depths'],
                existing_frame_references=len(old_refs), reservation=handles, gate=gate)
