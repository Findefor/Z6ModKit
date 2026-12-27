"""Mode-10 profile provenance. Original ROM fragments on private CFG copies only."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

from unicorn import UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1, UC_ARM_REG_R2 as R2,
                               UC_ARM_REG_R4 as R4, UC_ARM_REG_R5 as R5, UC_ARM_REG_R6 as R6,
                               UC_ARM_REG_R8 as R8, UC_ARM_REG_R9 as R9, UC_ARM_REG_R11 as R11,
                               UC_ARM_REG_PC as PC)

from analyze_frame_producer import ARG, BASE, BUILDS, CFG, CTX, JOB, OBJ, STACK
from check_nikon_bank_index import (FLAGS, MIPU, OUTPUT, OUTPUT_OFFSETS, PAYLOAD, RGB,
                                    WINDOW, SITES as UPLOAD, expected_bank1_index)
import check_nikon_producer as prod
from check_nikon_producer import require
from check_nikon_routes import comparisons, observations
from check_nikon_rgb_route import HLG, RouteTrace, SITES_RGB
import check_nikon_reroute as archive
from compare_hdmi_card import SITES as SELECT
from trace_card_format import ensure_page
from trace_nikon_decision import SITES as DECISION, calls
from trace_profile_readers import DRIVER, SITES, SITES_READERS, reader_inputs


class Native(RouteTrace):
    def memory_helper(self, cpu, address, size, unused):
        # Keep the original ARM copy and Thumb clear, including the 64-byte block.
        pass


def pair(root, build):
    """Use one sealed guest only. Select the comparison, not a frame by address."""
    site = DECISION[build]
    h = sha256()

    def records():
        active = False
        with root.with_suffix('.log').open('rb') as stream:
            for line in stream:
                h.update(line)
                if line.startswith(b'Case: '):
                    active = line.decode().strip() == 'Case: '+build+' record'
                if active and line.startswith((b'DC36 ', b'CF36 ')):
                    yield line.decode()

    matches = []
    for group in calls(records(), site):
        before = group[0].snap
        after, = [r.snap for r in group if r.pc == site.compare]
        if (before.d[0x12] == (1 if build == 'C1.70' else 3)
                and before.candidate[0xac] == 1 and before.prior[0x46e] == 1):
            matches.append((before, after))
    key = '170C' if build == 'C1.70' else '162R'
    require(h.hexdigest() == archive.BOOTS[key][0], 'wrong decision guest')
    require(len(matches) == 1, 'ambiguous decision')
    before, after = matches[0]
    require(before.new == after.new == 0xc3c5d040 and before.candidate[0x46c:0x470] == bytes([1, 0, 0, 0])
            and before.candidate[0x50b:0x50e] == bytes.fromhex('8c8884')
            and after.candidate[0x46e] == int(build == 'C1.62'), 'wrong comparison')
    return before.candidate, after.candidate, before.prior


def prepare(t, build, snapshot, perturb=False, bank=False):
    """Isolate a phase-3 choice, then the narrow and wide readers of that choice."""
    c = t.cpu
    c.mem_write(CFG, snapshot)
    d = DECISION[build].dispatcher
    ensure_page(t, d)
    t.put(d+0x12, 'B', 3)
    t.run(SELECT[build].mode_selector, CFG)
    mode = c.reg_read(R0)
    t.run(SELECT[build].job_selector, mode)
    require(mode == 10 and c.reg_read(R0) == 9, 'not mode 10 / job 9')
    writes = []
    def record(cpu, kind, addr, size, value, unused):
        writes.append((cpu.reg_read(PC), addr, size, value))
    field = OBJ+0x280+0x7c+0xe
    hook = c.hook_add(UC_HOOK_MEM_WRITE, record, begin=field, end=field+2)
    reuse, _, narrow, _, cache, _, wide, args = reader_inputs(t, build, mode, None)
    c.hook_del(hook)
    first = SITES_READERS[build].triplet_written-0x16
    require(writes == [(first+10*k, cache+0xe+k, 1, v) for k, v in enumerate(narrow)],
            'unbound narrow stores')
    s, p = SITES_READERS[build], SITES[build]
    curve, serializer, profile_id, _ = SITES_RGB[build]
    t.run(p.profile_convert, CFG+0x4f0, wide+0x18, wide+0x26)
    t.run(p.second_record, stop=p.second_record+0x2e,
          regs=((R4, wide+0x76), (R5, CTX), (R8, 0), (R9, 1), (R11, 1)))
    enum, = t.unpack(wide+0x7a, 'B')
    require(reuse == t.unpack(wide+0x7e, 'B')[0] == 1
            and t.unpack(ARG+0xa57, 'B') == (enum,), 'different wide inputs')
    t.run(s.mode_switch+0xde, stop=s.mode_switch+0x10c, regs=((R4, CTX), (R5, OBJ), (R8, 0)))
    start = DRIVER[build].output_args
    t.run(start, stop=start+0x12, regs=((R2, STACK+0x38), (R4, JOB)))
    require(t.unpack(JOB+0xd4, 'I') == (CFG+0x1500,), 'wrong settings base')
    for i, off in enumerate((0x1c, 0x20, 0xc4, 0xc8, 0xec)):
        t.put(JOB+off, 'I', ARG+0x2000+0x200*i)
    if perturb:
        t.put(cache+0xe, '3B', 19, 21, 23)
    t.run(s.reuse, stop=s.reuse+0x38, regs=((R4, JOB), (R5, args)))
    normalized, = t.unpack(JOB+0x148, 'I')
    require(normalized == cache and cache != JOB+0x24, 'did not reuse narrow output')
    t.run(profile_id, t.unpack(wide+0x18, 'H')[0])
    t.put(JOB+0xf0, 'B', c.reg_read(R0))
    if bank:
        require(t.unpack(normalized+6, 'B') == (1,), 'wrong bank contrast')
        t.put(normalized+6, 'B', 0)
    t.call(curve, JOB)
    for k in (0x1508, 0x1552):
        t.put(CFG+k, 'B', 0xa5)
    writes.clear()
    hook = c.hook_add(UC_HOOK_MEM_WRITE, record, begin=CFG+0x1508, end=CFG+0x1552)
    t.run(serializer, JOB, stop=serializer+0x1f0)
    c.hook_del(hook)
    require([(pc, a, n) for pc, a, n, _ in writes if a in (CFG+0x1508, CFG+0x1552)] ==
            [(serializer+0x3e, CFG+0x1508, 1), (serializer+0x156, CFG+0x1552, 1)],
            'different serializer stores')
    index, = t.unpack(CFG+0x1552, 'B')
    require(t.unpack(CFG+0x1508, 'B') == (enum,) and t.unpack(JOB+0x604, 'B') == (index,)
            and index != 0xa5, 'serialization')
    return dict(converted=t.unpack(wide+0x1c, '3B'), narrow=narrow,
                selected=t.unpack(normalized+0xe, '3B'), serialized=(enum, index),
                control=t.unpack(normalized+6, '2B'))


def override_block(image, build, enum):
    if not enum:
        return bytes(64)
    require(enum in (1, 2), 'unexpected override')
    offset = unpack_from('<I', image, SITES_RGB[build][-1]+0x122-BASE)[0]-BASE+64*(enum-1)
    return image[offset:offset+64]


def refresh(t, build, image, arm):
    """Use the original setup or post-setup transition, not a supplied RGB flag."""
    c = t.cpu
    i = int(build == 'C1.62')
    delta = 0x13c*i
    for literal, pages in ((0x102647d8-delta, 1), (0x10275ae0-delta, 1), (0x10275aec-delta, 5),
                           (0x10275af0-delta, 2), ((0x1038dda4, 0x1038d090)[i], 1)):
        base, = t.unpack(literal, 'I')
        for n in range(pages):
            ensure_page(t, base+4096*n)
    handler, = t.unpack(0x102647d8-delta, 'I')
    context = t.unpack(0x10275aec-delta, 'I')[0]+0x20
    t.put(handler+7, '3B', 0, 1, 0)
    t.run(0x1026464a-delta)
    require(t.unpack(handler+7, '3B') == (1, 0, 0), 'setup gate')
    if not arm:
        t.run(0x10266004-delta, stop=0x10266014-delta)
        require(t.unpack(handler+7, '3B') == (0, 1, 0), 'post-setup gate')
    work = OUTPUT-0x21c
    t.put(work+0xc, 'I', CTX)
    t.put(CTX+0x270, 'I', 1)
    t.put(CTX, 'I', 1 if arm else 8)
    t.put(CTX+0x64, 'I', 1)
    block = context+0x3da0
    c.mem_write(block, b'\xa5'*64)
    c.mem_write(OUTPUT+FLAGS, b'\xa5'*6)
    for k in OUTPUT_OFFSETS:
        c.mem_write(OUTPUT+k, b'\xa5'*WINDOW)
    events = []
    def observe(cpu, kind, addr, size, value, unused):
        events.append((cpu.reg_read(PC), addr, size))
    hook = c.hook_add(UC_HOOK_MEM_WRITE, observe, begin=block, end=block+63)
    clears = []
    def flag_store(cpu, kind, addr, size, value, unused):
        if value == 0:
            clears.append((cpu.reg_read(PC), addr, size))
    zero_hook = c.hook_add(UC_HOOK_MEM_WRITE, flag_store, begin=OUTPUT+FLAGS, end=OUTPUT+FLAGS+5)
    t.call(0x102686b6-delta, work, SITES_RGB[build][-1]+0xf4)
    c.hook_del(hook)
    c.hook_del(zero_hook)
    require(clears == [(SITES_RGB[build][-1]+0xc2, OUTPUT+FLAGS+j, 1) for j in range(6)],
            'stale RGB flags')
    require(t.unpack(context+0x18, 'I') == (OUTPUT,) and t.unpack(context+0x28, 'I') == (CFG+0x1500,)
            and t.unpack(context+0x14, 'B') == (int(arm),), 'different frame binding')
    require([a+j for _, a, size in events for j in range(size)] == list(range(block, block+64)),
            'partial clear or copy')
    enum, = t.unpack(CFG+0x1508, 'B')
    index, = t.unpack(CFG+0x1552, 'B')
    _, store, ordinary, log, _ = UPLOAD[build]
    pointer, = t.unpack(context+0x3dc4, 'I')
    require(pointer == (0, log, HLG[build])[enum], 'different RGB pointer')
    require(c.mem_read(block, 64) == override_block(image, build, enum), 'wrong block contents')
    refs = []
    for j, off in enumerate(OUTPUT_OFFSETS):
        addr = pointer+PAYLOAD*j if enum else ordinary+PAYLOAD*expected_bank1_index(index)*(j%2)
        ref = image[addr-BASE:addr-BASE+PAYLOAD]+bytes(2)
        require(c.mem_read(OUTPUT+off, WINDOW) == (ref if arm else b'\xa5'*WINDOW), 'CPU0 window')
        refs.append(ref)
    require(t.unpack(OUTPUT+FLAGS, '6B') == (int(arm),)*6, 'RGB flags')
    # CPU0 attach. Bind the six pointers in a supplied worker-local request.
    worker = ARG+0x1500
    start = DRIVER[build].attach_record
    t.run(start, stop=start+0x26, regs=((R1, work), (R4, worker)))
    out, = t.unpack(worker+0x360, 'I')
    require(out == OUTPUT, 'wrong request binding')
    t.put(worker+28+0x5c, 'I', worker+0x634)
    start = 0x102c0872-i*0x3b4
    t.run(start, stop=start+0x9c, regs=((R0, out+0x3000), (R4, out), (R5, worker+28), (R6, 0)))
    source, = t.unpack(worker+28+0x5c, 'I')
    require(source == (worker+0x634 if arm else 0), 'unexpected table request')
    if arm:
        require(t.unpack(source, '6I') == tuple(out+k for k in OUTPUT_OFFSETS), 'different source list')
    # CPU1 callback, including the null-list return or the actual chooser/store loop.
    c.mem_map(MIPU, 0x6000)
    events_mmio = []
    def upload(cpu, kind, addr, size, value, unused):
        events_mmio.append((cpu.reg_read(PC), addr, size))
    c.hook_add(UC_HOOK_MEM_WRITE, upload, begin=MIPU, end=MIPU+0x5fff)
    t.put(CTX+4, 'B', 0)
    c.reg_write(R4, CTX)
    c.reg_write(R5, worker+28)
    t.call(0x102e77bc-i*0x30c, 0, 0x102e77c4-i*0x30c)
    require(events_mmio == ([(store, MIPU+k+j, 4) for k in RGB for j in range(0, WINDOW, 4)]
                            if arm else []), 'unexpected upload sequence')
    if arm:
        require(all(c.mem_read(MIPU+k, WINDOW) == ref for k, ref in zip(RGB, refs)), 'CPU1 windows')
    return dict(pointer=hex(pointer), writer=sorted({hex(pc) for pc, _, _ in events}),
                stores=len(events_mmio), windows=[sha256(r).hexdigest() for r in refs] if arm else [])


def shadow(t, build):
    """Trace the distinct 128-byte settings shadow and the skip path on a later frame."""
    delta = 0x13c if build == 'C1.62' else 0
    handler, = t.unpack(0x102647d8-delta, 'I')
    cache, = t.unpack(0x10268748-delta, 'I')
    for literal in (0x10269078, 0x1026907c):
        base, = t.unpack(literal-delta, 'I')
        for k in (-16, 0, 0x500):
            ensure_page(t, base+k)
    ensure_page(t, handler)
    c = t.cpu
    record = bytes(c.mem_read(CFG+0x1500, 128))
    c.mem_write(cache, b'\xa5'*128)
    t.run(0x10268e88-delta, stop=0x10268f20-delta, regs=((R5, CTX),))
    require(c.mem_read(cache, 128) == record, 'different shadow output')
    work = OUTPUT-0x21c
    t.put(CTX+0x270, 'I', 1)
    t.put(work+0xc, 'I', CTX)
    t.put(handler+0x14, 'I', 1)
    c.mem_write(CFG+0x1500, b'\xa5'*128)
    t.run(0x10268248-delta, stop=0x102683bc-delta, regs=((R4, CTX), (R5, work)))
    require(c.mem_read(CFG+0x1500, 128) == b'\xa5'*128, 'normal branch consumed shadow')
    t.put(work+0x74, 'B', 1)
    t.run(0x10268248-delta, stop=0x10268382-delta, regs=((R4, CTX), (R5, work)))
    require(c.mem_read(CFG+0x1500, 128) == record, 'shadow not restored')
    t.put(handler+7, 'B', 1)
    c.mem_write(OUTPUT+FLAGS, b'\xa5'*6)
    t.run(0x102686b6-delta, work)
    require(c.mem_read(OUTPUT+FLAGS, 6) == b'\xa5'*6, 'skipped update changed RGB flags')
    t.put(work+0x74, 'B', 0)
    t.put(handler+0x14, 'I', 0)
    return hex(cache)


def isolate(image, build, root, vic):
    before, after, prior = pair(root, build)
    # Phase 3 is supplied for all arms. On 162R the restored CFG is unedited.
    old = prior[:0xac]+b'\x01'+prior[0xad:] if build == 'C1.70' else after
    require(old[0xac] == old[0x46e] == old[0x2ce5] == 1, 'not a retained log candidate')
    variants = dict(ordinary=before, wide=vic or before[:0xac]+b'\x05'+before[0xad:],
                    inherited=old, held=old, cache=before, bank=before,
                    gate=old[:0x2ce5]+bytes(1)+old[0x2ce6:],
                    mixed=before[:0x46e]+b'\x01'+before[0x46f:],
                    other=old[:0x46e]+bytes([0, 1])+old[0x470:])
    result = {}
    for key, snapshot in variants.items():
        t = Native(image, BUILDS[build][1])
        fields = prepare(t, build, snapshot, perturb=key == 'cache', bank=key == 'bank')
        if key in ('ordinary', 'inherited'):
            fields['shadow'] = shadow(t, build)
        tables = refresh(t, build, image, key != 'held')
        override = key in ('inherited', 'held', 'mixed')
        standard = key in ('ordinary', 'wide', 'cache', 'mixed', 'bank')
        triple = (24, 28, 24) if standard else (12, 20, 20)
        require(fields['converted'] == ((140, 136, 132) if standard else (128,)*3)
                and fields['narrow'] == triple
                and fields['selected'] == ((19, 21, 23) if key == 'cache' else triple)
                and fields['serialized'] == (2 if key == 'other' else int(override), int(key == 'bank')),
                'different mode 10 result: '+key)
        result[key] = dict(cfg=sha256(snapshot).hexdigest(), **fields, **tables)
    require(result['inherited']['windows'] == result['mixed']['windows']
            and result['gate']['windows'] == result['ordinary']['windows']
            and result['ordinary']['windows'][::2] == result['bank']['windows'][::2]
            and result['ordinary']['windows'][1::2] != result['bank']['windows'][1::2]
            and len({tuple(v['windows']) for v in result.values()}) == 5, 'override control')
    return result


def mode_interval(rows):
    """Stop at the end of this recording, not the next preview using the same RAM."""
    start = prod.one(rows, 'accepted')['t']
    end = next((r['t'] for r in rows if r['tag'] == 'finished' and r['t'] > start), 48_000_000_000)
    first, = [r for r in prod.pick(rows, 'refresh') if r['t'] < end and r['frame34'][1:3] == [1, 10]]
    scope = [r for r in rows if first['t'] <= r['t'] < end]
    return scope, start, end


def refresh_order(scope, build, mode=10):
    """A skipped refresh has no RGB init; keep frame order even on reused work areas."""
    frames, used, pending = [], [], None
    for row in scope:
        if row['tag'] == 'refresh':
            frame = row['frame34']
            require(frame[1:3] == [len(frames)+1, mode] and row['cpu'] == 0, 'not a single running instance')
            frames.append(row)
            pending = row
        if row['tag'] == 'rgb_init':
            require(pending and row['cpu'] == 0 and pending['t'] < row['t']
                    and row['regs'][3] == pending['regs'][0]+0x3c28
                    and row['regs'][12] == pending['regs'][0]+0x21c
                    and row['regs'][14] == (0x102d4921 if build == 'C1.70' else 0x102d456d),
                    'foreign or repeated RGB init')
            used.append(pending['frame34'][1])
            pending = None
    require(used and used[0] == 1, 'no F1 initialization')
    return frames, used


def check_tables(scope, build, image):
    i = int(build == 'C1.62')
    regular = prod.table_calls(scope, (0xc2379568, 0xc23768e8)[i], i, 1)
    starts, calls = prod.pick(scope, 'rgb_init'), prod.pick(scope, 'tables34')
    require(len(starts) == len(calls) and all(
        start['t'] < call['t'] and (n+1 == len(starts) or call['t'] < starts[n+1]['t'])
        for n, (start, call) in enumerate(zip(starts, calls))), 'unmatched CPU1 work')
    first = calls[0]
    prod.source_link(scope[0], starts[0], first, i, 10)
    base = UPLOAD[build][2]-BASE
    offsets = [base+PAYLOAD*(k % 2) for k in range(6)]
    require(first['planes34'] == [sha256(image[k:k+PAYLOAD]).hexdigest() for k in offsets],
            'not six matching CPU1 sources')
    return regular


def entry_conversions(lines, rows, first, build):
    """The earlier C check used only the last conversion per CFG."""
    previous = max(r['t'] for r in prod.pick(rows, 'refresh') if r['t'] < first['t'])
    cfg = first['frame34'][6]
    expected = [cfg+0x4f0, 1, archive.fidelity.cold.PRESETS[build]['STANDARD'], 0x84888c]
    bounds, pending, t = [], False, 0
    for line in lines:
        if line.startswith('TP '):
            stamp = int(line.split()[1])
            if pending:
                bounds.append((t, stamp))
                pending = False
            t = stamp
            if t >= first['t']:
                break
        elif t > previous and line.startswith('LT profile 0 %x ' % (cfg+0x4f0)):
            require(not pending and [int(x, 16) for x in line.split()[3:]] == expected,
                    'different F1 conversion')
            pending = True
    require(len(bounds) == 2, 'missing earlier conversion')
    return bounds


def legacy(root, build, image, vic=False):
    """No branch observations in the older guests. Recompute only what they sampled."""
    name = '170V32' if vic else ('170C' if build == 'C1.70' else '162C')
    candidate = None
    if vic:
        _, lines, rows, _ = observations(root, name)
        rows = [r for r in rows if r['t'] >= 31_500_000_000]
        candidate, = [g[0].snap.candidate for _, g in comparisons(lines, build)
                      if g[0].snap.d[3] == 21 and g[0].snap.candidate[0x46c] == 1]
        require(candidate[0xac] == 5, 'not the wide mode-10 entry')
    else:
        lines, _, rows = archive.capture(root, build, archive.BOOTS[name][0])
        archive.profiles(lines, rows, build)
    scope, start, end = mode_interval(rows)
    frames, used = refresh_order(scope, build)
    require(all(r['frame34'][7:] == [5 if vic and n == 0 else 1, 1, 1]
                for n, r in enumerate(frames)), 'wrong tone or entry')
    loads = [e for e in prod.windows(lines, build, image) if 31_500_000_000 <= e[0] < end]
    require([e[2] for e in loads] == (['nlog', 'off', 'off'] if name == '162C' else ['nlog', 'off'])
            and scope[0]['t'] < loads[-1][0] < loads[-1][1] < frames[1]['t'], 'different F1')
    report = dict(arm=name, start=start, end=end, refresh=len(frames), init=len(used),
                  skipped=sorted(set(range(1, len(frames)+1))-set(used)), uploads=loads,
                  first=scope[0]['t'], next=frames[used[1]-1]['t'])
    if build == 'C1.70':
        report['regular'] = check_tables(scope, build, image)
    if not vic:
        report['conversions'] = entry_conversions(lines, rows, scope[0], build)
        jobs, writes, reads, _ = archive.fidelity.traffic(lines, False, long_session=True, unbound=[])
        _, narrow, _ = prod.frames(root, lines, build, image, 'nlog', traffic=(jobs, writes))
        require(all(unpack_from('<2H', (root/f"regs-{j['raw']}.bin").read_bytes(), 0xbac) == (256, 0)
                    for j in narrow), 'different gain weights')
        consumed = [r['generation'] for r in reads.values() if start < r['time'] < end][:2]
        require(consumed == list(archive.BOOTS[name][-2:]), 'different reads')
        report.update(narrow=len(narrow), consumed=consumed,
                      raw={j['raw']: j['hashes'][0] for j in narrow if j['raw'] in consumed})
        require(len(report['raw']) == len(set(report['raw'].values())) == 2,
                'missing or repeated RAW')
    return report, candidate


# Passive samples are evidence of these boots only. The older C archives
# have no MC40 rows, and do not inherit an observed branch from another boot.
SEALED = {
    '162L': 'd78ba37fc5f7729b43c8f099bada118e4683e6e00e442ae949c39bc0ae8b3b14',
    '162U': 'e34558214bcc9c5328af89fb4deb3e89d41fe7d122fcfb0e9b345810d4203095',
    '170V': '71217ac1a16226be7c82f74a903c34471ac1956cbce13c047424ec29937b19a3',
    '170T': '1a383af76e15f27744d89e3199fff48521271e916d64bafba3ae0d013477ef7f',
}


def cold_rows(root, build):
    from check_nikon_decision_graph import witness
    i = int(build == 'C1.62')
    site = dict(factory=0x103217f2-0x974*i, refresh=0x102686b6-0x13c*i,
                job=0x102d4bdc-0x3b4*i, rgb=0x103628b4-0xad8*i)
    branch = {site['rgb']-12: 'clear', site['rgb']-4: 'copy', 0x10266012-0x13c*i: 'disarm'}
    codes = tuple(('%s %x ' % (tag, pc)).encode() for pc in [*site.values(), *branch, 0x102e7f2e]
                  for tag in ('DC36', 'DH36'))
    h, lines = sha256(), []
    keep = (b'Case: ', b'TP ', b'RGB33 ', b'LT profile 0 ', b'MC40 ', b'{"arm"', *codes)
    with (root/'points.log').open('rb') as stream:
        for line in stream:
            h.update(line)
            require(b' fault ' not in line[:28] and b'VTIME-ERROR' not in line, 'observer failure')
            if line.startswith(keep):
                lines.append(line.decode().strip())
    name = root.name
    require(h.hexdigest() == SEALED.get(name), 'foreign MC40 log')
    cfg = json.loads((root/'fixture.json').read_text())
    require(json.loads(lines[-1]) == cfg and cfg['build'] == build and cfg['master'] == BUILDS[build][0]
            and cfg['case'] == 'record', 'unrelated MC40 fixture')
    lines = lines[lines.index('Case: '+build+' record'):]
    trace = []
    for path in ('ddc.jsonl', 'events.jsonl'):
        data = (root/path).read_bytes()
        require(sha256(data).hexdigest() == cfg['final'][path], 'foreign MC40 ledger')
        trace.append(list(map(json.loads, data.splitlines())))
    rows = prod.life.bind(lines, trace[0], cfg['sites'], cfg['cells'], [r for r in trace[1] if r[0] == 'key4'])
    # A passive PC sample is bracketed by the neighboring TP records;
    # neither bound is a fabricated guest clock at that instruction.
    samples, stamp, waiting = [], 0, []
    for n, line in enumerate(lines):
        if line.startswith('TP '):
            stamp = int(line.split()[1])
            for event in waiting:
                event['upper'] = stamp
            waiting.clear()
        elif line.startswith('LT profile 0 '):
            samples.append(('profile', stamp, None, [int(x, 16) for x in line.split()[3:]], None))
        elif line.startswith('MC40 '):
            event = witness(lines, n-2)
            tag, *values, payload = line.split()[1:]
            require(event['pc'] == site[tag], 'unbound MC40 '+tag)
            if event['cpu'] == 0:
                waiting.append(event)
                samples.append((tag, stamp, event, [int(x, 16) for x in values], bytes.fromhex(payload)))
        elif line.startswith('DC36 102e7f2e 1 '):
            event = witness(lines, n)
            waiting.append(event)
            samples.append(('cpu1', stamp, event, None, None))
        elif line.startswith('DC36 ') and int(line.split()[1], 16) in branch:
            event = witness(lines, n)
            if event['cpu'] == 0:
                samples.append((branch[event['pc']], stamp, event, None, None))
    return lines, [r for r in rows if r['t'] >= 31_500_000_000], samples


def check_rgb(build, image, mode, frame, init, call, after):
    """The actual call, destination, RAM readback and this invocation's work must agree."""
    tag, t, event, _, _ = call
    _, t2, end, data, payload = after
    ctx, settings, selector, index, state, out, pointer = data
    log = int(mode == 21)
    args = event['regs']
    base = unpack_from('<I', image, SITES_RGB[build][-1]+0x122-BASE)[0]
    require(init['t'] <= t <= t2 and event['cpu'] == end['cpu'] == 0
            and event['regs'][4] == end['regs'][4] == ctx == init['regs'][0]
            and args[0] == ctx+0x3da0 and end['regs'][0] == ctx+0x3de0
            and settings == frame['frame34'][6]+0x1500 and out == frame['regs'][0]+0x21c
            and (selector, index) == (log, 0) and state & 255 == int(frame['frame34'][1] == 1)
            and pointer == (UPLOAD[build][3] if log else 0)
            and end['regs'][14] == SITES_RGB[build][-1]+(0xb3 if log else 0xab)
            and payload == override_block(image, build, log), 'unbound clear/copy readback')
    require((tag == 'copy' and args[1:3] == [base, 64]) if log else
            (tag == 'clear' and args[1] == 64), 'different descriptor call')


