"""Stock W8 commands and a bounded join to the sealed 49 preview observations.

No guest execution. The format commit itself is not in the stage 49 observer.
Only the measured descriptor, request, register snapshot and model row counts
are joined. This is not a pixel lease or a trace of every memory transaction.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

from check_nikon_iip_nibble import BASE, BUILDS
from check_nikon_movie49_epochs import audit


# Runtime PCs: W8 constructor, mode selector, job selector, graph selector,
# MIPU configuration call, request header, serializer, register writer, START.
CODE = {
    'C1.70': (0x10308690, 0x10315880, 0x10264962, 0x103d4d20, 0x10265cf8,
              0x10264efc, 0x102bfbee, 0x1036cc9c, 0x1036c108),
    'C1.62': (0x10307e58, 0x10314f0c, 0x10264826, 0x103d3ef0, 0x10265bbc,
              0x10264dc0, 0x102bf83a, 0x1036c4a0, 0x1036b90c),
}
CONTROLS = (0x404, 0x408, 0x410, 0x42c, 0xe14)
WIDTH, HEIGHT, PITCH = 2014, 1130, 3024
GAP = PITCH * HEIGHT


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(data):
    return sha256(data).hexdigest()


def stock(build, image):
    require(digest(image) == BUILDS[build][0], 'EG master')
    constructor, selector, job, graph, call, header, pack, writer, start = CODE[build]
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

    def read(pc, size=4):
        return image[pc-BASE:pc-BASE+size]

    def word(pc):
        return unpack_from('<I', read(pc))[0]

    def instruction(pc, mnemonic, operands):
        op = next(decoder.disasm(read(pc), pc, 1))
        require((op.mnemonic, op.op_str) == (mnemonic, operands),
                f'{pc:#x}: {op.mnemonic} {op.op_str}')

    # Validate the actual TBB targets, not a purported number from a log.
    def target(table, index):
        return table + 2 * read(table+index, 1)[0]

    instruction(job+8, 'tbb', '[pc, r1]')
    instruction(graph+8, 'tbb', '[pc, r1]')
    table = target(graph+12, 21)
    graph_pc = int(next(decoder.disasm(read(table), table, 1)).op_str[1:], 0)
    instruction(graph_pc, 'ldr', 'r0, [pc, #0]')
    instruction(graph_pc+2, 'bx', 'lr')
    graph_id = word(graph_pc+4)
    require(graph_id == (0xc2bb12dc if build == 'C1.70' else 0xc2bb1130), 'graph table')
    for mode, value in ((21, 9), (10, 9), (29, 6)):
        instruction(target(job+12, mode-4), 'movs', f'r0, #{value}')
    instruction(selector+6, 'ldr.w', 'r0, [r0, #0xac]')
    instruction(selector+0xc, 'lsl.w', 'r0, r0, #0x1d')
    instruction(selector+0x1c, 'ldrb.w', 'r0, [r4, #0x46e]')
    instruction(selector+0x22, 'cmp', 'r0, #1')
    instruction(selector+0x132, 'movs', 'r0, #0x15')
    instruction(constructor+0x204, 'ldrb.w', 'r0, [r5, #0xac]')
    instruction(constructor+0x208, 'lsls', 'r0, r0, #0x1d')
    instruction(constructor+0x20c, 'ldrb.w', 'r0, [r5, #0x46c]')
    instruction(constructor+0x212, 'strb', 'r2, [r4, #0x18]')
    instruction(constructor+0x214, 'strb.w', 'ip, [r4, #0x19]')
    instruction(constructor+0x380, 'strh', 'r2, [r4, #0x1a]')
    instruction(constructor+0x3c0, 'add.w', 'r5, r5, r5, lsl #1')
    instruction(constructor+0x3c8, 'add.w', 'r5, r2, r5, asr #1')
    instruction(constructor+0x3ce, 'strh', 'r5, [r4, #0x1a]')
    instruction(constructor+0x3a2, 'mla', 'r0, r1, r2, r0')
    instruction(call, 'bl', '#'+hex(header))
    instruction(call+4, 'ldr', 'r1, [pc, #0x100]')
    request = word(call+0x108)-4
    instruction(header+0x80, 'strb.w', 'r0, [r4, #0x378]')
    instruction(header+0x8e, 'cmp', 'r0, #0x15')
    instruction(header+0xd0, 'strb.w', 'r1, [r4, #0x384]')
    instruction(pack+0xa, 'ldrb.w', 'r7, [r0, #0x378]')
    instruction(pack+0x10, 'ldr.w', 'ip, [r0, #0x36c]')
    instruction(pack+0x3e, 'strb', 'r2, [r1, #9]')
    instruction(pack+0x42, 'strb', 'r2, [r1, #0xa]')
    instruction(pack+0x46, 'strb', 'r3, [r1, #0xf]')
    instruction(pack+0x78, 'ldrb.w', 'r5, [r0, #0x384]')
    instruction(pack+0x8e, 'strb', 'r3, [r1, #0xc]')
    instruction(pack+0xac, 'ldr.w', 'r3, [r0, #0x34c]')
    instruction(pack+0xb0, 'ldrh', 'r3, [r3, #0x1a]')
    instruction(pack+0xb2, 'strh.w', 'r3, [r1, #0x54]')
    instruction(pack+0xc6, 'ldr', 'r6, [r6, #0x2c]')
    instruction(pack+0xce, 'ldr', 'r6, [r6, #0x30]')
    instruction(writer+0x8e, 'str', 'r3, [r0, r2]')
    instruction(writer+0xd0, 'str', 'r3, [r4, r2]')
    instruction(writer+0xfc, 'ldrh.w', 'r0, [sl, #0x40]')
    instruction(writer+0x102, 'str', 'r0, [r1, r2]')
    require(word(writer+0x2c8) == 0x20380488, 'MIPU bank')
    instruction(writer-0x86, 'str', 'r3, [r4, r2]')
    instruction(writer-0x6e, 'str', 'r2, [r4, r3]')
    instruction(writer-0x62, 'str', 'r3, [r4, r2]')
    instruction(writer-0x3a, 'str', 'r3, [r4, r2]')
    require(word(writer+0x2c4) == 0x20380368, 'MIPU control base')
    worker = 0x102e7c78 if build == 'C1.70' else 0x102e796c
    instruction(worker+0xe, 'ldrd', 'r1, r6, [r4, #0x10]')
    instruction(worker+0x18, 'adds', 'r1, r1, r2')
    instruction(worker+0x1c, 'cmp', 'r1, #1')
    require(word(worker+0x1f4) == (-0x42190801 & 0xffffffff), 'MIPU command base')
    # +1 selects CONFIG; +2 falls through the installed worker to START.
    instruction(worker+0x1e, 'beq', '#'+hex(worker+0x8e))
    instruction(worker+0x2e, 'b.w', '#'+hex(worker-0xa44))
    instruction(worker+0xc2, 'bl', '#'+hex(worker-0x76a))
    instruction(worker-0x9e8, 'bl', '#'+hex(start-22))
    instruction(start-12, 'str', 'r1, [r3, r2]')
    instruction(start, 'str', 'r0, [r2, r1]')
    # Constructor dimensions: family 1, CFG+4=0, +4D5=1, +4D6=5,
    # resource 1A. Read the actual table pointer for rate 4.
    dims = word(constructor+0x2f8)+0x90+4*4
    require(word(dims) == 0x046a07de, 'ROM dimensions')
    return request, graph_id, dims


def descriptor(flags, depth, width=WIDTH):
    """Transcribe the constructor's +AC bit 2 and +46C byte gate."""
    wide = bool(flags & 4) and depth == 0
    return ((1, 2) if wide else (2, 0)) + (((width*3//2 if wide else width)+15) & ~15,)


def registers(data, pairs):
    require(len(data) == 0x6000, 'MIPU snapshot length')

    def read(offset):
        return unpack_from('<I', data, offset)[0]

    require(tuple(read(i) for i in (0x300, 0x30c, 0x400, 0x40c, 0x4c8)) ==
            (2, 3040, 0x4046a, 0x7de0004, PITCH), 'RAW or geometry')
    require(tuple(read(i) for i in CONTROLS) == (2, 0, 0, 2, 0), 'mode 21 control words')
    ring = [(read(0x488+4*i), read(0x498+4*i)) for i in range(4)]
    require(ring == pairs and ring[:2] == ring[2:] and ring[0] != ring[1], 'MIPU ring')
    return read(0x310)


def check_output(lines, row):
    """Bind the primary take to the live window and the matching W2 route."""
    stamp = str(row['select_ns']).encode()
    w8 = row['w8'][2:].encode()
    y = row['w2'][2:].encode()
    c = f"{int(row['w2'], 16)+0x33b900:x}".encode()
    expected = [
        b'R47 win 8 1 0 342420 3024 3024 2014 1130',
        b'R47 path 54 1 2 8 0 w2<36<29<(10000000)14<3d<2d<(10000000)w8',
        b'VF %s eval %d %d %s 1' % (stamp, row['fe'], row['dev'], w8),
        b'I49 %s 54 2 11 300' % stamp,
        b'R47 run %s 54 2 0 %s %s 2880 1080 2880 2880 1080 1080 0 w2<36<29<(10000000)14*'
        % (stamp, y, c),
    ]
    require([entry for entry in lines if entry in expected] == expected, 'W8 → W2 route')


def request_rows(writes, request, frame):
    """Require the descriptor copy and the request header at setup, not at dequeue."""
    def read(offset, size):
        line, pc, width, value = writes[request+offset]
        require(width == size, f'request field at {line} ({pc:#x})')
        return value

    require((read(4, 4), read(0x368, 4), read(0x36c, 4), read(0x370, 4),
             read(0x378, 1), read(0x37c, 4), read(0x384, 1)) ==
            (4, 3, 0, 0, 1, frame, 2), 'request header')
    pairs = []
    for i in range(4):
        off = 0x1ac+0x68*i
        y, c = read(off+0x2c, 4), read(off+0x30, 4)
        require((read(off+0x18, 4), read(off+0x1c, 4),
                 read(off+0x20, 4), read(off+0x24, 4)) ==
                (0xbd00201, 0x7de0bd0, 0x7de046a, 0x4046a)
                and c-y == GAP, 'request descriptor')
        pairs.append((y, c))
    return pairs


def observe(folder, build, request, dims, rows):
    boot = {Path(p).name: h for h, p in
            (s.split(maxsplit=1) for s in (folder/'boot.sha').read_text().splitlines())}
    targets = {v['take']: v for v in rows}
    writes, shapes, jobs, stores, gens, results = {}, {}, {}, {}, {}, []
    sources, transfers = {}, {}
    reads, copied_words = {}, {}
    constructor = CODE[build][0]
    copy = 0x1035d1f8 if build == 'C1.70' else 0x1035c2a0
    block = []
    setup = None
    record = False
    with (folder/'points.log').open('rb') as log:
        for line, raw in enumerate(log, 1):
            if raw.startswith(b'Case: '):
                record = raw.strip() == f'Case: {build} record'.encode()
            if not record:
                continue
            if block and raw.startswith(b'R47 take '):
                check_output(block, results[-1])
                block.clear()
            if block:
                block.append(raw.strip())
            if raw.startswith(b'L49 '):
                fields = raw.split()
                address = int(fields[4], 16)
                if request <= address < request+0x390:
                    writes[address] = line, int(fields[3], 16), int(fields[5]), int(fields[6], 16)
                    if writes[address][1] in (copy+8, copy+16):
                        copied_words[address] = writes[address]
                elif not setup:
                    pc = int(fields[3], 16)
                    if constructor <= pc < constructor+0x400:
                        sources[address] = line, pc, int(fields[5]), int(fields[6], 16)
            elif raw.startswith(b'G49 ') and not setup:
                v = raw.split()
                reads.setdefault(int(v[4], 16), []).append((line, int(v[3], 16), int(v[5]), int(v[6], 16)))
            elif raw.startswith(b'FC 0 sshape49 '):
                r = [int(x, 16) for x in raw.split()[3:]]
                if r[10] == 0x1a and r[5] == PITCH:
                    require(r[6:9] == [dims+0x6c, dims+0x24, dims+0x48], 'dimension table')
                    shapes[r[4]] = line, r[0]
            elif raw.startswith(b'FC 0 scpy49 '):
                dest, source, size = map(lambda x: int(x, 16), raw.split()[3:6])
                if request+0x1ac <= dest < request+0x34c:
                    require(size == 0x68 and source in shapes, 'MIPU request copy')
                    shapes[dest] = shapes[source]
                    for offset, pc, width, value in (
                            (0x18, 0x212, 1, 1), (0x19, 0x214, 1, 2),
                            (0x1a, 0x3ce, 2, PITCH), (0x1c, 0x388, 2, PITCH),
                            (0x2c, 0x39a, 4, shapes[source][1]),
                            (0x30, 0x3b4, 4, shapes[source][1]+GAP)):
                        n, writer, size, data = sources[source+offset]
                        require(n < line and (writer, size, data) == (constructor+pc, width, value),
                                'descriptor writer')
                    transfers[dest] = line, source
            elif raw.startswith(b'P49 ') and b' start49 ' in raw:
                v = raw.split()
                if v[5] == b'15':
                    require(not setup and v[9:12] == [b'5', b'6', b'10000'], 'preview setup')
                    pairs = request_rows(writes, request, int(v[3], 16))
                    for dest, (start_line, source) in transfers.items():
                        for offset in range(0x18, 0x34, 4):
                            m, writer, width, copied = copied_words[dest+offset]
                            (n, pc, size, data), = [r for r in reads[source+offset] if start_line < r[0] < m]
                            require(start_line < n < m and pc in (copy, copy+12)
                                    and writer == (copy+8 if pc == copy else copy+16)
                                    and size == width == 4 and copied == data, f"request transfer {n} → {m}")
                    copies = [shapes[request+0x1ac+i*0x68] for i in range(4)]
                    require([y for _, y in copies] == [y for y, c in pairs], 'missing constructor')
                    setup = dict(line=line, request=hex(request), pairs=pairs,
                                 constructor_lines=[start for start, _ in copies])
            elif raw.startswith(b'BY fe '):
                _, _, fe, dev, mask, used, compared, errors = raw.split()
                require(int(mask) == 15 and int(used) in (1, 2, 4, 8)
                        and int(compared) == 3435200 and int(errors) == 0, 'FE')
                gens[int(dev)] = int(fe)
            elif raw.startswith(b'VF ') and b' job ' in raw:
                v = raw.split()
                fe = int(v[3])
                require(fe not in jobs and list(map(int, v[4:12])) ==
                        [0, 3040, 12, 4, 4, WIDTH, HEIGHT, PITCH], 'VF job')
                jobs[fe] = (line, int(v[1]), v[12].decode())
            elif raw.startswith(b'VF ') and b' store ' in raw:
                v = raw.split()
                stores.setdefault(int(v[3]), []).append((line, int(v[1]), int(v[4]),
                    int(v[5], 16), int(v[6], 16), tuple(map(int, v[7:]))))
            elif line in targets:
                r = targets[line]
                fe, dev = r['fe'], r['dev']
                require(gens[dev] == fe and r['vf_match'] and r['endpoint_match']
                        and r['r12_match'] and r['wait'], 'W8 selection')
                job_line, ns, h = jobs[fe]
                name = f'regs-{fe}.bin'
                data = (folder/name).read_bytes()
                require(digest(data) == h == boot[name], 'unsealed MIPU snapshot')
                raw_address = registers(data, pairs)
                observed = stores[dev]
                require(len(observed) == 2, 'VF pair count')
                for i, (n, stamp, slot, y, c, geometry) in enumerate(observed):
                    require(job_line < n < line and stamp == ns and slot == i
                            and (y, c) == pairs[i] and geometry == (PITCH, WIDTH, HEIGHT, HEIGHT//2),
                            'VF store')
                slot = r['slot']
                require(pairs[slot % 2][0] == int(r['w8'], 16), 'bank/row')
                take = raw.split()
                require(take[3] == b'0'
                        and int(take[2]) > ns and int(take[6], 16) == 0x2200+slot*64
                        and int(take[12], 16) != 0, 'IIP take')
                block.append(raw.strip())
                results.append(dict(fe=fe, dev=dev, seq=r['seq'], bank=slot//4, row=slot%4,
                    store_index=slot%2, raw=hex(raw_address), w8=r['w8'], c=hex(pairs[slot%2][1]),
                    store_ns=ns, select_ns=int(take[2]), age_ns=r['age_ns'], set_line=r['set'],
                    store_lines=[v[0] for v in observed], take_line=line, registers=h,
                    w2=hex(int(take[12], 16))))
    require(setup and not block and len(results) == len(targets), 'incomplete observations')
    return setup, results


def run(build, master, folder, seal, first):
    image = master.read_bytes()
    request, graph, dims = stock(build, image)
    require(descriptor(5, 0) == (1, 2, 3024) and descriptor(1, 0) == descriptor(5, 1)
            == (2, 0, 2016), 'width controls')
    history = audit(folder, seal, build)
    require(history['endpoints'] == {True: history['queue'][1]} and
            not history['unmatched'] and not history['gaps'], 'W8 history')
    published = [r for r in history['ticks'].values() if r.get('wait')]
    target, = [r for r in published if r['fe'] == first]
    control = min((r for r in published if r['seq'] == r['fe'] and r['fe'] >= first),
                  key=lambda r: abs(r['fe']-first))
    require(target['seq'] != first and control['fe'] != first, 'non-discriminating target')
    setup, results = observe(folder, build, request, dims, [target, control])
    return dict(build=build, graph=hex(graph), setup=setup, observations=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=CODE)
    parser.add_argument('master', type=Path)
    parser.add_argument('folder', type=Path)
    parser.add_argument('seal')
    parser.add_argument('first', type=int)
    args = parser.parse_args()
    print(json.dumps(run(**vars(args))))
