"""Offline stock property rule and snapshot diagnostics; never calls START."""
import argparse
import json
from pathlib import Path
from typing import NamedTuple

from unicorn import UC_HOOK_MEM_WRITE

from analyze_frame_producer import BASE, BUILDS, RAM, STACK, STOP, load_master
from avc_w8_property import SITES as PROPERTY
from avc_w8_restart import SITES as RECORD
from avc_w8_upper import SITES as UPPER
from trace_card_avc import prepare_mutex_pool, source_probe
from trace_mipu_registration import initialise, resume
from trace_mipu_wait import (LR, PC, R0, R1, R2, R3, R4, SP, REGISTRATION,
                             SITES as WAIT, NativeFlags, WaitTrace, code_hooks, ensure_page,
                             registers, watch_writes, word)


TRACE = Path(__file__).resolve().parents[1] / "docs/experiments/avc-w8-key4-origin.json"


class Sites(NamedTuple):
    boot_table: int
    import_check: int
    live_snapshot: int
    event_store: int
    rule_descriptor: int
    mirror_table_literal: int
    mirror_write: int
    mirror_mutex: int
    batch_entry: int
    batch_call: int
    chunk_call: int
    batch_mutex: int
    batch_work: int
    queue_pool: int
    key3_expand: int


SITES = {
    'C1.70': Sites(0x1198f8a8, 0x1010261e, 0x1045a9b6, 0x1045b17c, 0x11906c70,
                  0x10102294, 0x10102240, 0xc185e5f4, 0x103f7d9a, 0x103f7e78,
                  0x10289102, 0xc188ccc0, 0xc2a4bb8c, 0xc2437fa0, 0x1023fdac),
    'C1.62': Sites(0x11976f60, 0x101025ea, 0x10459ae2, 0x1045a2a8, 0x118ee3b8,
                  0x10102260, 0x1010220c, 0xc185e180, 0x103e6202, 0x103e62e0,
                  0x10288f2c, 0xc188c7fc, 0xc2a48ec0, 0xc24352f8, 0x1023fc70),
}
SELECTORS = (0x1b0c, 4, 0x168c, 0x4000011b, 0x4000011c, 0x40000330, 0x40000112, 0x40000100)
WORDS = (4, 0x168c)
# (rule packet in SELECTORS order, effective value).
TRIALS = {
    'boot': ((0, 0, 0, 0, 0, 0, 0, 0x12), 0),
    'key4': ((0, 1, 0, 0, 0, 0, 0, 0x12), 1),
    'latched_zero': ((0, 1, 0, 0, 0, 0, 1, 0x12), 0),
    'latched_one': ((0, 0, 1, 0, 0, 0, 1, 0x12), 1),
    'override_zero': ((0, 1, 0, 1, 0, 0, 0, 0x12), 0),
    'override_one': ((0, 0, 0, 1, 1, 0, 0, 0x12), 1),
    'latch_beats_override': ((0, 1, 1, 1, 0, 0, 1, 0x12), 1),
    'inhibit_beats_override': ((0, 1, 1, 1, 1, 0, 1, 0x92), 0),
    'bit_5': ((0, 1, 0, 0, 0, 0, 0, 0x32), 0),
    'bit_7': ((0, 1, 0, 0, 0, 0, 0, 0x92), 0),
    'bit_9': ((0, 1, 0, 0, 0, 0, 0, 0x212), 0),
    'unused_aux': ((0, 1, 0, 0, 0, 1, 0, 0x12), 1),
    'bit_0': ((0, 1, 0, 0, 0, 0, 0, 0x13), 0),
    'bit_0_override': ((0, 0, 0, 1, 1, 0, 1, 0x13), 1),
    'readiness_same': ((1, 1, 1, 0, 0, 0, 0, 0x12), 1),
    'readiness_changed': ((1, 1, 0, 0, 0, 0, 0, 0x12), 1),
    'narrow_key4': ((0, 0x101, 0, 0, 0, 0, 0, 0x12), 1),
}
KEY_CONTROLS = ('boot', 'key4', 'latched_zero', 'override_one', 'bit_7',
                'bit_0', 'bit_0_override', 'readiness_same')