def check_cache(mode, cfg, job, profile, source):
    task, selected, wide, reuse, settings, cache = job
    if mode == 29:
        require(task and wide and selected == task+0x24 and not reuse and not cache
                and settings == cfg+0x1500 and len(profile) == 20
                and profile[6] == 2 and profile[14:17] == bytes([24, 20, 24])
                and source[27:30] == bytes([140, 136, 132]), 'not the fresh record')
        return
    log = mode == 21
    require(task and wide and selected == cache and cache and cache != task+0x24
            and reuse == 1 and settings == cfg+0x1500
            and len(profile) == 20 and profile[6] == (3 if log else 1)
            and profile[14:17] == (bytes([12, 20, 20]) if log else bytes([24, 28, 24]))
            and len(source) == 32 and source.startswith(b'STANDARD')
            and source[27:30] == (bytes([128]*3) if log else bytes([140, 136, 132])),
            'different cached profile')


def measure(scope, samples, build, image, mode):
    """Match each factory / conversion / job to one callback, with separate initialization."""
    frames, used = refresh_order(scope, build, mode)
    count = len(frames)
    init = dict(zip(used, prod.pick(scope, 'rgb_init')))
    armed, pending, selected, matched = True, {}, [], []
    layer = []
    i = int(build == 'C1.62')
    log = mode == 21
    preset = (0x119ee338, 0x119d59e8)[i] if log else archive.fidelity.cold.PRESETS[build]['STANDARD']
    for item in samples:
        tag, stamp, event, data, payload = item
        if tag == 'factory':
            pending[data[3]] = (item, [], [])
        elif tag == 'profile' and data[0]-0x4f0 in pending:
            pending[data[0]-0x4f0][1].append(item)
        elif tag == 'job' and data[4]-0x1500 in pending:
            pending[data[4]-0x1500][2].append(item)
        if stamp < scope[0]['t']:
            continue
        if stamp >= scope[-1]['t'] and len(matched) == len(used):
            break
        if tag == 'disarm':
            require(armed and event['regs'][4] == (0xc18647bc, 0xc1864344)[i]
                    and event['regs'][0] == 0, 'wrong clear of setup latch')
            armed = False
            last_armed = len(selected)
        elif tag == 'refresh':
            n = len(selected)+1
            require(n <= count and data[3] in pending, 'missing factory')
            r = frames[n-1]
            frame, idx, kind, cfg, lane, word, enum, bank, flags, active, block, phase = data
            fact, conversions, jobs = pending.pop(cfg)
            expected = [cfg+0x4f0, 1, preset, 0x808080 if log else 0x84888c]
            require((idx, kind, stamp) == (n, mode, r['t']) and event['regs'] == r['regs'][:15]
                    and r['frame34'][:3] == [frame, n, mode] and r['frame34'][6:9] == [cfg, lane, word]
                    and event['phase'] == (phase >> 16 & 255)
                    and (n == 1 or lane == (5 if log else 1))
                    and fact[3][6:8] == [0, 0] and data[:6] == fact[3][:6] and fact[4] == payload
                    and fact[2]['regs'][4:9:2] == [frame, cfg, mode]
                    and word == (0x10000 if log else 1) and (enum, bank) == (int(log), 0)
                    and (active, block) == (1, 0) and flags & 255 == int(armed)
                    and [c[3] for c in conversions] == [expected]*(int(mode != 29)+int(n in init))
                    and len(jobs) == int(n in init), 'different generation or profile F'+str(n))
            selected.append(dict(frame=n, cfg=hex(cfg), lane=lane, factory_lower=fact[1],
                                 factory_upper=fact[2]['upper'],
                                 phase=phase >> 16 & 255, before=fact[3][6:8], settings=data[6:8],
                                 first_conversion_lower=conversions[0][1] if conversions else None, refresh=stamp))
            if jobs:
                _, when, w, job, cache = jobs[0]
                check_cache(mode, cfg, job, cache, payload)
                require(job[0] == w['regs'][4] and (mode == 29 or job[1] == r['regs'][0]+0x7c)
                        and conversions[-1][1] <= when <= stamp, 'wrong work cache')
                selected[-1].update(job_lower=when, job_upper=w['upper'], selected=hex(job[1]))
        elif tag in ('copy', 'clear'):
            layer.append(item)
        elif tag == 'rgb':
            n = len(selected)
            require(n in init and len(layer) == 1, 'missing descriptor call')
            check_rgb(build, image, mode, frames[n-1], init[n], layer.pop(), item)
            matched.append(n)
            selected[-1].update(init=init[n]['t'], branch_lower=stamp, branch_upper=event['upper'])
    require(len(used) >= 2 and not armed and not layer and len(selected) == count
            and matched == used, 'missing refresh')
    return dict(refresh=count, init=len(used), last_armed=last_armed,
                first=selected[0], next=selected[used[1]-1], last=selected[used[-1]-1])


