"""Observe W8 descriptor metadata ownership, not completion of image reads."""

import argparse
import json
from collections import Counter
from contextlib import contextmanager
from itertools import groupby
from pathlib import Path
from typing import NamedTuple

from unicorn import UC_HOOK_MEM_READ

from analyze_frame_producer import ARG, BASE, BUILDS, CFG, CTX, STACK, load_master
from avc_producer_config import select_movie_mode
from avc_w8_owner import HEAP, HEAP_SIZE, W8Owner
from trace_frame_identity import code_hooks
from trace_mipu_registration import LR, R0, R1, R4, SP, format_hex, initialise, registers
from trace_mipu_wait import REGISTRATION, WaitTrace, word


class Sites(NamedTuple):
    pop: int
    copy: int
    mipu_pop_returns: tuple[int, ...]
    iip_pop_returns: tuple[int, ...]
    discard_returns: tuple[int, ...]
    copy_returns: tuple[int, int]
    destructor: int
    clear: int
    caller: int
    caller_end: int
    discard: tuple[int, int]
    pool_reset: tuple[int, int]
    unreserve: int


SITES = {
    'C1.62': Sites(0x1034b174, 0x102cd3a4, (0x102ce0e2, 0x102ce0aa),
                  (0x102ce186, 0x102ce162), (0x102cddfe, 0x102cde26,
                  0x102cdcf2, 0x102cdd0e), (0x102ce0ee, 0x102ce192),
                  0x10266d22, 0x10266da4, 0x10326250, 0x1032625e,
                  (0x10266cf0, 0x10266d02), (0x102664d8, 0x102664de),
                  0x103082ea),
    'C1.70': Sites(0x1034c098, 0x102cd758, (0x102ce496, 0x102ce45e),
                  (0x102ce53a, 0x102ce516), (0x102ce1b2, 0x102ce1da,
                  0x102ce0a6, 0x102ce0c2), (0x102ce4a2, 0x102ce546),
                  0x10266e5e, 0x10266ee0, 0x10326bc4, 0x10326bd2,
                  (0x10266e2c, 0x10266e3e), (0x10266614, 0x1026661a),
                  0x10308b22),
}
LANES = (0x10, 0x30, 0x50, 0x70, 0x90, 0x130)


def publication_ranges(states):
    result = []
    for state, group in groupby(states):
        first = result[-1]['last'] + 1 if result else 1
        result.append(dict(first=first, last=first + sum(1 for _ in group) - 1, **state))
    return result