def guest_call(t, addr, *args, stop=STOP, regs=()):
    for reg, value in [*zip((R0, R1, R2, R3), args), *regs]:
        t.cpu.reg_write(reg, value)
    t.cpu.reg_write(SP, STACK)
    t.cpu.reg_write(LR, STOP | 1)
    t.cpu.ctl_flush_tb()
    resume(t, addr, stop, count=2_000_000)
    return t.cpu.reg_read(R0)


def boot_evidence(t, s):
    table = word(t, 0x10101f94)
    kinds = word(t, 0x10101be0)
    import_table = word(t, 0x10101be8)
    # Mode 0 begins at table+2; the other two modes start at terminators.
    selectors = list(t.cpu.mem_read(s.boot_table, 83))
    lists = [selectors[offset:selectors.index(0x52, offset)] for offset in (2, 0, 1)]
    assert len(lists[0]) == 47 and lists[1:] == [[], []]
    locations = []
    for key in WORDS:
        group = key >> 8
        meta = table + 28*group
        seq = t.unpack(meta+12, 'H')[0] + (key & 255)
        kind, width, address, default = t.unpack(kinds + 16*seq, '4I')
        size, base, origin = t.unpack(meta, '3I')
        copy_flag = word(t, meta+24)
        importer = t.unpack(import_table+16*group, '4I')
        assert width == 4 and kind == 7 and base <= address <= base+size-width
        assert origin+address-base == default and word(t, default) == 0
        assert not any(group in ids for ids in lists) and not any(importer)
        locations.append(dict(key=key, address=address, default=default, group=group, kind=kind,
                              copy_flag=copy_flag, importer=list(importer)))
    return dict(selector_table=s.boot_table, lists=lists, keys=locations)


def copy_controls(t, boot, s):
    cells = [loc['address'] for loc in boot['keys']]
    for addr in cells:
        ensure_page(t, addr)
    probes = {}

    def values():
        return [word(t, addr) for addr in cells]

    for name, pc in (('boot_copy', 0x10101d10), ('reset_persistent', 0x10101d40),
                     ('reset_all', 0x10101eda)):
        # Sentinels tell zero-to-zero from a real default write. Never
        # reused as input to START, native mode or any later diagnostic.
        for addr in cells:
            t.put(addr, 'I', 0x5a)
        with watch_writes(t, [(addr, 4) for addr in cells]) as writes:
            guest_call(t, pc)
        probes[name] = dict(values=values(), writes=[list(row) for row in writes])
    for name, group in (('check_group0', 0), ('check_group16', 0x16)):
        for addr in cells:
            t.put(addr, 'I', 0x5a)
        with watch_writes(t, [(addr, 4) for addr in cells]) as writes:
            ret = guest_call(t, s.import_check, group)
        probes[name] = dict(result=ret, values=values(), writes=[list(row) for row in writes])
    guest_call(t, 0x10101eda)
    assert values() == [0, 0]
    return probes


def rule_probes(t, s, upper, build):
    packet, collector, keys, values, monitors = [RAM+n for n in (0x8000, 0x8100, 0x8400, 0x8500, 0x8600)]
    index, _in, vector, _cfg, producer, _next = t.unpack(s.rule_descriptor, '6I')
    assert index == 4 and producer == upper.rule | 1 and t.unpack(vector, 'I')[0] == 8
    assert t.unpack(word(t, vector+4), '8I') == SELECTORS
    results = {}
    for name in TRIALS if build == 'C1.70' else KEY_CONTROLS:
        inputs, expected = TRIALS[name]
        t.put(packet, '8I', *inputs)
        t.cpu.mem_write(collector, bytes(0x160))
        t.put(collector, '4I', 2, 0, keys, values)
        # No interested observers for the two staged keys. Inspect the
        # collector at the rule boundary before the property task.
        t.put(collector+0x15c, 'I', monitors)
        t.put(monitors, 'I', 0)
        code = guest_call(t, upper.rule, s.rule_descriptor, packet, 0, collector)
        n = word(t, collector+4)
        assert code == 1 and n <= 2
        changes = [[word(t, keys+i*4), word(t, values+i*4)] for i in range(n)]
        assert changes == ([] if inputs[0] == 1 and inputs[2] == expected else
                           [[0x168c, expected], [0x161f, int(expected != 0)]]), (name, changes, expected)
        results[name] = changes
    return results


