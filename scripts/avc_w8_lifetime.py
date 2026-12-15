"""Observe the capture owner of a mode-6 W8 frame, separately from its subscribers."""

import argparse
import json
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

from unicorn.arm_const import (UC_ARM_REG_R2 as R2, UC_ARM_REG_R5 as R5,
                               UC_ARM_REG_R7 as R7, UC_ARM_REG_R8 as R8)

from analyze_frame_producer import ARG, BASE, BUILDS, CFG, CTX, load_master
from avc_producer_config import select_movie_mode
from avc_w8_owner import W8Owner
from avc_w8_retire import Retirement
from check_pool_origin import contents
from trace_card_avc import (GRAPH_SITES, PARAMETER, SCHEDULER, SB, MUTEX_LOCK, MUTEX_UNLOCK,
                            prepare_mutex_pool)
from trace_frame_identity import code_hooks, return_from_service
from trace_mipu_registration import LR, R0, R1, R4, format_hex, initialise, registers
from trace_mipu_wait import (REGISTRATION, SITES as WAIT, NativeFlags, WaitTrace, SURFACES,
                             ensure_page, watch_writes, word)

# Execute the caller's ROM literal loads and stock setters. Each tuple contains
# caller entry/return, setter's store PC, the RAM cell and the expected target.
BINDINGS = {
    'C1.62': {
        'graph': (0x10324288, 0x1032428e, 0x103cf68a, 0xc186486c, 0x1031d5b1),
        'submit': (0x103cf424, 0x103cf42a, 0x10263f1a, 0xc186439c, 0x103cf399),
        'submit_forward': (0x10324294, 0x1032429a, 0x103cf6a2, 0xc1864874, 0x10323fad),
    },
    'C1.70': {
        'graph': (0x10324bfc, 0x10324c02, 0x103d04ba, 0xc1864ce4, 0x1031df25),
        'submit': (0x103d0254, 0x103d025a, 0x10264056, 0xc1864814, 0x103d01c9),
        'submit_forward': (0x10324c08, 0x10324c0e, 0x103d04d2, 0xc1864cec, 0x10324921),
    },
}


def bind_capture_callback(trace, build):
    """Run only the callback installers, not capture admission or a callback."""
    result = {}
    for key, (start, end, store, cell, target) in BINDINGS[build].items():
        ensure_page(trace, cell)
        before = word(trace, cell)
        if before not in (0, target):
            raise ValueError(f'{build}: {key} cell {cell:#x} already holds {before:#x}')
        with watch_writes(trace, ((cell, 4),)) as writes:
            trace.run(start, stop=end)
        assert word(trace, cell) == target
        assert writes == ([] if before else [(store, cell, 4, before, target)])
        result[key] = dict(start=start, end=end, cell=cell, before=before, target=target, writes=writes)
    return result


class GraphQueue(NamedTuple):
    startup: tuple[int, int]
    enroll: tuple[int, int]
    header: int
    terminal: int
    mutexes: tuple[int, int]
    capture_mutex: int


GRAPH_QUEUE = {
    'C1.62': GraphQueue((0x103cf250, 0x103cf258), (0x103d27ec, 0x103d2842),
                         0xc2377bf4, 0x103d24be, (0xc1864890, 0xc1864894), 0xc1868660),
    'C1.70': GraphQueue((0x103d0080, 0x103d0088), (0x103d361c, 0x103d3672),
                         0xc237a874, 0x103d32ee, (0xc1864d08, 0xc1864d0c), 0xc1868ae0),
}


def prepare_capture_graph_queue(trace, build, storage):
    """Run the stock five-node list initializer with storage from the bench."""
    queue = GRAPH_QUEUE[build]
    ensure_page(trace, queue.header)
    ensure_page(trace, storage)
    ensure_page(trace, storage + 59)
    assert trace.unpack(queue.header, '5I') == (0, 0, 0, 0, 0)

    def allocate(cpu, pc, width, unused):
        assert registers(cpu, R0, R1) == (60, 0)
        cpu.reg_write(R0, storage)
        return_from_service(cpu, pc, width, unused)

    with code_hooks(trace, {SURFACES[build].heap_alloc: allocate}):
        trace.run(queue.startup[0], stop=queue.startup[1])
    assert trace.unpack(queue.header, '5I') == (0, 0, 0, 5, storage)
    return dict(header=queue.header, capacity=5, storage=storage, startup=queue.startup)


