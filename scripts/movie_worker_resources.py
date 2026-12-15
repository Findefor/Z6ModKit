"""Bounded stock resource registration for the mode-2 list-worker replay."""

from contextlib import contextmanager
from typing import NamedTuple

from unicorn.arm_const import UC_ARM_REG_R5 as R5, UC_ARM_REG_R6 as R6, UC_ARM_REG_R7 as R7

from trace_mipu_wait import (R0, R1, R4, RAM, code_hooks, ensure_page,
                             registers, return_from_service, word)


class ResourceSites(NamedTuple):
    common_loop: tuple[int, int]
    mode_loop: tuple[int, int]
    common_table: int
    mode_tables: tuple[int, int]
    registry: int
    manager: int
    heap_alloc: int
    cache: int
    config: int


SITES = {
    'C1.62': ResourceSites((0x10302be2, 0x10302bf8), (0x10302c24, 0x10302c3a),
                           0x1197ab38, (0x1197acb4, 0x1197ae30), 0xc269dfd0, 0xc1d68c2c,
                           0x1034b2cc, 0x1034aef8, 0xc2369440),
    'C1.70': ResourceSites((0x1030341a, 0x10303430), (0x1030345c, 0x10303472),
                           0x11993480, (0x119935fc, 0x11993778), 0xc26a0c90, 0xc1d6b6ac,
                           0x1034c1f0, 0x1034be1c, 0xc236c080),
}
GEOMETRY = {
    0x0c: (0x80, 0xdd2200, 0x49b600, 0, 0xcea00000, 0x700),
    0x2d: (0x68, 0x1fa4000, 0xfd2000, 0, 0xa6c0d800, 0x700),
}
MANAGER_STRIDE = 0x2f70
METADATA = {0x0c: RAM + 0xb0000, 0x2d: RAM + 0xb0400}


class WorkerResources:
    def __init__(self, trace, sites, timeline):
        self.trace, self.s, self.timeline = trace, sites, timeline
        self.spans = {}

    @contextmanager
    def observe(self):
        def cache(cpu, pc, width, unused):
            address, length = registers(cpu, R0, R1)
            for resource, (base, size) in self.spans.items():
                if base <= address < base + size:
                    chunk = GEOMETRY[resource][2]
                    assert (address - base) % chunk == 0 and length == chunk
                    self.timeline.append(dict(event='worker_resource_cache_boundary',
                                              pc=pc, resource=resource, address=address, size=length))
                    return_from_service(cpu, pc, width, unused)
                    break

        if self.spans:
            with code_hooks(self.trace, {self.s.cache: cache}):
                yield
        else:
            yield

    def select_profile(self, mode):
        # Provide only the profile byte. Execute both the registry literal
        # loads and the Thumb selector, including the empty profile-2 lookup.
        trace, s = self.trace, self.s
        arg = RAM + 0xb0800
        ensure_page(trace, arg)
        trace.put(arg, 'B', mode)
        start, stop = s.mode_loop
        trace.run(s.common_loop[0], stop=s.common_loop[0] + 4)
        trace.run(start - 0x26, stop=start, regs=((R5, arg),))
        table = trace.cpu.reg_read(R7)
        assert registers(trace.cpu, R4, R6, R7) == (0, s.registry, s.mode_tables[mode - 2])
        record = word(trace, table + 4 * 0x2d)
        self.timeline.append(dict(event='profile', pc=start - 0x26, mode=mode,
                                  table=table, record_2d=record))
        if mode == 2:
            assert record == 0
            trace.run(start, stop=stop, regs=((R4, 0x2d),))
            assert trace.cpu.reg_read(R0) == word(trace, s.registry + 4 * 0x2d) == 0

    def register(self, resource):
        trace, s = self.trace, self.s
        cpu = trace.cpu
        obj_size, size, chunk, _, base, _ = GEOMETRY[resource]
        manager = s.manager + MANAGER_STRIDE * resource
        registry = s.registry + resource * 4
        for address in (manager, manager + 0x34, manager + MANAGER_STRIDE - 0x44,
                        manager + MANAGER_STRIDE - 4, registry, 0xc18108d4):
            ensure_page(trace, address)
        assert trace.unpack(manager + 0x14, '7I') == (0,) * 7
        assert word(trace, registry) == 0

        # Stock ROM supplies the unrelocated base and chunk geometry.
        page = base & ~0xfff
        cpu.mem_map(page, ((base + size + 0xfff) & ~0xfff) - page)
        count = size // chunk
        assert count * chunk == size
        metadata = METADATA[resource]
        metadata_size = (28 + obj_size) * count
        ensure_page(trace, metadata)
        calls = []

        def metadata_heap(cpu, pc, width, unused):
            # Supply only the general metadata allocation requested by the
            # constructor. All resource lists and object fields are stock stores.
            assert not calls and registers(cpu, R0, R1) == (metadata_size, 0)
            calls.append(pc)
            cpu.reg_write(R0, metadata)
            return_from_service(cpu, pc, width, unused)

        # Both entry checkpoints are single iterations of the real startup
        # loops; they publish the registry base before calling the registrar.
        if resource == 0x0c:
            # Preserve the zeroed optional-mode fields of this session.
            ensure_page(trace, s.config + 0x2898)
            ensure_page(trace, s.config + 0x2b40)
            start, stop = s.common_loop
            table = s.common_table
            assert word(trace, ((start + 4) & ~3) + 0x384) == table
            regs = ((R4, resource),)
        else:
            start, stop = s.mode_loop
            table = cpu.reg_read(R7)
            assert table == s.mode_tables[1]
            regs = ((R4, resource),)
        record = word(trace, table + 4 * resource)
        assert trace.unpack(record, '6I') == GEOMETRY[resource]
        with code_hooks(trace, {s.heap_alloc: metadata_heap}):
            trace.run(start, stop=stop, regs=regs)

        assert len(calls) == 1 and cpu.reg_read(R0) == 1
        assert word(trace, registry) == base
        assert trace.unpack(manager + 0x2c, '2I') == (count, metadata)
        assert word(trace, manager + 0x1c) == count  # Ready count.
        taken = manager + 0x20
        assert trace.unpack(taken, '2I') == (taken, taken)
        for index in range(count):
            assert trace.unpack(metadata + index * 28, '4I') == (
                base + index * chunk, chunk, metadata + 28 * count + index * obj_size, obj_size)
        self.spans[resource] = (base, size)
        self.timeline.append(dict(event='worker_resource_registered', pc=start, resource=resource,
                                  table=table, record=record, address=base, size=size, chunk=chunk,
                                  count=count, metadata=metadata, metadata_size=metadata_size))


def prepare_resources(service, build, timeline, enabled):
    trace = service.trace
    resources = WorkerResources(trace, SITES[build], timeline)
    ids = tuple(enabled)
    assert len(set(ids)) == len(ids) and set(ids) <= GEOMETRY.keys()
    old = trace.cpu.context_save()
    try:
        if 0x0c in ids:
            resources.register(0x0c)
        resources.select_profile(3 if 0x2d in ids else 2)
        if 0x2d in ids:
            resources.register(0x2d)
    finally:
        trace.cpu.context_restore(old)
    return resources
