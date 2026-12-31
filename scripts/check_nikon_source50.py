"""Replay a sealed preview job before W3 (or W1) fills the IIP cache.

Run on the host under research_storage.py. Inputs are immutable local runs;
no replay output is connected to a guest, file writer or camera.
"""
import argparse
from collections import Counter
import ctypes as ct
import gzip
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess

import check_nikon_movie49 as movie
from check_nikon_cold import require

STRIDE, ACTIVE, HEIGHT = 3024, 2014, 1130
AREA = STRIDE * 1695
PLANE = 2880 * 1080
BASES = (0xedb82c00, 0xef5a6a00)
CAPTURES = {'170N101': (75, 76), '162N101': (74, 72, 76)}
HEAD = struct.Struct('<QQQ')
PINS = {
    'iip_model.c': '4b944df4e82faa700dc6c1ea704368faa113115b35e58a543ad5cf4e85dc8c70',
    'iip_model.h': '5aff57588f88b00aa02665c0672960a61cf3e6f9a9fbd0e1b0ce684c2f20b094',
    'iip_regs.h': 'b8d8ebdea38547116fa74129d47b07c5a54c548b717220aadb14520d0ccc7d8b',
    'mipu_model.h': '4ffafea7520580bdf45792e9a0a53afb1f720ff891af01cb69fdde94887389ec',
    'mipu_regs.h': 'd1846802f63d6cacb730c634a8d4aabaa434fc44624b87c634318b6183d38b49',
}


def digest(data):
    return sha256(data).hexdigest()


def compile_replay(model, scratch):
    for name, pin in PINS.items():
        data = (model/name).read_bytes()
        require(digest(data) == pin, 'foreign IIP source '+name)
        if name != 'iip_model.c':
            (scratch/name).write_bytes(data)
    # Accumulate nonzero support, not prefetched tile halos. p11 falls
    # back to p10, p10/p01 to p00. Missing p00 means constant black.
    code = (model/'iip_model.c').read_text()
    for key, probe in [
        ('                    p10 = p10 < 0 ? p00 : p10;', '''
                    if (support[1920*(oy+v)+ox+u]) {
                        footprint(xi, yi, 0);
                        if (fx && p10 >= 0) footprint(xi+1, yi, 0);
                        if (fy && p01 >= 0) footprint(xi, yi+1, 0);
                        if (fx && fy && p11 >= 0) footprint(xi+1, yi+1, 0);
                    }
'''),
        ('                        row[2 * u] = cb < 0 ? 128 : cb;', '''
                        if (cb >= 0 && cr >= 0 && support[1920*(1088+oy/2+v)+ox+2*u])
                            footprint(xi, yi, 1);
'''),
        ('                for (int64_t x = xlo[dx]; xin[dx] && x < xhi[dx]; x++) {', None)]:
        require(code.count(key) == 1, 'warp or scaler not pinned')
        code = code.replace(key, probe + key if probe else key+'\n                    use29(sa, x, y, bpu);')
    (scratch/'observed50.c').write_text(code)
    lib = scratch/'replay.so'
    subprocess.run(['cc', '-shared', '-std=c11', '-O2', '-ffp-contract=off', '-I', str(scratch),
                    str(Path(__file__).with_name('nikon_replay50.c')), '-o', str(lib), '-lm'], check=True)
    proc = ct.CDLL(str(lib)).replay
    proc.argtypes = [ct.c_void_p, ct.c_size_t] + [ct.c_void_p]*7 + [ct.c_uint, ct.c_int, ct.c_int] + [ct.c_void_p]*5
    return proc