def cpu1(samples, scope, end, load):
    """C1.62 has the CPU1 PC tap, not GDB's separate six RAM digests."""
    starts = prod.pick(scope, 'rgb_init')
    calls = [(t, e) for tag, t, e, _, _ in samples if tag == 'cpu1' and scope[0]['t'] <= t < end]
    require(len(calls) == len(starts) >= 2, 'unmatched CPU1 calls')
    for n, (t, event) in enumerate(calls):
        r = event['regs']
        require(starts[n]['t'] <= t <= event['upper'] <= (starts[n+1]['t'] if n+1 < len(starts) else end)
                and r[5] == 0xc23768e8+28 and r[1] == (0 if n else 0xc23768e8+0x634)
                and r[14] == 0x102e74b9, 'wrong CPU1 table invocation')
    require(calls[0][0] <= load[0] < load[1] < starts[1]['t'], 'not the F1 list')
    return len(calls)-1


def pending_ten(samples, start, end):
    """The same frame/CFG pair gets reused. The earlier factory is not a callback."""
    k, = [k for k, item in enumerate(samples) if item[0] == 'factory' and item[3][2] == 10]
    _, t, event, f, payload = samples[k]
    require(start < t <= event['upper'] < end and event['phase'] == 3 and
            event['regs'][4:9:2] == [f[0], f[3], 10] and f[1:3] == [1, 10]
            and f[4:8] == [1, 0x10000, 0, 0] and payload[27:30] == bytes([128]*3),
            'not the unconverted candidate')
    next_item = next(v for v in samples[k+1:] if v[0] in ('factory', 'profile', 'refresh', 'job', 'rgb'))
    tag, t2, _, changed, record = next_item
    require(tag == 'factory' and t2 > end and changed[:4] == [f[0], 1, 29, f[3]]
            and changed[5] == 1 and record[27:30] == bytes([140, 136, 132])
            and not any(v[0] == 'refresh' and v[3][2] == 10 for v in samples), 'unexpected mode 10 work')
    return dict(frame=hex(f[0]), cfg=hex(f[3]), factory_lower=t, factory_upper=event['upper'],
                reused_lower=t2)


