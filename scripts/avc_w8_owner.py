"""Follow stock mode-6 W8 resource registration, frame assignment and request copies.

This replay only owns descriptors. It neither maps nor fills image memory.
"""

import argparse
import json
from pathlib import Path
from typing import NamedTuple

from unicorn.arm_const import UC_ARM_REG_R5 as R5, UC_ARM_REG_R6 as R6

from analyze_frame_producer import ARG, BASE, BUILDS, CFG, CTX, RAM, load_master
from check_pool_origin import SITES as ORIGIN, contents
from movie_worker_resources import SITES as RESOURCE, MANAGER_STRIDE
from trace_frame_identity import code_hooks, return_from_service
from trace_mipu_registration import format_hex, initialise
from trace_mipu_wait import (
    R0, R1, R4, R7, REGISTRATION, SURFACES, WaitTrace, ensure_page, registers,
    watch_writes, word,
)


class Sites(NamedTuple):
    pool_init: int
    mode6: int
    after_reserve: int
    pool_build: int
    pool_ready: int
    descriptor_callback: int
    lookup: int
    assign_end: int
    assign_store: int
    static_store: int
    request_end: int
    iip_copy: tuple[int, int]


SITES = {
    'C1.62': Sites(0x10263eae, 0x102669a8, 0x102669b2, 0x10266bc4, 0x10266bd8, 0x10308344,
                  0x10299f4e, 0x10264464, 0x10264412, 0x102643fa, 0x102650b8, (0x10264bc0, 0x10264c44)),
    'C1.70': Sites(0x10263fea, 0x10266ae4, 0x10266aee, 0x10266d00, 0x10266d14, 0x10308b7c,
                  0x1029a17a, 0x102645a0, 0x1026454e, 0x10264536, 0x102651f4, (0x10264cfc, 0x10264d80)),
}
RESOURCE_ID = 0x1a
HEAP = RAM + 0x1f0000
HEAP_SIZE = 0x10000


