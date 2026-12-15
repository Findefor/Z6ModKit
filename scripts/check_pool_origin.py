"""Trace normal stock video descriptor registration, assignment and pool return."""
import argparse
import json
from pathlib import Path
from typing import NamedTuple

from unicorn import UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R4 as R4

from analyze_frame_producer import ARG, BUILDS, CFG, CTX, STACK, STOP, load_master
from check_event_contract import PREPARED
from check_frontend_handoff import OWNER
from trace_card_format import ensure_page
from trace_card_wait import enter
from trace_frame_identity import code_hooks, return_from_service
from trace_mipu_registration import PC, R0, R1, R2, format_hex, registers
from trace_mipu_wait import WaitTrace, word


class Sites(NamedTuple):
    pool: int
    global_init: int
    global_init_end: int
    start: int
    publish: int
    backing_addresses: int
    backing_catalog: int
    manager_state: int
    manager_lock: int
    backing_handle: int
    alloc: int
    free: int
    select_pool: int
    match_append: int
    frame_end: int
    return_command: int
    return_append: int
    counter_append: int
    counter_prepend: int
    notice: int
    notice_state: int
    notice_returned: int
    describe: int
    describe_end: int


SITES = {
    'C1.62': Sites(0xc269ce24, 0x10239370, 0x102393c0, 0x1023b6ba, 0x102cc970,
                  0xc269dfd0, 0xc1e9157c, 0xc1d68c2c, 0xc18108d4, 0xc269e128,
                  0x1034b2cc, 0x1034b31a, 0x1023b9a4, 0x102cdec0, 0x1023ba50, 0x1023c0b2,
                  0x102cdda6, 0x1034b078, 0x1034b046, 0x1031b89a, 0xc18685f0, 0x1031b8c2,
                  0x1023c064, 0x1023c078),
    'C1.70': Sites(0xc269fae4, 0x10239430, 0x10239480, 0x1023b77a, 0x102ccd24,
                  0xc26a0c90, 0xc1e93ffc, 0xc1d6b6ac, 0xc18108d4, 0xc26a0de8,
                  0x1034c1f0, 0x1034c23e, 0x1023ba64, 0x102ce274, 0x1023bb10, 0x1023c172,
                  0x102ce15a, 0x1034bf9c, 0x1034bf6a, 0x1031c20e, 0xc1868a70, 0x1031c236,
                  0x1023c124, 0x1023c138),
}
HEAP, BACKING, MANAGER = 0x30000000, 0x50000000, 0x10
LISTS = (0x10, 0x30, 0x50, 0x70, 0x90, 0xb0, 0x130, 0x150)


class PoolTrace(WaitTrace):
    def memory_helper(self, cpu, address, width, unused):
        if address == self.s.copy and cpu.reg_read(R2) == 0x38:
            return  # Keep the original ARM metadata copy.
        super().memory_helper(cpu, address, width, unused)


def counts(trace, pool):
    return tuple(word(trace, pool + offset + 8) for offset in LISTS)


def contents(trace, header):
    head, tail, count = trace.unpack(header, '3I')
    node, prior = head, tail
    items = []
    for _ in range(count):
        assert node and node != header + 0x14
        previous, following, descriptor = trace.unpack(node, '3I')
        assert previous == prior
        items.append(descriptor)
        prior, node = node, following
    assert node == head and prior == tail
    return items


def prepare_manager(trace, s):
    # Already configured address region; Nikon's registrar, not this fixture,
    # creates the indexed backing record and increments its count.
    state = s.manager_state + MANAGER * 0x2f70 + 0x2f6c
    catalog = s.backing_catalog + MANAGER * 0x38
    region = ARG + 0x100
    for address in (state, catalog + 0x34, s.manager_lock, s.backing_handle):
        ensure_page(trace, address)
    ensure_page(trace, s.backing_addresses)
    trace.put(s.backing_addresses + 4 * MANAGER, 'I', BACKING)
    trace.put(region, '2I', BACKING, 0x08000000)
    trace.put(state, 'I', region)
    trace.put(catalog, 'I', region)
    trace.put(catalog + 0x30, '2I', BACKING, 0x08000000)
    return catalog