class Retirement:
    """Use ``watch()`` before the first publication; ``snapshot()`` is read-only.

    Pool lists are checked by actual pop arguments and list contents. ``freed``
    records guest calls into the modeled heap service, independent of successful
    return. ``snapshot`` checks the simulated allocator's live set separately.
    An empty queue and an intact request copy say nothing about physical last use.
    """

    def __init__(self, owner):
        self.owner = owner
        self.trace = owner.trace
        self.s = SITES[owner.build]
        self.pops = []
        self.copies = []
        self.cleared = []
        self.freed = []

    def observe_pop(self, cpu, pc, width, unused):
        header, link = registers(cpu, R0, LR)
        lane = header - self.owner.pool
        if lane not in (0x70, 0x90):
            return
        head, _, count = self.trace.unpack(header, '3I')
        if count:
            self.pops.append((lane, word(self.trace, head + 8), link & ~1))

    def observe_copy(self, cpu, pc, width, unused):
        obj, destination, link = registers(cpu, R0, R1, LR)
        link &= ~1
        if link in self.s.copy_returns and self.owner.allocations.get(obj) == 0x68:
            lane = (0x70, 0x90)[self.s.copy_returns.index(link)]
            self.copies.append((lane, obj, destination, link))

    def observe_free(self, cpu, pc, width, unused):
        address, link = registers(cpu, R0, LR)
        if address in self.owner.allocations:
            self.freed.append((address, self.owner.allocations[address], link & ~1))

    def observe_clear(self, cpu, pc, width, unused):
        frame = cpu.reg_read(R4)
        self.cleared.append((frame, word(self.trace, frame + 0x94), pc))

    @contextmanager
    def watch(self):
        with code_hooks(self.trace, {self.s.pop: self.observe_pop, self.s.copy: self.observe_copy,
                                    self.s.clear: self.observe_clear,
                                    self.owner.surface.heap_free: self.observe_free}):
            yield self

    def snapshot(self):
        owner, s, trace = self.owner, self.s, self.trace
        lanes = {offset: owner.members(offset) for offset in LANES}
        known = {member['object']: member for member in owner.issued}
        copies = Counter((lane, obj) for lane, obj, _, _ in self.copies if obj in known)
        pop_types = {}
        for lane, obj, caller in self.pops:
            if obj not in known:
                continue
            consumer = s.mipu_pop_returns if lane == 0x70 else s.iip_pop_returns
            kind = ('consumer' if caller in consumer else
                    'discard' if caller in s.discard_returns else 'unknown')
            assert (lane, obj) not in pop_types, (lane, obj, caller)
            pop_types[lane, obj] = kind
        clears = {(frame, obj) for frame, obj, _ in self.cleared}
        frees = {address: link for address, _, link in self.freed}
        states = []
        for member in owner.issued:
            obj, record, frame = (member[key] for key in ('object', 'allocation', 'frame'))

            def disposition(lane):
                if obj in lanes[lane]:
                    assert (lane, obj) not in pop_types
                    return 'pending'
                kind = pop_types.get((lane, obj), 'unobserved')
                return 'copied' if copies[lane, obj] else kind

            object_live = owner.allocations.get(obj) == 0x68
            record_live = owner.allocations.get(record) == 8
            states.append(dict(frame_ref=word(trace, frame + 0x94) == obj,
                               frame_clear=(frame, obj) in clears,
                               object_live=object_live, record_live=record_live,
                               backing_pointer=object_live and word(trace, obj + 4) == record,
                               record_span=record_live and trace.unpack(record, '2I') == member['span'],
                               object_free_request=obj in frees, record_free_request=record in frees,
                               mipu_70=disposition(0x70), iip_90=disposition(0x90)))
        catalog = word(trace, owner.catalog + 4)
        return dict(publications=len(states), ranges=publication_ranges(states),
                    queue_depths={hex(lane): len(members) for lane, members in lanes.items()},
                    ready_10=lanes[0x10], handle=word(trace, owner.handle_addr),
                    catalog_record=catalog, backing_registration=word(trace, owner.catalog),
                    tracked_copy_sites=sorted({link - 2 for _, obj, _, link in self.copies if obj in known}),
                    tracked_pop_sites=sorted({link - 4 for _, obj, link in self.pops if obj in known}),
                    tracked_free_return_pcs=sorted({frees[address] for m in owner.issued
                                               for address in (m['object'], m['allocation']) if address in frees}))