def mirror_probes(t, s, boot):
    """The pair of writes compares an included key against an excluded one."""
    table = word(t, s.mirror_table_literal)
    rows = [t.unpack(table+i*12, '3I') for i in range(0x1c5)]
    assert rows[-1] == (0, 0, 0)  # inclusive binary-search upper bound at 0x1C4
    key4, = [r for r in rows if r[0] == 4]
    assert key4 == (4, 0x10, 2)
    assert not any(r[0] == 0x168c for r in rows)
    buffer = RAM+0x9000
    cells = [loc['address'] for loc in boot['keys']]
    t.run(t.s.copy-0x88, s.mirror_mutex)
    assert word(t, s.mirror_mutex)
    observations = []
    for key in WORDS:
        t.put(buffer+0x10, 'I', 0x5a5a0000)
        with watch_writes(t, [(buffer+0x10, 4), *((addr, 4) for addr in cells)]) as stores:
            guest_call(t, s.mirror_write, buffer, key, 0x1234)
        observations.append(dict(key=key, after=word(t, buffer+0x10),
                                 stores=list(stores), cells=[word(t, addr) for addr in cells]))
    return dict(table=table, rows=len(rows)-1, key4=list(key4), observations=observations)


def snapshot_probes(t, build, s, upper, location):
    """Two original snapshot producers and the isolated +35/+18C helper."""
    rec = RECORD[build]
    mutex = word(t, ((rec.parameter_receiver+10) & ~3) + 0x50)
    for addr in (mutex, rec.snapshot_literal):
        ensure_page(t, addr)
    t.run(t.s.copy-0x88, mutex)
    assert word(t, mutex)
    snap = word(t, rec.snapshot_literal)
    for addr in (snap, snap+0x18c):
        ensure_page(t, addr)
    message, out = RAM+0x8800, RAM+0x8900
    cases = {}
    for name, live, notice, ready in (
            ('base', 0, None, 1), ('copy_live', 1, None, 1), ('notify_168c', 0, 0x168c, 1),
            ('notify_key4', 0, 4, 1), ('notify_neighbor', 0, 0x168d, 1), ('not_ready', 1, None, 0),
            ('wrong_enum', 2, None, 1)):
        t.put(location, 'I', live)  # diagnostic source, not a finding of a live producer
        t.put(snap+0x18c, 'B', ready)
        t.put(snap+0x35, 'B', 0xee)
        with watch_writes(t, [(snap+0x35, 1)]) as stores:
            guest_call(t, s.live_snapshot, stop=s.live_snapshot+12, regs=((R4, snap),))
        cases[name] = dict(live=t.unpack(snap+0x35, 'B')[0], init=list(stores), ready=ready)
        if notice is not None:
            t.put(message+4, '3I', 1, notice, 1)
            with watch_writes(t, [(snap+0x35, 1)]) as updates:
                guest_call(t, rec.parameter_receiver, 0x043f0000, message)
            cases[name]['update'] = list(updates)
        cases[name]['snapshot'] = t.unpack(snap+0x35, 'B')[0]
        guest_call(t, upper.check35-0x4e, 0, out)
        cases[name]['eligible'] = word(t, out)
        assert cases[name]['eligible'] == int(ready != 0 and cases[name]['snapshot'] == 1)
    return cases


BATCH_CASES = (('other_key', 5, 0), ('on', 4, 1),
               ('unchanged', 4, 1), ('off', 4, 0))