class W8Owner:
    def __init__(self, trace, build, *, profile=2, mode=6, rate=0):
        """Use a supplied resource profile, independent of the movie rate selector."""
        assert profile in range(2, 7)
        assert (mode, rate) in ((6, 0), (6, 4), (7, 4), (21, 4), (25, 4))
        self.source_mode, self.rate_code = mode, rate
        self.trace, self.build, self.profile = trace, build, profile
        self.s = SITES[build]
        self.surface = SURFACES[build]
        self.resource = RESOURCE[build]
        self.origin = ORIGIN[build]
        self.pool = word(trace, self.surface.request_surface + 0x39a)
        self.static = word(trace, self.surface.request_surface + 0x39e)
        self.catalog = self.origin.backing_catalog + RESOURCE_ID * 0x38
        self.manager = self.origin.manager_state + MANAGER_STRIDE * RESOURCE_ID
        self.profile_addr = self.origin.backing_handle - 0xc
        self.handle_addr = self.origin.backing_handle + 0x28
        self.next_heap = HEAP
        self.allocations = {}
        self.free_lists = {}
        self.lookups = []
        self.slots = []
        self.issued = []
        trace.cpu.mem_map(HEAP, HEAP_SIZE)
        for address in (self.pool, self.pool + 0x16f, self.static, self.static + 0x8c,
                        self.catalog, self.catalog + 0x37, self.manager, self.manager + 0x34,
                        self.manager + 0x2f2c, self.manager + 0x2f6c, self.origin.manager_lock,
                        self.origin.backing_addresses + 4 * RESOURCE_ID, self.profile_addr,
                        self.handle_addr):
            ensure_page(trace, address)

    def allocate(self, cpu, pc, width, unused):
        size, arena = registers(cpu, R0, R1)
        assert arena == 0 and size in (8, 12, 0x14, 0x60, 0x68, 0x108), (pc, size, arena)
        free = self.free_lists.setdefault(size, [])
        if free:
            address = free.pop()
        else:
            address = self.next_heap
            self.next_heap += (size + 7) & ~7
            assert self.next_heap <= HEAP + HEAP_SIZE
        self.allocations[address] = size
        cpu.reg_write(R0, address)
        return_from_service(cpu, pc, width, unused)

    def free(self, cpu, pc, width, unused):
        address = cpu.reg_read(R0)
        size = self.allocations.pop(address)
        self.free_lists[size].append(address)
        return_from_service(cpu, pc, width, unused)

    def observe_lookup(self, cpu, pc, width, unused):
        self.lookups.append(registers(cpu, R0, R1))

    def services(self):
        trace = self.trace
        locks = dict.fromkeys((trace.s.copy - 0x2c, trace.s.copy - 0x32), return_from_service)
        return code_hooks(trace, {**locks, self.surface.heap_alloc: self.allocate,
                                  self.surface.heap_free: self.free, self.s.lookup: self.observe_lookup})

    def members(self, offset):
        return contents(self.trace, self.pool + offset)

    def describe(self, obj, index, span):
        from avc_producer_config import descriptor

        trace = self.trace
        allocation, object_index, cached_base = trace.unpack(obj + 4, '3I')
        assert object_index == index and cached_base == span[0]
        assert trace.unpack(allocation, '2I') == span
        desc = descriptor(trace, obj)
        wide = self.source_mode != 6
        pitch, gap = (3024, 0x342420) if wide else (2016, 0x22c2c0)
        extent = (2014 if self.rate_code else 2012, 1130)
        assert desc == dict(tag=1 if wide else 2, format=2 if wide else 0,
                            pitch=(pitch, pitch), storage=extent, active=extent, crop=(4, 4),
                            planes=(span[0], span[0] + gap))
        return dict(object=obj, index=index, planes=desc['planes'], descriptor=desc,
                    allocation=allocation, span=span)

    def prepare(self, frame, *, resource=True):
        """Execute startup slices through the native two-slot constructor.

        The resource loop and profile copy run from an already chosen profile.
        Synthetic metadata heap and uncontended mutexes are the only services
        here. Resource absence skips exactly its profile-table iteration.
        """
        trace, s, r = self.trace, self.s, self.resource
        cpu = trace.cpu
        assert trace.unpack(frame + 0xd, 'B') == (self.source_mode,)
        cfg = word(trace, frame + 0x144)
        assert trace.unpack(cfg + 0x4d4, '3B') == (0, 1, self.rate_code)
        ensure_page(trace, cfg + 0x2795)
        assert not word(trace, self.handle_addr) and not self.members(0x10)
        assert not word(trace, self.static)
        assert not word(trace, r.registry + 4 * RESOURCE_ID)
        profile_arg = HEAP + HEAP_SIZE - 0x10
        trace.put(profile_arg, 'I', self.profile)
        start, stop = r.mode_loop
        watched = ((r.registry + 4 * RESOURCE_ID, 4), (self.handle_addr, 4), (self.pool, 4),
                   (self.profile_addr, 4), (self.catalog + 4, 4), (self.pool + 0x18, 4))
        with self.services(), watch_writes(trace, watched) as startup_writes:
            trace.run(s.pool_init, stop=s.pool_init + 10)
            assert word(trace, self.pool) == 1
            assert trace.unpack(self.pool + 0x90, '4I') == (0, 0, 0, 8)
            trace.run(r.common_loop[0], stop=r.common_loop[0] + 4)
            trace.run(start - 0x26, stop=start, regs=((R5, profile_arg),))
            _, registry, table = registers(cpu, R4, R6, R7)
            assert registry == r.registry
            record = word(trace, table + 4 * RESOURCE_ID)
            object_size, size, chunk, extra, base, flags = trace.unpack(record, '6I')
            assert (object_size, size, extra, flags) == (0x68, 2 * chunk, 0, 0x700)
            assert base and chunk and base + size < 1 << 32
            if resource:
                trace.run(start, stop=stop, regs=((R4, RESOURCE_ID),))
                assert cpu.reg_read(R0) == 1 and word(trace, r.registry + 4 * RESOURCE_ID) == base
            trace.run(stop + 6, stop=stop + 0x12, regs=((R5, profile_arg),))
            assert trace.unpack(self.profile_addr, 'B') == (self.profile,)
            # The tone arm rejoins resource 1A via a third BL to the same helper.
            delta = {6: 0, 7: 0x5c, 21: 0x9e, 25: 0x9e}[self.source_mode]
            trace.run(s.mode6 + delta, stop=s.after_reserve + delta, regs=((R4, frame),))
            reserve_status = cpu.reg_read(R0)
            assert reserve_status == int(resource)
            handle = word(trace, self.handle_addr)
            assert handle == (RESOURCE_ID << 16 if resource else 0)
            backing_record = word(trace, self.catalog + 4)
            if resource:
                assert trace.unpack(backing_record, '5I') == (handle, base, size, chunk, 2)
            else:
                assert not backing_record
            trace.run(s.pool_build, stop=s.pool_ready, regs=((R4, frame),))
        objects = self.members(0x10)
        assert len(objects) == (2 if resource else 0)
        assert self.lookups == ([(handle, 0), (handle, 1)] if resource else [])
        for index, obj in enumerate(objects):
            self.slots.append(self.describe(obj, index, (base + index * chunk, chunk)))
        return dict(profile=self.profile, profile_address=self.profile_addr, table=table, record=record,
                    resource=RESOURCE_ID, rom_geometry=(object_size, size, chunk, extra, base, flags),
                    backing_record=backing_record, handle=handle, reserve_status=reserve_status,
                    pool=self.pool, static=self.static, lookup_order=tuple(self.lookups),
                    slots=self.slots, startup_writes=startup_writes)

    def acquire(self, frame):
        """Execute the actual writer of frame+0x94, with no supplied object."""
        trace, s = self.trace, self.s
        field = frame + 0x94
        assert trace.unpack(frame + 0xd, 'B') == (self.source_mode,) and not word(trace, field)
        original = self.members(0x10)
        mipu_pending = self.members(0x70)
        iip_pending = self.members(0x90)
        stores = []

        def observe(cpu, pc, width, unused):
            stores.append((pc, *registers(cpu, R0, R4)))

        markers = dict.fromkeys((s.assign_store, s.static_store), observe)
        first_lookup = len(self.lookups)
        with self.services(), code_hooks(trace, markers), watch_writes(trace, ((field, 4),)) as writes:
            trace.run(self.surface.frame_source, stop=s.assign_end, regs=((R4, frame),))
        obj = word(trace, field)
        if original:
            assert writes == [(s.assign_store, field, 4, 0, obj)]
            assert stores == [(s.assign_store, obj, frame)] and obj == original[0]
            ready = self.members(0x10)
            assert ready[:-1] == original[1:] and ready[-1] not in original + mipu_pending + iip_pending
            assert self.members(0x70) == mipu_pending + [obj]
            assert self.members(0x90) == iip_pending + [obj]
            assert not self.members(0x50)
            index = word(trace, obj + 8)
            handle = word(trace, self.handle_addr)
            assert self.lookups[first_lookup:] == [(handle, index)] * 2
            slot = self.describe(obj, index, self.slots[index]['span'])
            self.describe(ready[-1], index, slot['span'])
            assert slot['object'] not in [previous['object'] for previous in self.issued]
            observed = dict(**slot, frame=frame, writer=s.assign_store, replacement=ready[-1],
                            source_before=original, source_after=ready,
                            request_before=mipu_pending, request_after=self.members(0x70),
                            iip_before=iip_pending, iip_after=self.members(0x90),
                            lookup_order=self.lookups[first_lookup:])
            self.issued.append(observed)
            return observed
        assert not obj and not writes and not self.members(0x70)
        assert stores == [(s.static_store, 0, frame)]
        return dict(frame=frame, object=0, writer=s.static_store, request_after=[])

    def consume(self, frame, request, *, count=1):
        """Run the stock MIPU request copy of pending W8 descriptors, not DMA."""
        trace = self.trace
        before = self.members(0x70)
        iip = self.members(0x90)
        assert 0 < count <= 4 and len(before) >= count
        with self.services():
            trace.run(self.surface.request_surface, stop=self.s.request_end,
                      regs=((R4, frame), (R5, count), (R6, request + 4)))
        copies = []
        for index, obj in enumerate(before[:count]):
            destination = request + 0x1ac + index * 0x68
            assert trace.cpu.mem_read(destination, 0x68) == trace.cpu.mem_read(obj, 0x68)
            copies.append(dict(record=destination, object=obj, planes=trace.unpack(destination + 0x2c, '2I')))
        assert self.members(0x70) == before[count:]
        assert self.members(0x90) == iip
        return copies

    def consume_iip(self, frame, input_job, *, count=4):
        """Replay only the IIP builder's W8 prefix; do not program IIP here."""
        trace = self.trace
        before = self.members(0x90)
        mipu = self.members(0x70)
        assert 0 < count <= 4 and len(before) >= count
        start, stop = self.s.iip_copy
        with self.services():
            trace.run(start, frame, count, input_job + 4, stop=stop)
        copies = []
        for index, obj in enumerate(before[:count]):
            destination = input_job + 0x18 + index * 0x68
            assert trace.cpu.mem_read(destination, 0x68) == trace.cpu.mem_read(obj, 0x68)
            copies.append(dict(record=destination, object=obj, planes=trace.unpack(destination + 0x2c, '2I')))
        assert self.members(0x90) == before[count:]
        assert self.members(0x70) == mipu
        return copies