def control(data, build, *, consume_all):
    """Separate task windows; order the consumers/cleanup instead of simulating STOP."""
    trace = WaitTrace(data, BUILDS[build][1])
    initialise(trace, REGISTRATION[build])
    mode, kind = select_movie_mode(trace, build, rate=0, apply_snapshot_filter=True)
    assert (mode, kind) == (6, 9)
    owner = W8Owner(trace, build)
    trace.put(CTX + 0xd, 'B', mode)
    trace.put(CTX + 0x144, 'I', CFG)
    startup = owner.prepare(CTX)
    probe = Retirement(owner)
    sites = probe.s
    total = 120
    frame_area = 0x30000000
    trace.cpu.mem_map(frame_area, 0x10000)
    with probe.watch():
        for first in range(0, total, 4):
            for i in range(first, first + 4):
                frame = frame_area + i*0x200
                trace.put(frame + 0xd, 'B', mode)
                trace.put(frame + 0x144, 'I', CFG)
                member = owner.acquire(frame)
                assert word(trace, member['object'] + 0x10) == 1
            if not first or consume_all:
                owner.consume(frame, ARG + 0x1000, count=4)
            owner.consume_iip(frame, ARG + 0x800)
        before = probe.snapshot()
        assert len(probe.copies) == (total if consume_all else 4) + total
        assert not probe.freed and not probe.cleared
        pending = 0 if consume_all else 116
        assert before['queue_depths']['0x70'] == pending and before['queue_depths']['0x90'] == 0
        assert before['ranges'][0]['last'] == total-pending
        assert all(m['frame_ref'] and m['backing_pointer'] and m['record_span'] for m in before['ranges'])
        surviving_copies = {}
        for lane, obj, destination, _ in reversed(probe.copies):
            if lane not in surviving_copies:
                record = word(trace, obj + 4)
                assert word(trace, destination + 4) == record
                surviving_copies[lane] = (destination, record)
        assert set(surviving_copies) == {0x70, 0x90}
        if pending:
            # Withhold the per-frame cleanup and run the actual W8 queue
            # branch of capture cleanup. It discards, not consumes, +70.
            with owner.services():
                trace.cpu.reg_write(SP, STACK)
                trace.advance(*sites.discard, thumb=True)
        discarded = probe.snapshot()
        assert all(m['frame_ref'] and m['backing_pointer'] and m['record_span']
                   for m in discarded['ranges'])
        assert not discarded['queue_depths']['0x70'] and not probe.cleared
        queue_nodes = len(probe.freed)
        assert queue_nodes == max(0, pending - 8) and all(size == 12 for _, size, _ in probe.freed)
        assert [(row['first'], row['last'], row['mipu_70'], row['iip_90']) for row in before['ranges']] == (
            [(1, 4, 'copied', 'copied'), (5, total, 'pending', 'copied')] if pending else
            [(1, total, 'copied', 'copied')])
        if pending:
            assert discarded['ranges'][-1]['mipu_70'] == 'discard'
        # Track reads from the retired metadata, not reads of a stale
        # pointer value in a by-value request. No allocation reuse is
        # scheduled in the remaining disposal-only windows.
        storage = {}
        for member in owner.issued:
            for base in (member['object'], member['allocation']):
                for byte in range(base, base + owner.allocations[base]):
                    storage[byte] = base
        late_reads = []

        def watch_read(cpu, access, address, width, value, unused):
            for byte in range(address, address + width):
                if byte in storage and storage[byte] not in owner.allocations:
                    late_reads.append((address, width))
                    break

        hook = trace.cpu.hook_add(UC_HOOK_MEM_READ, watch_read,
                                  begin=HEAP, end=HEAP + HEAP_SIZE - 1)
        # Enter the stock disposal caller only after all consumer/discard
        # windows. Stop before it frees the fixture's outer frame itself.
        with owner.services():
            for member in owner.issued:
                trace.run(sites.caller, member['frame'], stop=sites.caller_end)
        after = probe.snapshot()
        assert [(address, size) for address, size, _ in probe.freed[queue_nodes:]] == [
            pair for member in owner.issued for pair in ((member['allocation'], 8), (member['object'], 0x68))]
        frame_frees = probe.freed[queue_nodes:]
        next_free = len(probe.freed)
        with owner.services():
            trace.run(sites.caller, owner.issued[0]['frame'], stop=sites.caller_end)
        assert len(probe.freed) == next_free  # The cleared field does not free again.
        assert probe.cleared == [(m['frame'], m['object'], sites.clear) for m in owner.issued]
        assert all(not word(trace, m['frame'] + 0x94) for m in owner.issued)
        assert all(m['object_free_request'] and m['record_free_request'] and m['frame_clear']
                   and not m['object_live'] and not m['record_live'] for m in after['ranges'])
        assert after['ready_10'] == before['ready_10'] and after['handle'] == startup['handle']
        for destination, record in surviving_copies.values():
            assert word(trace, destination + 4) == record and record not in owner.allocations
        # Release only the two remaining source-pool entries, then check
        # the distinct 0x1A catalog reservation with the original routines.
        ready = after['ready_10']
        expected = [address for obj in ready for address in (word(trace, obj + 4), obj)]
        with owner.services():
            trace.run(sites.pool_reset[0], stop=sites.pool_reset[1])
            assert [address for address, _, _ in probe.freed[next_free:]] == expected
            assert not owner.members(0x10) and word(trace, owner.handle_addr) == startup['handle']
            trace.run(sites.unreserve)
        reset = probe.snapshot()
        trace.cpu.hook_del(hook)
        assert not late_reads
        assert not reset['handle'] and not reset['catalog_record'] and not reset['backing_registration']
        assert probe.freed[-1][0] == startup['backing_record']
    return dict(before=before, after_queue_discard=discarded, after_frames=after, after_pool=reset,
                queue_node_frees=queue_nodes, second_disposal_free_requests=0, late_reads=late_reads,
                first_frame_free=frame_frees[:2],
                last_frame_free=frame_frees[-2:],
                request_dangling_copy={hex(k): v for k, v in surviving_copies.items()},
                ready_and_catalog_frees=probe.freed[next_free:])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without optimization to keep trace assertions enabled')
    data = load_master(args.master, args.build)
    result = dict(load_base=BASE, sha256=BUILDS[args.build][0],
                  pending=control(data, args.build, consume_all=False),
                  consumed=control(data, args.build, consume_all=True))
    print(json.dumps(format_hex(result), indent=2))
    print(f'{args.build} PASS: W8 queue and frame ownership in separate bounded teardown windows')


if __name__ == '__main__':
    main()