def cold(root, build, image):
    lines, rows, samples = cold_rows(root, build)
    start = prod.one(rows, 'accepted')['t']
    end = next((r['t'] for r in rows if r['tag'] == 'finished' and r['t'] > start), 48_000_000_000)
    job = prod.pick(rows, 'refresh')
    previous, = [r for r in job if r['frame34'][1:3] == [1, 21] and r['t'] < start]
    change = next((r['t'] for r in job if r['t'] > previous['t'] and r['frame34'][2] != 21), end)
    old = [r for r in rows if previous['t'] <= r['t'] < min(change, end)]
    result = dict(arm=root.name, start=start, end=end, previous=measure(old, samples, build, image, 21))
    uploads = prod.windows(lines, build, image)
    result['uploads'] = [v for v in uploads if 31_500_000_000 <= v[0] < end]
    require(result['previous']['first']['lane'] == 5 and result['uploads'][0][2] == 'nlog'
            and result['previous']['first']['init'] < result['uploads'][0][0] <
            result['previous']['next']['init'], 'wrong log upload')
    if build == 'C1.62':
        # The first dozen frames include F1, the skip interval and a later
        # initialization. Do not mix in the teardown or the next 29.
        first = next(r for r in job if r['t'] > previous['t'] and r['frame34'][1:3] == [1, 29])
        stop = next(r['t'] for r in job if r['t'] > first['t'] and r['frame34'][1] == 13)
        preview = [r for r in rows if first['t'] <= r['t'] < stop]
        middle = measure(preview, samples, build, image, 29)
        loading = next(u for u in uploads if u[0] > first['t'])
        require(middle['first']['init'] < loading[0] < middle['next']['init']
                and loading[2] == 'off', 'wrong mode 29 upload')
        result.update(preview=middle, preview_load=loading)
    if root.name == '162L':
        result['candidate'] = pending_ten(samples, start, end)
        require(change >= end and [v[2] for v in result['uploads']] == ['nlog'], 'different L interval')
    else:
        scope, _, _ = mode_interval(rows)
        report = measure(scope, samples, build, image, 10)
        if build == 'C1.70':
            report['regular'] = check_tables(scope, build, image)
        else:
            report['regular'] = cpu1(samples, scope, end, result['uploads'][-1])
        require(report['first']['lane'] == (5 if root.name == '170V' else 1)
                and [v[2] for v in result['uploads']] == ['nlog']+['off']*(2 if root.name == '162U' else 1)
                and report['first']['init'] < result['uploads'][-1][0] < report['next']['init']
                and (report['first']['phase'], report['next']['phase']) == (2, 3),
                'wrong F1 upload')
        result['mode10'] = report
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    parser.add_argument('control', type=Path, help='170C or 162C, or named MC40 directory with --cold')
    parser.add_argument('contrast', nargs='?', type=Path, help='Stage 39 directory with 170V32, or Stage 37 162R')
    parser.add_argument('--cold', action='store_true', help='check a sealed MC40 boot only')
    args = parser.parse_args()
    require(__debug__, 'run without -O')
    b = args.build
    image = args.master.read_bytes()
    require(sha256(image).hexdigest() == BUILDS[b][0], 'unknown EG master')
    if args.cold:
        require(args.contrast is None, 'no second input for a cold boot')
        print(json.dumps(cold(args.control, b, image), sort_keys=True))
        return
    require(args.contrast, 'missing decision contrast')
    old, _ = legacy(args.control, b, image)
    result = dict(build=b, master=BUILDS[b][0], control=old)
    vic = None
    if b == 'C1.70':
        result['wide'], vic = legacy(args.contrast, b, image, vic=True)
    result['isolated'] = isolate(image, b, args.control if vic else args.contrast, vic)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