def run_case(data, build, *, profile=2, resource=True):
    from avc_producer_config import select_movie_mode

    trace = WaitTrace(data, BUILDS[build][1])
    initialise(trace, REGISTRATION[build])
    mode, kind = select_movie_mode(trace, build, rate=0, apply_snapshot_filter=True)
    assert (mode, kind) == (6, 9)
    owner = W8Owner(trace, build, profile=profile)
    frames = []
    for ordinal in range(1, 5 if resource else 2):
        frame = CTX if ordinal == 1 else CTX + ordinal * 0x400
        trace.put(frame + 0xd, 'B', mode)
        trace.put(frame + 0x144, 'I', CFG)
        if ordinal == 1:
            startup = owner.prepare(frame, resource=resource)
        acquisition = owner.acquire(frame)
        if resource:
            assert acquisition['index'] == (ordinal - 1) % 2
        else:
            assert not acquisition['object']
        frames.append(acquisition)
    queued = owner.members(0x70)
    if resource:
        assert len(set(queued)) == 4
        assert len({frame['planes'] for frame in frames}) == 2
        copies = owner.consume(CTX, ARG + 0x1000, count=4)
        iip_copies = owner.consume_iip(CTX, ARG + 0x0800)
        assert [(copy['object'], copy['planes']) for copy in copies] == [
            (frame['object'], frame['planes']) for frame in frames]
        assert [(copy['object'], copy['planes']) for copy in iip_copies] == [
            (frame['object'], frame['planes']) for frame in frames]
    else:
        copies = iip_copies = []
    return dict(mode=mode, job=kind, startup=startup, frames=frames,
                pending_before=queued, pending_after=owner.members(0x70), mipu_copies=copies,
                iip_pending_after=owner.members(0x90), iip_copies=iip_copies)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without optimization to keep trace assertions enabled')
    data = load_master(args.master, args.build)
    stock = run_case(data, args.build)
    alternate = run_case(data, args.build, profile=3)
    absent = run_case(data, args.build, resource=False)
    assert stock['startup']['slots'][0]['planes'] != alternate['startup']['slots'][0]['planes']
    result = dict(load_base=BASE, sha256=BUILDS[args.build][0], stock=stock,
                  alternate_profile=alternate, absent_resource=absent)
    print(json.dumps(format_hex(result), indent=2))
    print(f'{args.build} PASS: resource registration, W8 ownership, paired copy and absence control')


if __name__ == '__main__':
    main()