def copy_arm(binary, pc, y, c):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
    from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_PC
    # Same private copy symbol and two calls as the sealed RAM guest.
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    code, dst, stop = 0xd1000000, 0xd1800000, 0xd1007000
    uc.mem_map(code, 0x10000)
    uc.mem_write(code, binary)
    uc.mem_map(dst, (2*PLANE+4095) & ~4095)
    uc.mem_map(y & ~4095, ((c+PLANE+4095) & ~4095)-(y & ~4095))

    def run(data):
        require(len(data) == 2*PLANE, 'copy size')
        uc.mem_write(dst, b'\xa5'*(2*PLANE))
        for i, addr in enumerate((y, c)):
            uc.mem_write(addr, data[i*PLANE:(i+1)*PLANE])
            for reg, value in ((UC_ARM_REG_R0, dst+i*PLANE), (UC_ARM_REG_R1, addr),
                               (UC_ARM_REG_SP, code+0x10000), (UC_ARM_REG_LR, stop+1)):
                uc.reg_write(reg, value)
            uc.emu_start(pc | 1, stop, count=300000)
            require(uc.reg_read(UC_ARM_REG_PC) == stop, 'short ARM copy')
        out = bytes(uc.mem_read(dst, 2*PLANE))
        require(out == data, 'private copy changed')
        return out
    return run


def events(data):
    pos = 0
    while pos < len(data):
        require(len(data)-pos >= HEAD.size, 'partial event')
        k, a, n = HEAD.unpack_from(data, pos)
        start = pos
        pos += HEAD.size
        require(k in b'FGABSYCPDTORWHJZ', 'unknown event')
        end = pos+n if k in b'ABSYCPDRW' else pos
        require(end <= len(data), 'partial payload')
        yield chr(k), a, n, data[pos:end], start
        pos = end


def overlap(a, n, base):
    return a < base+AREA and a+n > base


def check_rows(writes, base, timestamp):
    expected = []
    for r in range(HEIGHT):
        expected.append(base+r*STRIDE)
        if r < HEIGHT//2:
            expected.append(base+(HEIGHT+r)*STRIDE)
    require(writes == [(timestamp, addr, ACTIVE, 0) for addr in expected],
            'missing, repeated, failed or intervening W8 write')