def run_case(data, build, reserve, *, continue_from_registration=None):
    s, owner, prepared = SITES[build], OWNER[build], PREPARED[build]
    trace = PoolTrace(data, BUILDS[build][1])
    cpu, pool = trace.cpu, s.pool
    cpu.mem_map(HEAP, 0x4000)
    for address in (pool - 0xa0, pool + 0x170, 0xc1888000, 0xc1887000, s.notice_state):
        ensure_page(trace, address)
    catalog = prepare_manager(trace, s)
    trace.put(CTX + 0x144, 'I', CFG)
    # Ordinary mode selects four buffers. Stage the legitimate frame setup
    # flag later so the descriptor's normal key reservation is also exercised.
    trace.put(CFG, 'I', 0)
    allocated, freed, steps, counter_stores = [], [], [], []
    cursor = HEAP
    stage = 'header construction'

    def alloc(cpu, pc, width, unused):
        nonlocal cursor
        size, kind = registers(cpu, R0, R1)
        assert kind == 0 and size in (8, 12, 0x14, 0x30, 0x38, 0x120), (stage, size, kind)
        address = cursor
        cursor += (size + 7) & ~7
        assert cursor <= HEAP + 0x4000
        allocated.append((size, address))
        cpu.mem_write(address, b'\xa5' * size)
        cpu.reg_write(R0, address)
        return_from_service(cpu, pc, width, unused)

    def free(cpu, pc, width, unused):
        address = cpu.reg_read(R0)
        assert any(address == start for _, start in allocated)
        freed.append(address)
        return_from_service(cpu, pc, width, unused)

    def observe(cpu, pc, width, unused):
        steps.append((stage, pc, registers(cpu, R0, R1, R2), counts(trace, pool)))

    def counter_store(cpu, access, address, size, value, unused):
        pc = cpu.reg_read(PC)
        if pc in (s.counter_append, s.counter_prepend):
            counter_stores.append((stage, pc, address - pool, size, value))

    markers = dict.fromkeys((s.publish, s.match_append, s.return_append, prepared.refill,
                            prepared.ready_add, prepared.ready_pop, s.return_command), observe)
    services = {owner.lock: return_from_service, owner.unlock: return_from_service,
                s.alloc: alloc, s.free: free}
    hook = cpu.hook_add(UC_HOOK_MEM_WRITE, counter_store, begin=pool, end=pool + 0x170)
    try:
        with code_hooks(trace, {**markers, **services}):
            enter(trace, s.global_init, s.global_init_end, STACK, ())
            empty = counts(trace, pool)
            assert empty == (0,) * len(LISTS)
            assert trace.unpack(pool + 0x10, '4I') == (0, 0, 0, 24)
            assert word(trace, pool) == 2

            stage = 'descriptor registration'
            enter(trace, s.start, STOP, STACK, (CTX,))
            assert word(trace, s.backing_handle) == (MANAGER << 16)
            assert word(trace, catalog + 0x2c) == 1
            published = [record for record in steps if record[1] == s.publish]
            assert len(published) == 4, published
            objects = [args[1] for _, _, args, _ in published]
            assert [args[0] for _, _, args, _ in published] == [pool + 0x10] * 4
            assert [row[3][0] for row in published] == list(range(4))
            assert [value for area, _, offset, size, value in counter_stores
                    if area == stage and offset == 0x18 and size == 4] == [1, 2, 3, 4]
            assert counts(trace, pool) == (4, 0, 0, 0, 0, 0, 0, 0)

            assert contents(trace, pool + 0x10) == objects
            rows = []
            for index, desc in enumerate(objects):
                raw = trace.unpack(desc + 4, '5I')
                base, span = trace.unpack(raw[0], '2I')
                assert raw[1:] == (index, base, 0, 0)
                assert word(trace, desc + 0x34) == base == BACKING + index * span
                assert (0x38, desc) in allocated and (8, raw[0]) in allocated
                rows.append(dict(descriptor=desc, ordinal=index, backing=base, span=span))

            if continue_from_registration is not None:
                # Another experiment may consume the live pool with its own
                # stock path, while retaining this exact initializer and heap.
                return continue_from_registration(trace, CTX, rows)

            stage = 'frame assignment and reservation'
            trace.put(CTX + 0x40, 'I', int(reserve))
            trace.put(CTX + 0x2c, 'I', 1)
            trace.run(s.select_pool, stop=s.frame_end, regs=((R4, CTX),))
            assert word(trace, CTX + 0x68) == objects[0]
            refill = [row for row in steps if row[1] == prepared.refill]
            ready_add = [row for row in steps if row[1] == prepared.ready_add]
            ready_pop = [row for row in steps if row[1] == prepared.ready_pop]
            assert len(refill) == len(ready_add) == len(ready_pop) == 1
            assert refill[0][2][:2] == (0, pool)
            assert ready_add[0][2][:2] == (pool + 0x50, objects[0])
            assert ready_pop[0][2][0] == pool + 0x50
            assert refill[0][3][:4] == ready_add[0][3][:4] == (4, 0, 0, 0)
            assert ready_pop[0][3] == (4, 0, 1, 1, 1, 1, 0, 0)
            before_return = counts(trace, pool)
            assert before_return == ((3, 1, 0, 0, 0, 0, 0, 0) if reserve
                                     else (4, 0, 0, 0, 0, 0, 0, 0)), (before_return, steps)
            assert contents(trace, pool + 0x30) == (objects[:1] if reserve else [])
            source_before = objects[1:] if reserve else objects[1:] + objects[:1]
            assert contents(trace, pool + 0x10) == source_before
            assert word(trace, objects[0] + 0x14) == 0
            assert any(row[1] == s.match_append for row in steps) == reserve

            stage = 'metadata copy'
            output = ARG + 0x800
            trace.cpu.mem_write(output + 0x4f8, b'\xa5' * 0x38)
            enter(trace, s.describe, s.describe_end, STACK, (CTX, output))
            assert bytes(cpu.mem_read(output + 0x4f8, 0x38)) == bytes(cpu.mem_read(objects[0], 0x38))
            assert counts(trace, pool) == before_return

            # This receiver counts notifications without an object argument.
            # The model supplies the phase, expected count and callback entry,
            # not a success return or the hardware producer of the notice.
            trace.put(s.notice_state + 6, 'B', 3)
            trace.put(s.notice_state + 0xa8, '2I', 2, 0)
            stage = 'first notice'
            trace.run(s.notice)
            assert trace.unpack(s.notice_state + 0xa8, '2I') == (2, 1)
            assert trace.unpack(s.notice_state + 6, 'B') == (3,)
            assert counts(trace, pool) == before_return
            assert contents(trace, pool + 0x10) == source_before
            assert not any(row[1] == s.return_command for row in steps)
            assert word(trace, CTX + 0x68) == objects[0]
            assert contents(trace, pool + 0x30) == (objects[:1] if reserve else [])

            # The last notice now crosses the original count gate. End the
            # trace before the subsequent dispatch. Do not reissue or use a
            # frame pointer after the normal batch return.
            stage = 'final notice'
            trace.run(s.notice, stop=s.notice_returned)
            assert trace.unpack(s.notice_state + 0xa8, '2I') == (0, 0)
            after_return = counts(trace, pool)
            assert after_return == (4, 0, 0, 0, 0, 0, 0, 0)
            source_after = objects if reserve else source_before
            assert contents(trace, pool + 0x10) == source_after
            assert sum(row[1] == s.return_command for row in steps) == 1
            assert sum(row[1] == s.return_append for row in steps) == int(reserve)
            source_writes = [value for area, pc, offset, size, value in counter_stores
                             if area == stage and pc == s.counter_prepend and offset == 0x18 and size == 4]
            assert source_writes == ([4] if reserve else [])
            assert word(trace, objects[0] + 0x14) == 0
            assert not freed
    finally:
        cpu.hook_del(hook)
    return dict(pool=pool, descriptors=rows, before_notices=before_return, after_first_notice=before_return,
                after_final_notice=after_return, source_before=source_before, source_after=source_after,
                steps=steps, native_counter_stores=counter_stores)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without optimization to keep trace assertions enabled')
    data = load_master(args.master, args.build)
    result = dict(sha256=BUILDS[args.build][0], reserved=run_case(data, args.build, True),
                  not_reserved=run_case(data, args.build, False))
    print(json.dumps(format_hex(result), indent=2))
    print(f'{args.build} PASS: stock registration, assignment, notice gate and empty-return control')


if __name__ == '__main__':
    main()