BATCH_FULL = ('full', 4, 1)
KEY3_CASES = (('zero', 3, 0), ('on', 3, 1), ('nonboolean', 3, 2), ('off', 3, 0))
KEY3_PAIRED = (0x576, 0x41d)
KEY3_SENTINELS = (0x1234, 0x5678)
BATCH_SET = 0x101005dc
TYPED_STORE = 0x10101a8e
QUEUE_ENTRY, QUEUE_EXIT = 0x10101000, 0x10101022
QUEUE_FREE_LITERAL, QUEUE_POOL_LITERAL = 0x1010119c, 0x101011a0
QUEUE_VALUES, QUEUE_COUNT, QUEUE_CAPACITY, QUEUE_STRIDE = 0x800, 0x1000, 512, 0x1008
FULL_TAIL = (0x1234, 0x55667788)


def batch_probes(t, build, s, cells, cases=BATCH_CASES, *, key3_sources=None):
    """Native batch API through the live property store and queue, not its producer."""
    ensure_page(t, s.batch_mutex)
    t.run(t.s.copy-0x88, s.batch_mutex)
    assert word(t, s.batch_mutex)
    for pc in (PROPERTY[build].locks, 0x10100b44, 0x10101044):
        guest_call(t, pc)
    guest_call(t, 0x10100350, stop=0x1010035c)  # command event and free list
    guest_call(t, 0x10101d10)  # separate case series, using real defaults
    if key3_sources:
        for row, value in zip(key3_sources[1:], KEY3_SENTINELS):
            ensure_page(t, row['live'])
            t.put(row['live'], 'I', value)
        # A single hook for adjacent keys 3/4 avoids counting intersecting
        # hook windows twice (watch_writes allows up to 8-byte instructions).
        assert cells[2]+4 == cells[0]
        live_ranges = [(cells[2], 8), (cells[1], 4), *((cell, 4) for cell in cells[3:])]
    else:
        live_ranges = [(cell, 4) for cell in cells]
    assert word(t, QUEUE_POOL_LITERAL) == s.queue_pool
    keys, values = RAM+0x9a00, RAM+0x9b00
    free_head = word(t, QUEUE_FREE_LITERAL)+0x800
    routes = s.batch_call, s.chunk_call, BATCH_SET
    results = {}
    for name, key, value in cases:
        candidate = word(t, word(t, free_head))
        if name == 'full':
            # Saturate one native queue packet in a fresh isolated guest. Mark
            # the last valid pair to catch overwrite as well as over-capacity.
            tail = candidate+4*(QUEUE_CAPACITY-1)
            _, zi, length, _ = t.unpack(0x100340c0, '4I')
            assert zi <= candidate < candidate+QUEUE_COUNT+4 <= zi+length
            for address in (tail, tail+QUEUE_VALUES):
                ensure_page(t, address)
            t.put(candidate+QUEUE_COUNT, 'I', QUEUE_CAPACITY)
            t.put(tail, 'I', FULL_TAIL[0])
            t.put(tail+QUEUE_VALUES, 'I', FULL_TAIL[1])
        dispatch, queue, typed, scalar = [], [], [], []
        queue_stores = []
        expanded, getter_inputs, getter_values = [], [], []
        append = None
        flag = None

        def capture_queue(cpu, _access, address, width, value, _unused):
            # Include an executed store even if the new word equals the old.
            if append is not None:
                queue_stores.append([cpu.reg_read(PC), address, width, value])

        def read_pair(base, index):
            key_address = base+4*index
            return [word(t, key_address), word(t, key_address+QUEUE_VALUES)]

        def observe(cpu, pc, _width, _unused):
            nonlocal append, flag
            a, b, c, d = registers(cpu, R0, R1, R2, R3)
            if pc in routes or pc == s.batch_entry:
                assert 1 <= c <= 4
                if key3_sources:
                    dispatch.append(dict(pc=pc, keys=list(t.unpack(a, f'{c}I')),
                                         values=list(t.unpack(b, f'{c}I'))))
                    if pc == s.batch_entry:
                        flag = t.unpack(s.batch_mutex-0x10, 'B')[0]
                else:
                    assert c == 1
                    dispatch.append([pc, a, b, c, word(t, a), word(t, b),
                                     d if pc == BATCH_SET else None])
            elif pc == s.key3_expand:
                expanded.append([a, b])
            elif pc == s.key3_expand+0x24:
                getter_inputs.append(a)
            elif pc == s.key3_expand+0x28:
                getter_values.append(a)
            elif pc == TYPED_STORE and a in cells:
                typed.append([a, cpu.reg_read(R4)])
            elif pc == QUEUE_ENTRY:
                assert append is None and a == candidate
                n = word(t, a+QUEUE_COUNT)
                assert 0 <= n <= QUEUE_CAPACITY
                index = min(n, QUEUE_CAPACITY-1)
                append = dict(base=a, requested=[b, c], count_before=n,
                              index=index, pair_before=read_pair(a, index))
            elif pc == QUEUE_EXIT:
                assert append is not None
                base, index = append['base'], append['index']
                queue.append(dict(append, count_after=word(t, base+QUEUE_COUNT),
                                  pair_after=read_pair(base, index), stores=queue_stores.copy()))
                append = None
                queue_stores.clear()
            elif pc == 0x10100640:
                scalar.append(a)

        t.put(keys, 'I', key)
        t.put(values, 'I', value)
        before = [word(t, cell) for cell in cells]
        sites = (*routes, TYPED_STORE, QUEUE_ENTRY, QUEUE_EXIT, 0x10100640)
        if key3_sources:
            sites += (s.batch_entry, s.key3_expand, s.key3_expand+0x24, s.key3_expand+0x28)
        hooks = dict.fromkeys(sites, observe)
        mem_hook = t.cpu.hook_add(UC_HOOK_MEM_WRITE, capture_queue,
                                  begin=candidate, end=candidate+QUEUE_COUNT+3)
        try:
            with code_hooks(t, hooks), watch_writes(t, live_ranges) as writes:
                ret = guest_call(t, s.batch_entry, keys, values, 1)
        finally:
            t.cpu.hook_del(mem_hook)
        assert append is None
        result = dict(before=before, after=[word(t, cell) for cell in cells],
                      result=ret, dispatch=dispatch, queue=queue, typed=typed,
                      scalar=scalar, writes=list(writes))
        if key3_sources:
            result.update(flag=flag, expanded=expanded, getter_inputs=getter_inputs,
                          getter_values=getter_values)
        results[name] = result
    return results