def bind(epoch, frame, build, row, fe, dev, base, ns):
    require(base == BASES[epoch['slot'] % 2] and (epoch['fe'], epoch['dev'], epoch['w8'], epoch['slot']) ==
            (fe, dev, hex(base), (row-0x2200)//64) and row in range(0x2200, 0x2400, 64)
            and epoch['fe_minus_seq'] == fe-epoch['seq'] and epoch['seq'] > 0 and (epoch['seq']-1) % 8 == epoch['slot']
            and epoch['writer'] == {'C1.70': '0x10308a2a', 'C1.62': '0x103081f2'}[build]
            and epoch['endpoint_match'] and epoch['r12_match'] and epoch['vf_match']
            and epoch['set'] < epoch['take'] and epoch['wait'] == [frame['wait']]
            and (frame['fe'], frame['dev'], frame['w8'], frame['t']) == (fe, dev, base, ns)
            and frame['current_w8'] and frame['raw_ns'] < ns, 'different owner, epoch or frame')


def journal(lines, build, epoch, frame, slot, yhash, chash):
    t, raw, dev, fe, base = (frame[k] for k in ('t', 'raw_ns', 'dev', 'fe', 'w8'))
    take = epoch['take']-1
    require(lines[take].split() == ['R47', 'take', str(t), '0', str(fe), '0',
            format(0x2200+64*epoch['slot'], 'x'), '2001c7e0', '84000', str(dev),
            *(format(x, 'x') for x in slot)], 'different ring snapshot')
    # Re-count the job-9 value publications up to this take. One same-value
    # replacement, even eight ordinals later, is not the same descriptor.
    ordinal = 0
    last = None
    target = format(0x2220+64*epoch['slot'], 'x')
    shadow = movie.epochs.SITES[build][2]
    for i in range(lines.index(f'Case: {build} record'), take):
        if not lines[i].startswith('R47 set '):
            continue
        w = lines[i].split()
        if not movie.epochs.w8_write(int(w[3], 16), int(w[4])):
            continue
        prev = lines[i-1].split()
        paired = prev[2:4] == ['item48', '8'] and int(prev[5], 16) == shadow
        ordinal += paired
        if w[3] == target:
            last = (i+1, ordinal if paired else None, t-int(w[2]), int(w[5], 16))
    require(last == (epoch['set'], epoch['seq'], epoch['age_ns'], base), 'unbound descriptor epoch')
    left = lines.index(f'TP {raw} raw {fe}')
    start = lines.index(f'K50 start {t} {fe} {dev} {base:x}')
    right = lines.index(f'K50 end {t}')
    require(left < take < start < right and lines.count(lines[start]) == lines.count(lines[right]) == 1,
            'missing or repeated job')
    stamps, stores, outputs = [], [], {}
    for i in range(left, right+1):
        s = lines[i]
        if s.startswith('D50 '):
            _, ts, a, n, status = s.split()
            if overlap(int(a, 16), int(n), base):
                stamps.append((i, (int(ts), int(a, 16), int(n), int(status))))
        elif s.startswith('C50 '):
            w = s.split()
            require(len(w) == 7 and not overlap(int(w[5], 16), int(w[6]), base), 'CPU alias or unknown store')
        elif s.startswith('VF ') and ' store ' in s:
            w = s.split()
            if int(w[5], 16) == base:
                stores.append((i, w))
        elif s.startswith('I49 ') and start < i < right:
            time, out, win, count, size = map(int, s.split()[1:])
            require(time == t and out not in outputs and
                    win == {49: 3, 53: 1, 54: 2, 55: 4}.get(out), 'unexpected evaluator')
            outputs[out] = [count, size]
        elif i > left:
            require(not (s.startswith('TP ') and ' raw ' in s) and 'reset' not in s.lower(),
                    'frame transition or reset')
    check_rows([w for _, w in stamps], base, raw)
    require(len(stores) == 1 and stamps[-1][0] < stores[0][0] < take and
            stores[0][1] == f'VF {raw} store {dev} {BASES.index(base)} {base:x} {base+STRIDE*HEIGHT:x} 3024 2014 1130 565'.split(),
            'wrong VF channel or shape')
    block = lines[left:take]
    require(len([s for s in block if s.startswith(f'PX {raw//1000000} dev {dev} ') and s.endswith(yhash)]) == 1
            and len([s for s in block if s.startswith(f'VF {raw} job {fe} 0 3040 12 4 4 2014 1130 3024 ')
                     and s.endswith(chash)]) == 1, 'host surfaces differ')
    return dict(lines=[stamps[0][0]+1, stamps[-1][0]+1, take+1, start+1, right+1],
                stores=len(stamps), outputs=outputs)


def snapshot(data):
    it = events(data)
    hdr = {}
    for k in 'FGABSYCPD':
        rec = next(it)
        require(rec[0] == k, 'snapshot order')
        hdr[k] = rec[1:4]
    ns, fe, _ = hdr['F']
    row, dev, _ = hdr['G']
    reg, units, slots, y, c, pixels, tap = [hdr[k][2] for k in 'ABSYCPD']
    require(list(map(len, [reg, units, slots, y, c, pixels, tap])) ==
            [0x4100, 76, 64, ACTIVE*HEIGHT, ACTIVE*565, AREA, 2*PLANE] and
            reg[row:row+64] == slots, 'registers, slot or surface length')
    words = struct.unpack('<16I', slots)
    for window, pitch, size, uv in [(2, 2880, 1080 << 16 | 1920, 0x33b900),
                                    (8, STRIDE, HEIGHT << 16 | ACTIVE, HEIGHT*STRIDE)]:
        fields = struct.unpack_from('<11I', reg, 0x400+window*0x40)
        require((fields[0], fields[4], fields[5], fields[8], fields[9], fields[10]) ==
                (0x09010001, pitch, pitch, size, 0, uv), 'different live window registers')
    base = words[8]
    require(hdr['P'][0] == base and base in BASES and hdr['D'][0] == dev, 'mixed pixel epoch')
    require(words[2] >= 0x80000000 and not words[2] % 128 and words[2]+0x33b900+PLANE <= 2**32,
            'invalid output base')
    active = b''.join(pixels[i:i+ACTIVE] for i in range(0, AREA, STRIDE))
    require(active == y+c, 'unmatched selected physical planes')
    return (ns, fe, row, dev, base, words), (reg, units, slots, y, c, pixels, tap), it


def sweep(it, meta, pieces, counters):
    ns, _, _, dev, base, slots = meta
    pixels, tap = pieces[-2:]
    order = [53, 54, 55] if slots[3] & 127 else [49, 53, 54, 55]
    coverage, cache = bytearray(AREA), {}
    calls, host, spans = {}, {}, [[], []]
    command = None
    begin = end = None
    direct = bytearray()
    for i, (k, addr, n, data, pos) in enumerate(it):
        require(end is None, 'trailing events')
        if begin is None:
            begin = pos
        if k == 'Z':
            require((addr, n) == (ns, 0), 'changed virtual clock')
            end = pos
        elif k == 'T':
            require(not calls and n == 0, 'late trace')
        elif k == 'O':
            require(n == dev and addr not in calls, 'unexpected emission or generation')
            command = addr
            calls[command] = [0, 0]
            host[command] = Counter()
        elif k == 'R':
            if command is not None:
                calls[command][0] += 1
                calls[command][1] += n
            if overlap(addr, n, base):
                offset = addr-base
                y, x = divmod(offset, STRIDE)
                require(command == order[0] and 0 <= y < 1695 and 0 < n <= ACTIVE-x and
                        data == pixels[offset:offset+n], 'foreign reader, padding or stale W8')
                coverage[offset:offset+n] = b'\1'*n
                spans[int(y >= HEIGHT)].append((i, n))
        elif k == 'W':
            require(not overlap(addr, n, base), 'IIP overwrite')
            if command == 54:
                offset = len(direct)
                a = slots[2]+(0x33b900 if offset >= PLANE else 0)+offset % PLANE
                require(n == 2880 and addr == a, 'unexpected W2 geometry')
                direct.extend(data)
        elif k in 'HJ':
            slot, off = divmod(addr-0x4000000000, 1 << 32)
            require(command is not None and 2 <= slot < 32 and 0 < n and off+n <= 4096**2,
                    'uninitialized or side input')
            host[command][k+str(slot)] += n
            mask = cache.setdefault(slot, bytearray())
            if k == 'J':
                if len(mask) < off+n:
                    mask.extend(bytes(off+n-len(mask)))
                mask[off:off+n] = b'\1'*n
            else:
                require(off+n <= len(mask) and mask.count(1, off, off+n) == n, 'unfilled cache read')
        else:
            raise ValueError('unexpected event')
    require(coverage.count(1) == ACTIVE*1695, 'partial selected plane')
    require(end and list(calls) == order and calls == counters and direct == tap
            and all(spans), 'output order, counters or tap mismatch')
    return begin, end, coverage, spans, host


def count_coverage(coverage, needed, spans):
    result = {}
    for i, (key, rows) in enumerate((('Y', 1130), ('UV', 565))):
        start = i*STRIDE*HEIGHT
        area = slice(start, start+STRIDE*rows)
        mask, used = coverage[area], needed[area]
        require(len(mask) == len(used) == STRIDE*rows and used.count(1) and
                not (int.from_bytes(used, 'little') & ~int.from_bytes(mask, 'little')), 'missing filter inputs')
        rows_used = [y for y in range(rows) if used.count(1, y*STRIDE, (y+1)*STRIDE)]
        xs = [x for x in range(ACTIVE) if 1 in used[x::STRIDE]]
        result[key] = dict(bounds=[min(xs), min(rows_used), max(xs)+1, max(rows_used)+1],
                           support_sha=digest(used), allocated=len(mask), active=ACTIVE*rows, distinct=mask.count(1),
                           required=used.count(1), transferred=sum(b for _, b in spans[i]),
                           first=spans[i][0][0], last=spans[i][-1][0], reads=len(spans[i]))
    return result


def trials(proc, binary, pc, data, meta, pieces, counters, it, full):
    _, _, _, dev, _, slots = meta
    begin, end, coverage, spans, host = sweep(it, meta, pieces, counters)
    tape = data[begin:end]
    copy = copy_arm(binary, pc, slots[2], slots[2]+0x33b900)
    metrics = (ct.c_uint * 13)()
    dst = ct.create_string_buffer(2*PLANE)
    foot = ct.create_string_buffer(AREA)
    middle = ct.create_string_buffer(PLANE)
    support = ct.create_string_buffer(1920*1632)
    result = dict(cache=host, treatments={})
    pixels, tap = pieces[-2:]
    test = ['control', 'Y', 'Cb', 'Cr', 'padding', 'tapY', 'tapCb', 'tapCr'] if full else ['control']
    for enable in (True, False) if full else (True,):
        arm = 'tap' if enable else 'ordinary'
        results = result['treatments'][arm] = {}
        for case in test:
            p, d = bytearray(pixels), bytearray(tap)
            if case in ('Y', 'Cb', 'Cr', 'padding'):
                for r in range(32):
                    y = r+(540 if case in ('Y', 'padding') else HEIGHT+270)
                    x = 2200 if case == 'padding' else 960
                    for i in range(int(case == 'Cr'), 32, 2 if case in ('Cb', 'Cr') else 1):
                        p[y*STRIDE+x+i] ^= 255
            elif case.startswith('tap'):
                # One LE12 least-significant bit, even Y, Cb or Cr.
                j = 540*2880+1440+(PLANE if case != 'tapY' else 0)
                if case == 'tapCr':
                    d[j+1] ^= 16
                else:
                    d[j] ^= 1
            base = case == 'control'

            def evaluate(mask):
                error = proc(tape, len(tape), *pieces[:5], bytes(p), bytes(d), dev, enable, base and enable,
                             dst, foot, metrics, middle, mask)
                require(not error, f'evaluator failed at C line {error} ({arm}/{case})')

            if enable and base:
                # A warm-up control on a new evaluator records the actual nonzero
                # spans through scaler 29. No buffers survive the next run.
                evaluate(support)
                downstream = support.raw
                require(any(downstream), 'absent W2 scale')
                evaluate(support)
                require(support.raw == downstream, 'changed scaler support')
                result['ordinary_support'] = count_coverage(coverage, foot.raw, spans)
                result['scale29'] = [downstream[:1920*1088].count(1), downstream[1920*1088:].count(1)]
                ct.memset(support, 1, len(support))
            evaluate(support)
            out = dst.raw
            if enable:
                require(out == d, 'direct mismatch')
            else:
                require(metrics[4] and not any(out[PLANE+540*2880:]) and
                        all(not any(out[r*2880+1920:(r+1)*2880]) for r in range(1620)), 'stale default bytes')
                require(b''.join(out[i:i+1920] for i in range(0, 1620*2880, 2880)) == middle.raw,
                        'ordinary result not from 29')
            saved = copy(out)
            if base:
                ref, post, intermediate = out, saved, middle.raw
                results['baseline'] = dict(sha=digest(out), written=2*PLANE if enable else PLANE,
                                           extra_host_reads=metrics[4])
                if enable:
                    result['planes'] = count_coverage(coverage, foot.raw, spans)
                    result['nodes'] = list(metrics[5:])
                    footprint = foot.raw
            require(foot.raw == footprint, 'different filter support')
            before, after = delta(ref, out), delta(post, saved)
            contrast = case in ('Y', 'Cb', 'Cr')
            if enable:
                require(before == int(case.startswith('tap')), 'tap sensitivity')
            else:
                require((before > 0) == contrast, 'ordinary sensitivity')
            require(after == before and bool(metrics[1]) == contrast, 'copy or W1 mismatch')
            changes = delta(intermediate, middle.raw)
            require(bool(changes) == contrast, '29 probe mismatch')
            results[case] = [before, after, metrics[0], metrics[1], metrics[3], changes]
    return result


def delta(a, b):
    import numpy as np
    return int(np.count_nonzero(np.frombuffer(a, 'u1') != np.frombuffer(b, 'u1')))


def analyze(folder, seal, model, guest, scratch, recording):
    build = recording['build']
    epochs = movie.epochs.audit(folder, seal, build)
    session, = recording['sessions']
    frames = session['frames']
    movie.epochs.qualify(epochs, frames, recording['waits'])
    boot = movie.epochs.hashes(folder/'boot.sha')
    lines = (folder/'points.log').read_text().splitlines()
    require(digest((folder/'points.log').read_bytes()) == epochs['points'] and not any(x.startswith('C50 unknown') for x in lines), 'unknown CPU store')
    targets = CAPTURES[folder.name]
    require(sorted(s for s in boot if s.endswith('.dat.gz')) ==
            sorted(f'state50-{fe}.dat.gz' for fe in targets), 'missing or unexpected capture')
    proc = compile_replay(model, scratch)
    binary = (guest/'menu.bin').read_bytes()
    require(digest(binary) == movie.RUNS[folder.name][1], 'different guest')
    pc, = [int(s.split()[0], 16) for s in (guest/'symbols').read_text().splitlines() if s.endswith(' plane_copy')]
    require(pc == 0xd10046b8, 'foreign copy')
    result = {}
    for fe in targets:
        name = f'state50-{fe}.dat.gz'
        packed = (folder/name).read_bytes()
        require(digest(packed) == boot[name], 'changed IIP data')
        data = gzip.decompress(packed)
        meta, pieces, it = snapshot(data)
        ns, actual, row, dev, base, words = meta
        frame, = [x for x in frames if x['fe'] == fe]
        epoch = epochs['ticks'][frame['count']]
        require(actual == fe and words[2] == frame['y'] and words[2]+0x33b900 == frame['c'] and
                [digest(pieces[6][:PLANE]), digest(pieces[6][PLANE:])] == frame['hashes'], 'wrong W2 or tap')
        bind(epoch, frame, build, row, fe, dev, base, ns)
        ledger = journal(lines, build, epoch, frame, words, digest(pieces[3]), digest(pieces[4]))
        require([digest(pieces[3]), digest(pieces[4])] == frame['proof']['w8'],
                'W8 mismatch with independent RAW replay')
        run = trials(proc, binary, pc, data, meta, pieces, ledger['outputs'], it, fe == targets[0])
        result[fe] = dict(run, ledger=ledger, epoch=epoch, iip=frame['count'], request=frame['request'],
                          raw_ns=frame['raw_ns'], ns=ns, sha=digest(data), hashes=list(map(digest, pieces)))
    return dict(build=build, seal=seal, pc=hex(pc), frames=result, clip=session['sha256'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('folder', 'master', 'upstream', 'scene', 'model', 'guest', 'scratch'):
        parser.add_argument(key, type=Path)
    parser.add_argument('--seal', required=True)
    args = parser.parse_args()
    require(args.folder.name in CAPTURES, 'not a targeted boot')
    report = movie.audit(args.folder, args.master, args.seal, args.upstream, args.scene)
    print(json.dumps(analyze(args.folder, args.seal, args.model, args.guest, args.scratch, report), indent=2))
