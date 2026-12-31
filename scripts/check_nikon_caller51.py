"""Join the original W8 window caller to the sealed 21/9 preview.

The value FIFO replaces the tail copy, not the Nikon window builder.
The selected row provides Y only. Neither address helpers nor the span
slice are assumed to run merely because they accept the same descriptor.
"""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from struct import unpack_from

import check_nikon_movie49_epochs as epochs
import check_nikon_producer50 as producer
import check_nikon_source50 as source
from fw_inspect import BASE, Cs, CS_ARCH_ARM, CS_MODE_THUMB, Firmware


PINS = {
    'C1.70': ('89d7000a158a539e2acd16b6ad2fab15e917ea55932ad8500aef88fda5bbd671', 75),
    'C1.62': ('915007a8e0f65b08a198f6c5638a10f37a8ef913d1bcc4851bb6fb38c3cb56f9', 74),
}
SITES = {
    # Wrapper, builder, origin Y/C, span entry, packer, size stores.
    'C1.70': (0x102bf6f4, 0x102b8648, 0x103a5668, 0x103a568c, 0x1026a122,
              0x103c014a, 0x1026a7ba, 0x1026a804),
    'C1.62': (0x102bf340, 0x102b8294, 0x103a493c, 0x103a4960, 0x10269fe6,
              0x103bf3ae, 0x1026a67e, 0x1026a6c8),
}
GAP = producer.GAP
WINDOW = (0x09010001, 0x15500, 0, 0, 3024, 3024, 0, 0, 0x046a07de, 0, GAP, 0, 0)
require = producer.require


def static(build, image):
    request, _, dims = producer.stock(build, image)
    _, _, second = producer.BUILDS[build][:3]
    wrapper, builder, y, c, span, packer, *_ = SITES[build]
    _, job, shadow, _, _, _, cb, _ = epochs.SITES[build]
    fw = Firmware.__new__(Firmware)
    fw.data = image
    fw.cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

    def ins(pc, mnemonic, operands):
        op = next(fw.instructions(pc, 4))
        require((op.mnemonic, op.op_str) == (mnemonic, operands), hex(pc))

    def branch(pc, target, opcode='bl'):
        ins(pc, opcode, '#' + hex(target))

    nodes, = fw.words(second + 0x41c, 1)
    window = nodes - 0x960
    ins(second + 8, 'add.w', 'r5, r0, #0x30')
    ins(second + 0x40, 'mov', 'r0, r5')
    ins(second + 0x4a, 'sub.w', 'r1, r2, #0x960')
    branch(second + 0x4e, wrapper)
    branch(wrapper + 6, builder)
    ins(wrapper + 0xc, 'str', 'r0, [r4, #0x10]')
    ins(wrapper + 0xe, 'ldrd', 'r2, r1, [r5, #0x14]')
    ins(wrapper + 0x12, 'subs', 'r1, r1, r2')
    ins(wrapper + 0x14, 'strd', 'r1, r0, [r4, #0x14]')
    ins(builder + 0xa, 'ldrb', 'r3, [r0, #1]')
    ins(builder + 0x36, 'ldrb', 'r3, [r0]')
    ins(builder + 0x42, 'ldrh', 'r3, [r0, #2]')
    ins(builder + 0x46, 'ldrh', 'r3, [r0, #4]')
    ins(builder + 0x4e, 'ldrh', 'r2, [r0, #0xa]')
    ins(builder + 0x52, 'ldrh', 'r0, [r0, #0xc]')
    # Live row publication uses the channel byte, not the first descriptor's Y.
    publish = wrapper - 0x684
    table = publish + 0x4e
    require(table + 2 * image[table-BASE+5] == publish + 0xa6, 'job 9 publisher')
    require(fw.words(publish + 0x1f8, 1) == (nodes,), 'publisher nodes')
    ins(publish + 0xa8, 'add.w', 'r1, r4, #0x14')
    ins(publish + 0xb2, 'ldrb', 'r0, [r6, #1]')
    branch(publish + 0xb4, wrapper + 0x94)
    ins(wrapper + 0xb0, 'ldr', 'r6, [r6, #0x2c]')
    ins(wrapper + 0xb2, 'str.w', 'r6, [r5, r0, lsl #2]')
    ins(cb-3, 'blx', 'r2')
    move = 0x1035d1e8 if build == 'C1.70' else 0x1035c290
    branch(cb-3-0xde4, move, 'b.w')
    ins(span + 4, 'movw', 'r0, #0x413')
    branch(span + 8, 0x103c3114 if build == 'C1.70' else 0x103c2378)
    ins(span + 0xc, 'uxtb', 'r5, r0')
    ins(span + 0xe, 'cmp', 'r5, #1')
    ins(span + 0x12, 'cmp', 'r5, #2')
    branch(span + 0x14, span + 0xf2, 'bne')
    ins(span + 0xf2, 'pop', '{r3, r4, r5, r6, r7, pc}')
    ins(span + 0x2a, 'ldr.w', 'r4, [r7, #0x94]')
    ins(span + 0x42, 'ldrh', 'r1, [r4, #2]')
    branch(span + 0x74, 0x10293e46 if build == 'C1.70' else 0x10293c1a)
    ins(span + 0xba, 'ldrd', 'r3, r0, [r4, #0x14]')
    require(fw.branch_refs(span) == [span + 0x31a], 'span caller')
    scatter, dest, length, copy = fw.words(0x10034020, 4)
    require(copy == 0x1002006c and dest <= window < dest+length-64, 'scatter')
    offset = scatter + window - dest - BASE
    initial = image[offset:offset+64]
    require(initial[0x24:0x29] == bytes((0, 1, 1, 1, 1)) and initial[0x3c] == 1,
            'initial window flags')
    mmio, = fw.words(packer + 0x4c6, 1)
    require(fw.words(mmio + 8*4, 1) == (0x20100600,), 'channel 8 MMIO')
    refs = {hex(pc): dict(direct=fw.branch_refs(pc), literal=fw.refs(pc+1))
            for pc in (y, c, span+0xba)}
    require(all(not hits for entry in refs.values() for hits in entry.values()), 'helper references')
    return request, dims, dict(call=hex(second+0x4e), descriptor=hex(job+0x30),
                               window=hex(window), shadow=hex(shadow), refs=refs,
                               span_call=hex(span+0x31a), scatter_offset=hex(offset))