def isolated_batch_probes(data, build, s, cells, cases, *, expand=False):
    """Keep synthetic state from controls out of every baseline case."""
    t = WaitTrace(data, BUILDS[build][1])
    initialise(t, REGISTRATION[build])
    with source_probe(t):
        flags = NativeFlags(t, WAIT[build])
        prepare_mutex_pool(t, flags, build, 16, RAM+0xc000)
        if not expand:
            return batch_probes(t, build, s, cells, cases)
        table, kinds = word(t, 0x10101f94), word(t, 0x10101be0)
        sources = []
        for key in (3, *KEY3_PAIRED):
            meta = table+28*(key >> 8)
            sequence = t.unpack(meta+12, 'H')[0]+(key & 255)
            kind, width, live, default = t.unpack(kinds+16*sequence, '4I')
            assert (kind, width) == (7, 4)
            sources.append(dict(key=key, live=live, default=default, value=word(t, default)))
        observations = batch_probes(t, build, s, cells+[row['live'] for row in sources],
                                    cases, key3_sources=sources)
        return dict(sources=sources, cases=observations)


def replay(data, build):
    t = WaitTrace(data, BUILDS[build][1])
    initialise(t, REGISTRATION[build])
    s, upper = SITES[build], UPPER[build]
    boot = boot_evidence(t, s)
    cells = [location['address'] for location in boot['keys']]
    with source_probe(t):
        controls = copy_controls(t, boot, s)
        rules = rule_probes(t, s, upper, build)
        flags = NativeFlags(t, WAIT[build])
        prepare_mutex_pool(t, flags, build, 16, RAM+0xc000)
        mirror = mirror_probes(t, s, boot)
        snapshot = snapshot_probes(t, build, s, upper, cells[1])
        batch = batch_probes(t, build, s, cells)
    batch.update(isolated_batch_probes(data, build, s, cells, (BATCH_FULL,)))
    key3 = isolated_batch_probes(data, build, s, cells, KEY3_CASES, expand=True)
    result = dict(build=build, sha256=BUILDS[build][0], load_base=BASE,
                  boot=boot, controls=controls, rules=rules, mirror=mirror,
                  snapshot=snapshot, batch=batch, key3=key3)
    # Normalize observer tuples for exact comparison with public JSON.
    result = json.loads(json.dumps(result))
    validate(result)
    return result