def enroll_capture_graph(trace, build, frame, graph, arg):
    """Run the serialized mode-6 append and arg+6C ownership store.

    This is the post-selection list subwindow, not capture admission. The
    microscope provides one task at a time; it does not enter the surrounding
    image-mode lock pair or admit the frame to the still-capture owner.
    """
    queue = GRAPH_QUEUE[build]
    assert trace.unpack(frame + 0xd, 'B') == (6,)
    assert word(trace, graph) == arg and word(trace, arg + 0xc) == frame
    assert word(trace, graph + 0x2c8) == queue.terminal | 1
    assert word(trace, arg + 0x6c) == 0
    before = contents(trace, queue.header)
    assert graph not in before and word(trace, queue.header + 0xc) == 5
    start, stop = queue.enroll
    trace.run(start, stop=stop, regs=((R5, arg), (R7, graph)))
    after = contents(trace, queue.header)
    assert after == [*before, graph] and word(trace, arg + 0x6c) == 1
    return dict(entry=start, boundary=stop, header=queue.header, before=before, after=after, flags=1)


class CaptureSites(NamedTuple):
    graph_notice: int
    submit_notice: int
    return_case: int
    clear_owner: int
    mask_store: int
    after_graph_mask: int
    after_release_gate: int
    backlog_store: int
    release_call: int


SITES = {
    'C1.62': CaptureSites(0x103d2622, 0x1026b106, 0x1031dbc2, 0x10326262, 0x1032627a,
                         0x1031df24, 0x1031df7e, 0x1031df46, 0x1031df6e),
    'C1.70': CaptureSites(0x103d3452, 0x1026b242, 0x1031e536, 0x10326bd6, 0x10326bee,
                         0x1031e898, 0x1031e8f2, 0x1031e8ba, 0x1031e8e2),
}
GRAPH_RETURN = 0x041b0040
SUBMIT_NOTICE = 0x041b0080


class Lifetime:
    """Record native owner transitions for the exact frames published by W8Owner.

    This is an observer, never an event source, service replacement or scheduler.
    The retirement observer records record/object frees and per-lane copies.
    Zero owner flags on a host-created frame are not evidence of admission.
    """

    def __init__(self, owner):
        self.owner = owner
        self.trace = owner.trace
        self.build = owner.build
        self.s = SITES[self.build]
        self.events = []
        self.retirement = Retirement(owner)

    def record(self, name, frame, pc, **values):
        if any(member['frame'] == frame for member in self.owner.issued):
            flags, mode = self.trace.unpack(frame + 0xc, '2B')
            self.events.append(dict(kind=name, pc=pc, frame=frame, flags=flags, mode=mode,
                                    object=word(self.trace, frame + 0x94), **values))

    def notice(self, name, indirect=False):
        def observe(cpu, pc, width, unused):
            event, frame, target = registers(cpu, R0, R1, R2)
            if event in (GRAPH_RETURN, SUBMIT_NOTICE):
                values = dict(event=event, link=cpu.reg_read(LR) & ~1)
                if indirect:
                    values['target'] = target
                self.record(name, frame, pc, **values)
        return observe

    def capture_case(self, cpu, pc, width, unused):
        frame = cpu.reg_read(R4)
        self.record('capture case', frame, pc, deferred=word(self.trace, frame + 0x38))

    def mask_enter(self, cpu, pc, width, unused):
        frame, mask, link = registers(cpu, R0, R1, LR)
        self.record('mask entry', frame, pc, mask=mask, link=link & ~1)

    def mask_store(self, cpu, pc, width, unused):
        frame, value, link = registers(cpu, R5, R4, LR)
        self.record('mask store', frame, pc, value=value, link=link & ~1)

    def mask_return(self, cpu, pc, width, unused):
        frame, remaining = registers(cpu, R4, R0)
        self.record('graph mask return', frame, pc, value=remaining)

    def backlog_store(self, cpu, pc, width, unused):
        frame, value = registers(cpu, R4, R0)
        cfg = word(self.trace, frame + 0x144)
        self.record('capture backlog store', frame, pc, address=cfg + 0x2f88, value=value)

    def release(self, cpu, pc, width, unused):
        frame, link = registers(cpu, R0, LR)
        self.record('frame disposal', frame, pc, link=link & ~1)

    @contextmanager
    def watch(self):
        s, r = self.s, self.retirement
        bindings = BINDINGS[self.build]
        with r.watch(), code_hooks(self.trace, {
            s.graph_notice: self.notice('graph notice', indirect=True),
            s.submit_notice: self.notice('submit notice', indirect=True),
            bindings['graph'][-1] & ~1: self.notice('capture decoder'),
            bindings['submit'][-1] & ~1: self.notice('submit gateway'),
            bindings['submit_forward'][-1] & ~1: self.notice('submit receiver'),
            s.return_case: self.capture_case,
            s.clear_owner: self.mask_enter,
            s.mask_store: self.mask_store,
            s.after_graph_mask: self.mask_return,
            s.backlog_store: self.backlog_store,
            r.s.caller: self.release,
        }):
            yield self

    def snapshot(self):
        return dict(events=list(self.events), counts=dict(Counter(row['kind'] for row in self.events)),
                    callbacks={key: word(self.trace, row[-2]) for key, row in BINDINGS[self.build].items()},
                    retirement=self.retirement.snapshot())