def row_addresses(build, row):
    """J contains records at +18h; the descriptor starts another +18h in."""
    require(0 <= row < 4, 'row outside bank')
    record = epochs.SITES[build][1]+0x18+0x68*row
    return dict(record=hex(record), descriptor=hex(record+0x18))


def verify_window(words, row, take, pairs, selected):
    require(tuple(words) == WINDOW, 'channel 8 words')
    slot = selected['bank']*4 + selected['row']
    require(row == 0x2200+slot*64 and selected['seq'] > 0
            and (selected['seq']-1) % 8 == slot, 'slot or generation')
    y = int(selected['w8'], 16)
    require((y, y+words[10]) == pairs[slot % 4] and y == take
            and y+words[10] == int(selected['c'], 16), 'selected surface')


def check_call(rom, expected, sample, event, delta):
    """Compare a separately observed pre-call J descriptor to the original offer."""
    desc, window = (int(rom[key], 16) for key in ('descriptor', 'window'))
    ns, cpu, *words = sample
    require(words == [desc, window, *map(lambda s: int(s, 16), expected)],
            'changed W8 at wrapper entry')
    require(event[:2] == (ns, cpu) and event[2][:2] == (desc, window), 'wrapper arguments')
    require(delta[0] >= ns and delta[1] == cpu and
            delta[2][:6] == (0, GAP, words[-2], 3024, window, desc), 'window delta')