def validate(trace):
    build = trace['build']
    s = SITES[build]
    assert (trace['sha256'], trace['load_base']) == (BUILDS[build][0], BASE)
    boot = trace['boot']
    assert boot['selector_table'] == s.boot_table
    assert len(boot['lists']) == 3 and boot['lists'][1:] == [[], []]
    assert len(set(boot['lists'][0])) == 47 and {0, 0x16, 0x52}.isdisjoint(boot['lists'][0])
    assert [row['key'] for row in boot['keys']] == list(WORDS)
    for row in boot['keys']:
        assert row['group'] == row['key'] >> 8 and row['kind'] == 7
        assert row['copy_flag'] == 0 and row['importer'] == [0]*4
    cells = [loc['address'] for loc in boot['keys']]
    controls = trace['controls']
    assert set(controls) == {'boot_copy', 'reset_all', 'reset_persistent', 'check_group0', 'check_group16'}
    for label in ('boot_copy', 'reset_all'):
        assert controls[label]['values'] == [0, 0]
        assert [x[1] for x in controls[label]['writes']] == cells
        assert [x[2:] for x in controls[label]['writes']] == [[4, 0x5a, 0]]*2
    assert controls['reset_persistent'] == dict(values=[0x5a]*2, writes=[])
    for label in ('check_group0', 'check_group16'):
        assert controls[label] == dict(result=1, values=[0x5a]*2, writes=[])
    modes = TRIALS if build == 'C1.70' else KEY_CONTROLS
    assert set(trace['rules']) == set(modes)
    for name in modes:
        inputs, value = TRIALS[name]
        unchanged_ready = inputs[0] == 1 and inputs[2] == value
        assert trace['rules'][name] == ([] if unchanged_ready else
                                        [[0x168c, value], [0x161f, int(value != 0)]])
    mirror = trace['mirror']
    assert mirror['rows'] == 452 and mirror['key4'] == [4, 16, 2]
    written, ignored = mirror['observations']
    store, = written['stores']
    assert store[1:] == [RAM+0x9010, 2, 0, 0x1234]
    assert written == dict(key=4, after=0x5a5a1234, cells=[0, 0], stores=[store])
    assert ignored == dict(key=0x168c, after=0x5a5a0000, cells=[0, 0], stores=[])
    snap = trace['snapshot']
    # live_init, update store, readiness, resulting byte, helper output
    expected = {
        'base': (0, None, 1, 0, 0), 'copy_live': (1, None, 1, 1, 1),
        'notify_168c': (0, True, 1, 1, 1), 'notify_key4': (0, False, 1, 0, 0),
        'notify_neighbor': (0, False, 1, 0, 0), 'not_ready': (1, None, 0, 1, 0),
        'wrong_enum': (2, None, 1, 2, 0),
    }
    assert set(snap) == set(expected)
    field = 0xc296e4fd if build == 'C1.70' else 0xc296b83d
    for name, (live, update, ready, final, eligible) in expected.items():
        row = dict(live=live, init=[[s.live_snapshot+8, field, 1, 0xee, live]],
                   ready=ready, snapshot=final, eligible=eligible)
        if update is not None:
            row['update'] = [[s.event_store, field, 1, live, final]] if update else []
        assert snap[name] == row, (name, snap[name], row)
    validate_batch(trace['batch'], s, cells)
    validate_key3(trace['key3'], s, cells)