def diagnostic(data, build, *, mask):
    """Isolate the receiver gate; supplied flags are not native admission."""
    trace = WaitTrace(data, BUILDS[build][1])
    initialise(trace, REGISTRATION[build])
    flags = NativeFlags(trace, WAIT[build])
    queue = GRAPH_QUEUE[build]
    mutexes = (*queue.mutexes, queue.capture_mutex)
    prepare_mutex_pool(trace, flags, build, len(mutexes), 0x200c0000)
    for cell in mutexes:
        ensure_page(trace, cell)
        assert not word(trace, cell)
        trace.run(trace.s.copy - 0x88, cell)
    handles = {word(trace, cell) for cell in mutexes}
    assert len(handles) == len(mutexes) and 0 not in handles
    mode, kind = select_movie_mode(trace, build, rate=0, apply_snapshot_filter=True)
    assert (mode, kind) == (6, 9)
    owner = W8Owner(trace, build)
    trace.put(CTX + 0xd, 'B', mode)
    trace.put(CTX + 0x144, 'I', CFG)
    owner.prepare(CTX)
    binding = bind_capture_callback(trace, build)
    counter_address = CFG + 0x2f88
    frame = 0x30000000
    graph, arg = frame + 0x800, frame + 0x1000
    trace.cpu.mem_map(frame, 0x5000)
    trace.put(frame + 0xc, '2B', mask, mode)
    trace.put(frame, 'I', 1)
    trace.put(frame + 0x270, 'I', 1)
    trace.put(frame + 0x144, 'I', CFG)
    ensure_page(trace, counter_address)
    trace.put(counter_address, 'I', 2)
    for address in (PARAMETER, SCHEDULER):
        ensure_page(trace, address)
    trace.put(PARAMETER + 0x10, 'I', SCHEDULER)
    start, stop = GRAPH_SITES[build].select_graph
    trace.run(start, stop=stop, regs=((R4, frame), (R5, arg), (R7, graph), (R8, PARAMETER), (SB, 0)))
    startup = prepare_capture_graph_queue(trace, build, 0x34000000)
    enrollment = enroll_capture_graph(trace, build, frame, graph, arg)
    terminal = word(trace, graph + 0x2c8)
    probe = Lifetime(owner)
    sites, retire = probe.s, probe.retirement.s
    with probe.watch():
        for i in range(4):
            peer = frame + i * 0x200
            trace.put(peer + 0xd, 'B', mode)
            trace.put(peer + 0x144, 'I', CFG)
            owner.acquire(peer)
        owner.consume(frame, ARG + 0x1000, count=4)
        owner.consume_iip(frame, ARG + 0x800)
        member = owner.issued[0]
        obj, allocation = member['object'], member['allocation']
        assert (owner.members(0x70), owner.members(0x90)) == ([], [])
        # Execute the post-AVC submit notice's stock literal loads and BLX
        # in isolation, without doing an encoder submission in this control.
        trace.run(sites.submit_notice - 12, stop=sites.submit_notice + 2, regs=((R4, frame),))
        assert word(trace, frame + 0x94) == obj and trace.unpack(frame + 0xc, 'B') == (mask,)
        # Enter the graph callback only in this isolated control. Its stock
        # code removes the pending graph, loads event/callback/argument, and
        # decides the last capture owner without injected event or success.
        paths = {2: retire.caller_end, 3: sites.after_release_gate}

        def pool_mutex(cpu, pc, width, unused):
            if cpu.reg_read(R0) not in mutexes:
                return_from_service(cpu, pc, width, unused)

        first_lock = len(flags.calls)
        services = {trace.s.copy - 0x2c: pool_mutex, trace.s.copy - 0x32: pool_mutex,
                    owner.surface.heap_free: owner.free}
        with code_hooks(trace, services), watch_writes(trace, ((counter_address, 4),)) as counter:
            # Same R0 as the all-lanes tail (LDR literal; SUBS #1; BX R2).
            tail = 0x1024536e if build == 'C1.62' else 0x102454aa
            command = word(trace, ((tail - 8 + 4) & ~3) + 0x1e8) - 1
            assert command == 0x43080001
            trace.run(terminal & ~1, command, graph, stop=paths[mask], regs=((R2, terminal),))
        locks = flags.calls[first_lock:]
        assert set(row[1] for row in locks) == {MUTEX_LOCK, MUTEX_UNLOCK}
        assert all(row[2][0] in handles for row in locks)
        assert not contents(trace, queue.header) and not word(trace, arg + 0x6c)
        assert trace.unpack(frame + 0xc, 'B') == (mask & ~2,)
        frees = [(address, size) for address, size, _ in probe.retirement.freed]
        if mask == 2:
            assert word(trace, frame + 0x94) == 0
            assert obj not in owner.allocations and allocation not in owner.allocations
            assert frees == [(allocation, 8), (obj, 0x68)]
            assert counter == [(sites.backlog_store, counter_address, 4, 2, 1)]
        else:
            assert word(trace, frame + 0x94) == obj
            assert owner.allocations[obj] == 0x68 and owner.allocations[allocation] == 8
            assert not frees and not counter
        assert [(row['kind'], row.get('event')) for row in probe.events[:6]] == [
            ('submit notice', SUBMIT_NOTICE), ('submit gateway', SUBMIT_NOTICE),
            ('submit receiver', SUBMIT_NOTICE), ('graph notice', GRAPH_RETURN),
            ('capture decoder', GRAPH_RETURN), ('capture case', None),
        ]
        assert probe.events[3]['target'] == binding['graph']['target']
        return dict(supplied=dict(frame=frame, flags=mask, capture_backlog=2,
                                  terminal_entry=terminal, command=command, post_submit_slice=sites.submit_notice - 12),
                    binding=binding, graph_queue=startup, graph_enrollment=enrollment, after=probe.snapshot(), frees=frees,
                    capture_backlog_writes=counter, mutex_calls=locks, boundary=paths[mask])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without optimization to keep trace assertions enabled')
    data = load_master(args.master, args.build)
    result = dict(load_base=BASE, sha256=BUILDS[args.build][0],
                  final_owner=diagnostic(data, args.build, mask=2),
                  retained_owner=diagnostic(data, args.build, mask=3))
    print(json.dumps(format_hex(result), indent=2))
    print(f'{args.build} PASS: paired capture receiver gate diagnostics; no native admission claimed')


if __name__ == '__main__':
    main()