def live(build, folder, seal, previous):
    """New targeted trace, separate from the N101 value FIFO and row proof."""
    require(producer.digest((folder/'seals.sha').read_bytes()) == seal, 'live seal')
    hashes = epochs.hashes(folder/'seals.sha')
    data = (folder/'points.log').read_bytes()
    require(producer.digest(data) == hashes['points.log'], 'live trace')
    marker = f'Case: {build} record'.encode()
    lines = data.splitlines()
    require(lines.count(marker) == 1, 'record boot')
    desc = int(previous['rom']['descriptor'], 16)
    window = int(previous['rom']['window'], 16)
    sample, event, delta = [], [], []
    gates = Counter()
    pending = None
    gate_pc = SITES[build][4]+0xd
    gate_line = None
    targets = {v['fe']: v for v in previous['selected']}
    selected = {}
    active = False
    for i, line in enumerate(lines, 1):
        if line == marker:
            active = True
        if not active:
            continue
        if line.startswith(b'W51 '):
            v = line.split()
            sample.append((i, (int(v[1]), int(v[2]), *(int(x, 16) for x in v[3:]))))
        elif line.startswith(b'R47 take '):
            v = line.split()
            fe = int(v[4])
            if fe not in targets or v[3] != b'0' or v[5] != b'0' or v[7:9] != [b'2001c7e0', b'84000']:
                continue
            row = targets[fe]
            require(gate_line == i-1 and fe not in selected and int(v[2]) == row['select_ns']
                    and int(v[9]) == row['dev'] and int(v[18], 16) == int(row['w8'], 16)
                    and int(v[6], 16) == 0x2200+0x40*(4*row['bank']+row['row']), 'live row')
            require(lines[i+7] == b'R47 win 8 1 0 342420 3024 3024 2014 1130',
                    'live channel 8')
            selected[fe] = dict(gate=gate_line, take=i, window=i+8)
        elif line.startswith(b'FC '):
            v = line.split()
            tag = v[2].decode()
            if tag not in ('branch51', 'gate51', 'flag51', 'span51', 'send51',
                           'other51', 'next51', 'win51', 'sdelta49'):
                continue
            regs = tuple(int(x, 16) for x in v[3:])
            if (tag == 'win51' and regs[0] == desc) or (tag == 'sdelta49' and
                                                        regs[4:6] == (window, desc)):
                stamp = lines[i-2].split()
                require(stamp[0] == b'T49', 'missing clock')
                entry = i, (int(stamp[1]), int(v[1]), regs)
                (event if tag == 'win51' else delta).append(entry)
            elif tag == 'branch51':
                require(not pending and regs[0] == regs[6], 'branch frame')
                pending = int(v[1]), regs[0], regs[8], regs[9]
            elif tag == 'gate51':
                require(pending == (int(v[1]), regs[7], regs[8], regs[9])
                        and regs[14] == gate_pc, 'unpaired 0x413 result')
                if regs[9] == 9:
                    require(regs[8] == desc-0x30 and regs[0] & 255 not in (1, 2),
                            'job 9 reached span gate')
                    gate_line = i
                gates[regs[9], regs[0] & 255] += 1
                pending = None
            elif tag in ('span51', 'send51', 'other51', 'next51', 'flag51'):
                require(regs[9] != 9, f'unexpected job 9 {tag}')
    require(not pending and gates[9, 0] and selected.keys() == targets.keys(), 'job 9 coverage')
    require(gates[9, 0] == (140 if build == 'C1.70' else 139) and
            not any(job == 9 and value for job, value in gates), 'changed span gate history')
    require(len(sample) == len(event) == len(delta) == 1, 'ambiguous W8 setup')
    (a, s), = sample
    (b, e), = event
    (c, d), = delta
    require(a < b < c, 'caller sequence')
    check_call(previous['rom'], previous['initial']['words'], s, e, d)
    return dict(sample=a, call=b, delta=c, ns=s[0], words=list(map(hex, s[4:])), selected=selected,
                gates={f'job{job}:0x413={value}': count for (job, value), count in gates.items()})