def expected_append(base, index, key, value):
    pair = [key, value]
    key_address = base+4*index
    return dict(base=base, requested=pair, count_before=index, count_after=index+1,
                index=index, pair_before=[0, 0], pair_after=pair,
                stores=[[0x1010100e, key_address, 4, key],
                        [0x10101018, key_address+QUEUE_VALUES, 4, value],
                        [0x10101020, base+QUEUE_COUNT, 4, index+1]])


def validate_batch(batch, s, cells):
    cases = (*BATCH_CASES, BATCH_FULL)
    assert set(batch) == {case[0] for case in cases}
    old = 0
    for slot, (name, key, value) in enumerate(cases):
        if name == 'full':
            old, slot = 0, 0  # an independent guest, not a fifth allocation
        new = value if key == 4 else old
        after = [new, 0]
        changed = old != new
        sites = ((s.batch_call, None), (s.chunk_call, None), (BATCH_SET, 1))
        dispatch = [[pc, s.batch_work+4, s.batch_work+0x7d4, 1, key, value, flag]
                    for pc, flag in sites]
        actual = batch[name]
        expected = dict(before=[old, 0], after=after, result=1, dispatch=dispatch,
                        queue=[], scalar=[],
                        typed=[[cells[0], new]] if changed else [],
                        writes=[[TYPED_STORE, cells[0], 4, old, new]] if changed else [])
        if changed:
            base = s.queue_pool+slot*QUEUE_STRIDE
            if name == 'full':
                observation = dict(base=base, requested=[key, value],
                                   count_before=QUEUE_CAPACITY, count_after=QUEUE_CAPACITY,
                                   index=QUEUE_CAPACITY-1, pair_before=list(FULL_TAIL),
                                   pair_after=list(FULL_TAIL), stores=[])
            else:
                # The fresh packet provides n=0 in each successful trial.
                observation = expected_append(base, 0, key, value)
            expected['queue'] = [observation]
        assert actual == expected, (name, actual, expected)
        old = new


def validate_key3(trace, s, cells):
    sources, cases = trace['sources'], trace['cases']
    assert [row['key'] for row in sources] == [3, *KEY3_PAIRED]
    assert [row['value'] for row in sources] == [0, 0, 0]
    assert sources[0]['live'] == cells[0]-4
    assert set(cases) == {case[0] for case in KEY3_CASES}
    live = cells+[row['live'] for row in sources]
    assert len(set(live)) == len(live)
    offsets = {key: i for i, key in enumerate((4, 0x168c, 3, *KEY3_PAIRED))}
    before = [0, 0, 0, *KEY3_SENTINELS]
    for slot, (name, key, value) in enumerate(KEY3_CASES):
        getters = list(KEY3_PAIRED) if value else []
        keys = [key, *getters, 4]
        values = [value, *([0]*len(getters)), int(value != 0)]
        dispatch = [dict(pc=s.batch_entry, keys=[key], values=[value])]
        dispatch += [dict(pc=pc, keys=keys, values=values)
                     for pc in (s.batch_call, s.chunk_call, BATCH_SET)]
        queue, typed, writes = [], [], []
        after = before.copy()
        for out_key, out_value in zip(keys, values):
            i = offsets[out_key]
            if before[i] == out_value:
                continue
            after[i] = out_value
            queue.append(expected_append(s.queue_pool+slot*QUEUE_STRIDE,
                                         len(queue), out_key, out_value))
            typed.append([live[i], out_value])
            writes.append([TYPED_STORE, live[i], 4, before[i], out_value])
        expected = dict(before=before, after=after, result=1, dispatch=dispatch, flag=0,
                        expanded=[[value, 1]], getter_inputs=getters,
                        getter_values=[0]*len(getters), queue=queue, typed=typed,
                        scalar=[], writes=writes)
        assert cases[name] == expected, (name, cases[name], expected)
        before = after


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    parser.add_argument('--check-trace', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    result = replay(load_master(args.master, args.build), args.build)
    if args.check_trace:
        if result != json.loads(TRACE.read_text())[args.build]:
            raise SystemExit('changed evidence; inspect the new trace, do not overwrite')
        print(f'{args.build} PASS: native key3 expansion, key4 append, import, rule and snapshot; no START')
    else:
        print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