def initial_transfer(build, lines, setup):
    """Track constructor stores until the first value offer, not until a later pop."""
    q, job, _, _, _, tail, cb, _ = epochs.SITES[build]
    wrapper = SITES[build][0]
    constructor = producer.CODE[build][0]
    latest, offer, moved, returned, delta = {}, None, None, None, None
    base = job + 0x18
    for line, raw in enumerate(lines, 1):
        if raw.startswith(b'L49 '):
            v = raw.split()
            pc, addr, size, data = int(v[3], 16), int(v[4], 16), int(v[5]), int(v[6], 16)
            if moved and addr < base+0x34 and addr+size > base+0x18:
                raise ValueError('job descriptor overwritten before window')
            if 0xc2cf0000 <= addr < 0xc2d40000 and not offer:
                producer.remember(latest, addr, (line, pc, size, data))
        elif raw.startswith(b'FC '):
            fields = raw.split()
            tag = fields[2]
            if tag not in (b'stailin49', b'scpy49', b'wret49', b'sdelta49'):
                continue
            regs = tuple(int(v, 16) for v in fields[3:])
            if tag == b'stailin49' and regs[0] == q and not offer:
                require(regs[14] == tail, 'offer caller')
                desc = producer.bytes_at(latest, regs[1]+0x18, 28)
                require(all(b and constructor <= b[1] < constructor+0x400
                            for i, b in enumerate(desc) if i not in (18, 19)),
                        'constructor byte owners')
                offer = line, regs[1], desc
            elif tag == b'scpy49' and regs[0] == base and regs[14] == cb:
                require(not moved and offer and regs[1:3] == (offer[1], 104), 'first move')
                moved = line
            elif tag == b'wret49' and regs[0] == base:
                require(moved and not returned and regs[12] == 1, 'first FIFO return')
                returned = line
            elif tag == b'sdelta49' and regs[5] == job+0x30 and regs[1] == GAP:
                require(returned and not delta and regs[14] == wrapper+11, 'window caller')
                delta = line, regs
                break
    require(delta and offer, 'missing initial transfer')
    line, address, desc = offer
    require(all(desc) and setup['constructor_lines'][0] < line < moved < returned < setup['line']
            < delta[0], f"constructor, FIFO, START or window ordering: "
                        f"{setup['constructor_lines'][0]}, {line}, {moved}, {returned}, "
                        f"{setup['line']}, {delta[0]}, complete={all(desc)}")
    words = unpack_from('<7I', bytes(b[4] for b in desc))
    y, c = setup['pairs'][0]
    require(words == (0xbd00201, 0x07de0bd0, 0x07de046a, 0x0004046a, 4, y, c),
            'pre-clear descriptor')
    require(delta[1][:6] == (0, c-y, y, 3024, int(setup['window'], 16), job+0x30),
            'window operands')
    return dict(source=hex(address), offer=line, copy=moved, returned=returned,
                delta=delta[0], words=list(map(hex, words)))


def run(build, master, folder):
    seal, first = PINS[build]
    request, dims, rom = static(build, master.read_bytes())
    history = epochs.audit(folder, seal, build)
    rows = [r for r in history['ticks'].values() if r['fe'] in (first, 76) and r.get('wait')]
    require(len(rows) == 2 and {r['fe'] for r in rows} == {first, 76}, 'target FE')
    setup, selected = producer.observe(folder, build, request, dims, rows)
    with (folder/'points.log').open('rb') as log:
        initial = initial_transfer(build, log, {**setup, **rom})
    boot = epochs.hashes(folder/'boot.sha')
    for row in selected:
        name = f"state50-{row['fe']}.dat.gz"
        packed = (folder/name).read_bytes()
        require(producer.digest(packed) == boot[name], 'state seal')
        (ns, fe, slot, dev, base, words), data, _ = source.snapshot(gzip.decompress(packed))
        require((ns, fe, dev, base) == (row['select_ns'], row['fe'], row['dev'],
                                        int(row['w8'], 16)), 'selected epoch')
        verify_window(unpack_from('<13I', data[0], 0x600), slot, words[8], setup['pairs'], row)
        row.update(row_addresses(build, row['row']))
        require(int(row['descriptor'], 16) == int(rom['descriptor'], 16)+104*row['row'],
                'relative descriptor')
    stores = Counter()
    sizes = SITES[build][-2:]
    with (folder/'points.log').open('rb') as log:
        for line in log:
            if line.startswith(b'L49 '):
                _, _, _, pc, addr, width, value = line.split()
                if int(pc, 16) in sizes:
                    stores[hex(int(value, 16))] += 1
    return dict(build=build, rom=rom, setup=setup, initial=initial, selected=selected,
                other_size_stores=stores)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=PINS)
    parser.add_argument('master', type=Path)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--live', nargs=2, metavar=('FOLDER', 'SEAL'))
    args = parser.parse_args()
    result = run(args.build, args.master, args.folder)
    if args.live:
        result['live'] = live(args.build, Path(args.live[0]), args.live[1], result)
    print(json.dumps(result, indent=2))
