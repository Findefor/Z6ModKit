"""Verify isolated guest NLC8 observations, including failed service controls."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct

from check_nikon_cold import require
import check_nikon_nlc48 as nlc
import check_nikon_route47_direct as ref
from check_nikon_route47_samples import samples_many

MONITOR = 'e5ae4a20fbf8b950841b1f1d8a72e50dc93a8463d940ea33efccd8ddbbe1d880'
PLUGIN = 'e0c14412a437a95960ac5d0a5be4e4ccad6beeb027c68633b10518ac03df6e3e'
OWNER = 'a0c9bebed4a3472e0f21336328b5497431eb971e980fb04a3311d1e59b948ebc'
TASKS = {'C1.70': '3a498e6489c4ac4eca3da7f767306d5c7092d6e17cc27b5f97fb196b6c5bcb4e',
         'C1.62': 'f586321cca6087ff36b6d577944da9343c70b2e47f8e0386ec6d54696c1fc445'}
INPUT = 0xd1800000
PACKET = 0xd2000000
PLANE = ref.PLANE
OK = 0x42192c02


def once(values, message):
    require(len(values) == 1, message)
    return values[0]


def preview_boot(folder, master, seals, *, monitor, pins, keys=ref.KEYS):
    raw = [(folder/name).read_bytes() for name in ('points.log', 'witness.bin', 'inputs.sha', 'boot.sha')]
    require(list(map(nlc.digest, raw)) == list(seals), 'changed trace, witness or inputs')
    entries = [line.split(maxsplit=1) for line in raw[3].decode().splitlines()]
    names = ['points.log', 'witness.bin', 'receipt.bin', 'fixture.json', 'card.img']
    if raw[1] and raw[1][:4] == struct.pack('<I', 257):
        names.append('packet.bin')
    for name in names:
        h = sha256()
        with (folder/name).open('rb') as f:
            for chunk in iter(lambda: f.read(1 << 20), b''):
                h.update(chunk)
        require([d for d, path in entries if Path(path).name == name] == [h.hexdigest()],
                'changed boot artifact '+name)
    lines = raw[0].decode().splitlines()
    cfg = json.loads((folder/'fixture.json').read_text())
    build = cfg['build']
    image = master.read_bytes()
    require(build in TASKS and nlc.digest(image) == cfg['master'] == ref.ddc.full.MASTERS[build] and
            cfg['binary'] == monitor and cfg['pin'] == ref.ddc.full.PIN and
            cfg['arm'] == 'sham' and cfg['medium'] == 'record' and dict(cfg['settings'])[0xc02] == 5,
            'foreign guest')
    names = [entry.split(maxsplit=1) for entry in raw[2].decode().splitlines()]
    for name, pin in [('qemu-system-arm', monitor), *pins(build, names)]:
        require([d for d, path in names if Path(path).name == name] == [pin], 'wrong '+name)
    require(ref.ddc.host_status(cfg) == 'PASS' and lines.count('  VTIME-END') == 2 and
            json.loads(lines[-1]) == cfg and not any('VTIME-ERROR' in s for s in lines), 'host exit')
    lines = lines[lines.index('Case: '+build+' record')+1:]
    i = int(build == 'C1.62')
    require([s for s in lines if s.startswith('D47 preview ')] ==
            [f'D47 preview {i} {ref.GUEST[build]} {ref.preview.SELECTORS[i]}'] and
            any(s.startswith('MC40 factory ') and s.split()[4:5] == ['15'] and
                s.split()[6:8] == ['5', '10000'] for s in lines), 'not mode 21')
    ddc = (folder/'ddc.jsonl').read_bytes()
    run = (folder/'run.json').read_bytes()
    states = [json.loads(v)[2] for v in ddc.splitlines()]
    require(nlc.digest(ddc) == cfg['final']['ddc.jsonl'] and nlc.digest(run) == cfg['final']['run.json']
            and json.loads(run)['keys'] == keys and states and
            all(not (s['sink'] or s['0x3300'] or s['0x1688'] or s.get('phase')) for s in states) and
            [states[-1][k] for k in ('0x161e', '0x1620')] == [1, 5] and
            not any(' sync ' in s or ' nal ' in s for s in lines) and
            not any(k.upper().endswith('.MOV') for k in cfg['final']), 'not isolated preview')
    return lines, image, cfg, raw[1], names


def witnesses(folder, master, seals):
    def pins(build, names):
        plugin = OWNER if any(Path(path).name == 'ownerboot' for _, path in names) else PLUGIN
        return [('frame.bin', TASKS[build]), ('n48.so', plugin)]

    lines, image, cfg, witness, names = preview_boot(folder, master, seals, monitor=MONITOR, pins=pins)
    require(len(witness) % 256 == 0, 'short receipt')
    state, *records = list(struct.iter_unpack('<64I', witness))
    mode, limit = divmod(state[0], 256)
    require(mode in (1, 2, 3, 4) and 1 <= limit <= 100 and
            len(records)+1 == max(5, 2+limit) and state[1] <= limit and
            state[3] and not state[11], 'unfinished or wrong command')
    timed = struct.unpack_from('<I', (folder/'receipt.bin').read_bytes(), 28)[0]
    runner = ('b956b9dc9b9c4d3e01122173727f04117da8e0578f06cbe702b0274295990899' if timed else
              'd890059fb00f31ab43251b4fd6e67e73fec7f620eca20193bea46ae22bb729ff')
    require([d for d, path in names if Path(path).name in ('timed.py', 'run.py')] == [runner],
            'missing signal or different runner')
    return lines, image, cfg, state, records


def overlap(base, size, target, span):
    return max(0, min(base+size, target+span)-max(base, target))


def lifetime(lines, index, row, r):
    # The executive order of the filtered stream breaks ties in virtual time.
    start = once([i for i, s in enumerate(lines) if s.startswith(
        f"R47 run {row['t']} 54 2 0 {row['y']:x} {row['c']:x} ")], 'no unique complete W2')
    def plane(base):
        return once([i for i, s in enumerate(lines) if s ==
                     f"N48 range {row['t']} {base} {PLANE} 0 1080"], 'missing full transfer')
    y, uv = plane(row['y']), plane(row['c'])
    require(y < uv < start, 'misordered W2 publication')
    marks = []
    for field in (5, 6, 7):
        a = 0xd1007000 + 256*index + 4*field
        mark = once([i for i, s in enumerate(lines) if s.startswith('N48 cpu ') and
                     s.split()[4:] == [f'{a:x}', '4']], 'missing copy boundary')
        require(0xd1004000 <= int(lines[mark].split()[3], 16) < 0xd1006000, 'not guest copy')
        marks.append(mark)
    require(start < marks[0] < marks[1] < marks[2] and
            r[1:3] == r[8:10] and row['t']*48//1000 <= r[4] <= r[5] <= r[6] <= r[7],
            'unstable copy or wrong clock')
    for index, s in enumerate(lines[y+1:marks[-1]], y+1):
        if index == uv:
            continue
        if s.startswith('N48 cpu '):
            v = s.split()
            a, n = int(v[4], 16), int(v[5])
        elif s.startswith('N48 range '):
            a, n = map(int, s.split()[3:5])
            require(a >= 0 and n > 0, 'invalid transfer size')
        else:
            continue
        require(not any(overlap(a, n, base, PLANE) for base in (row['y'], row['c'])),
                'overlapping write before copy completion')


def transactions(lines):
    order = ['post48', 'dispatch48', 'driver48', 'start48', 'job', 'out', 'done',
             'signal', 'irq48', 'return48']
    events = []
    for line in lines:
        v = line.split()
        if line.startswith('FC ') and v[2] in order:
            events.append((v[2], v))
        elif line.startswith('N48 ') and v[1] in order:
            events.append((v[1], v))
    jobs = []
    while events:
        bad = events[5][0] == 'done' if len(events) >= 6 else False
        pattern = [k for k in order if not (bad and k == 'out')]
        require([k for k, v in events[:len(pattern)]] == pattern, 'interleaved or incomplete NEF job')
        jobs.append(dict(events[:len(pattern)]))
        del events[:len(pattern)]
    return jobs


def binding(job, q, num, src, dst, limit=nlc.CAP):
    def reg(name, index):
        return int(job[name][3+index], 16)

    require(q[:3] == (num, src, dst) and q[4] and
            reg('post48', 0) == reg('dispatch48', 3) == 0xd100e100 and
            reg('dispatch48', 0) == 0x42192c42 and
            reg('driver48', 0) == reg('start48', 0) == 0xc1801f0c and
            reg('irq48', 0) == 121 and reg('return48', 0) == OK and
            reg('return48', 1) == num and 0xd1004000 <= reg('return48', 2) < 0xd1006000,
            'wrong request, IRQ or terminal callback')
    j = job['job']
    require([int(v, 16) for v in j[3:5]] == [src, dst] and
            list(map(int, j[5:13])) == [2880, 1920, 1080, 12, limit, 512, 0, 0]
            and int(j[13], 16) == 0, 'wrong programmed job')
    start = int(j[2])
    signal = int(job['signal'][2])
    require(int(job['done'][2]) == start and signal == (start//1000+1000)*1000 and
            q[3] <= q[5] <= start*48//1000 and q[9:12] == (0, 0, 0) and
            q[12] == int(job['signal'][3]) and not q[13] and not q[15], 'wrong transfer status or guard')
    if q[7] == OK:
        require(signal*48//1000 <= q[6] <= q[8], 'return clock')
    else:
        require(q[7] == q[6] == 0 and q[8]-q[5] >= 4800000, 'not a timeout')


def transferred(job, q, expected, *, timeout=False, capped=False):
    require(job['done'][3:] == [str(q[12]), '1080', '1', '0', expected] and
            job['out'][2:5] == [job['job'][2], f'{q[2]:x}', str(q[12])] and
            q[7] == (0 if timeout else OK) and q[14] == 1 and
            (q[12] == 4096 if capped else 518400 <= q[12] < nlc.CAP), 'unproved lossless transfer')
    return job['out'][5]


def frame_jobs(jobs, index, r, hashes, *, cookie_base=0):
    y, uv = jobs[2*index:2*index+2]
    a, b = r[24:40], r[40:56]
    offset = (64+a[12]+63)//64*64
    binding(y, a, cookie_base+2*index+1, INPUT, PACKET+64)
    binding(uv, b, cookie_base+2*index+2, INPUT+PLANE, PACKET+offset)
    require(r[12] <= a[3] <= a[8] <= b[3] <= b[8] <= r[14], 'not sequential')
    return [transferred(y, a, hashes[0]), transferred(uv, b, hashes[1])]


def decoded(packet, r, hashes, encoded, decode):
    h, streams = packet
    require(h[1:4] == (r[13], r[0], r[4]//48000) and h[8:10] == (r[36], r[52]) and
            h[11:13] == ((r[30]-r[29])//48000, (r[46]-r[45])//48000) and
            (r[48]-r[4])//48000 <= h[13] <= (r[14]-r[4])//48000 and
            h[14:] == r[10:12] and list(map(nlc.digest, streams)) == encoded,
            'packet differs from guest request or DMA')
    return nlc.decode_pair(packet, hashes, decode)


def control(folder, archive, state, records, lines, jobs, files, fs):
    require(not files and not fs and state[1] == state[3] == 1 and not state[4] and
            state[13] == OK and len(jobs) == 8, 'incomplete archived control')
    source = ref.root_files(archive/'card.img')[b'FRAME001BIN']
    hashes = [nlc.digest(source[j:j+PLANE]) for j in (0, PLANE)]
    require(all(f'D47 plane 11 13 {p} {h}' in (archive/'points.log').read_text().splitlines()
                for p, h in enumerate(hashes)) and
            nlc.digest(source) == (folder/'source').read_text().strip(), 'not archived FE11')
    data = (folder/'packet.bin').read_bytes()[:records[0][13]]
    packet, = nlc.packets(data)
    encoded = frame_jobs(jobs, 0, records[0], hashes)
    raw = decoded(packet, records[0], hashes, encoded, nlc.decoder())
    require(raw == source, 'service not lossless')
    for i, fault in enumerate([5, 7, 6], 1):
        r = records[i]
        a, b = r[24:40], r[40:56]
        y, uv = jobs[i*2:i*2+2]
        require(r[0] == fault and not r[1], 'published a faulty pair')
        binding(y, a, 2*i+1, INPUT, PACKET+64)
        require(transferred(y, a, hashes[0]) == encoded[0], 'changed Y')
        binding(uv, b, 2*i+2, INPUT+PLANE, PACKET+packet[0][10], 4096 if fault == 7 else nlc.CAP)
        if fault == 5:
            require(uv['done'][3:7] == ['-1', '0', '0', '0'] and 'out' not in uv and
                    b[7] == OK and not b[14] and int(uv['job'][-1]) == b[12] == a[12],
                    'missing stale counter')
        elif fault == 7:
            require(transferred(uv, b, hashes[1], capped=True) ==
                    nlc.digest(packet[1][1][:4096]), 'different capped prefix')
        else:
            require(transferred(uv, b, hashes[1], timeout=True) == encoded[1], 'missing timeout control')
    return dict(control='FE11', hashes=hashes, bytes=packet[0][8:10], faults=['stale', 'cap', 'timeout'])


def order(r, previous):
    require(r[7] <= r[12] <= r[20] and (previous is None or previous[20] <= r[4]),
            'overlapping requests or impossible clean time')


def live(folder, master, model, scene, lines, build, seen, state, records, jobs, files, expect_empty=False):
    outputs, generations, planes, _, fs, selected, rejected = seen
    mode, limit = divmod(state[0], 256)
    n = state[1]
    require((n or expect_empty) and state[3] in (1, 2, 3, 4) and (state[3] == 1) == (n == limit),
            'no complete segment or unclassified stop')
    require(len(jobs) == (0 if mode == 2 else 2*n), 'job count')
    recipe = (folder/'recipe').read_text().split()
    require(len(recipe) == 6 and list(map(int, recipe[1:3])) == [mode, limit]
            and lines.count('  VTIME-AT '+recipe[3]) == 1, 'missing isolated start')
    scheduled = round(float(recipe[3])*1e9)
    receipt = (folder/'receipt.bin').read_bytes()
    require(len(receipt) == 128 and not struct.unpack_from('<I', receipt, 24)[0], 'pending request')
    armed = struct.unpack_from('<I', receipt, 28)[0]
    if armed:
        require(scheduled*48//1000 <= armed < records[0][4], 'wrong command time')
    first = next((s for s in lines if s.startswith('TP ') and ' raw ' in s
                  and int(s.split()[1]) > scheduled), None)
    tick, y, w8 = records[0][1:4]
    require(first and int(first.split()[1])*48//1000 > armed and
            selected[tick][1:] == (y, w8) and generations[selected[tick][0]] == int(first.split()[3]),
            'not the first generation after the requested signal')
    if expect_empty:
        # Distinguish the actual late-arm failure from a missing trace, a
        # partial file, or merely seeing no packets. Never pass a segment.
        require(mode == 4 and limit == 25 and build == 'C1.70' and armed and
                scheduled == 35475000000 and tick == 1064 and w8 == 0xc2d37869 and
                int(first.split()[3]) == 41 and records[0][4] >= int(first.split()[1])*48//1000 and
                n == 0 and state[2:5] == (tick, 3, 0) and not files and not fs and
                tick not in outputs and rejected[tick].startswith('window 8 ') and
                w8 % 128 and ref.side_slot(y) and records[0][0] == 1 and
                not any(records[0][5:]) and not any(map(any, records[1:])),
                'missing initial W8 refusal')
        return dict(arm_ticks=armed, first=int(first.split()[3]), count=tick, w8=hex(w8),
                    published=0, decoded=0, segment='FAIL', target='FAIL', stop=3)
    packets = []
    data = b''
    if mode == 4:
        require(set(files) == {b'PREVIEW NLC'} and state[4] == 1 and not state[5] and
                [k for k, args, count in fs] == ['open47']+['write47']*n+['close47'] and
                fs[0][1][:3] == [0xd100fc00, 0x302, 0x20] and
                all(args[0] == state[6] for _, args, count in fs[1:]) and
                records[0][1] == fs[0][2] and state[7] >= records[n-1][20], 'file lifecycle')
        data = files[b'PREVIEW NLC']
        packets = list(nlc.packets(data))
        require(len(packets) == n, 'incomplete publication')
    else:
        require(not files and not fs and not state[4], 'unexpected file')
    if packets:
        transfers = [(v[2], int(v[6 if v[2] == 'flush47' else 5], 16))
                     for s in lines if s.startswith('FC ') for v in [s.split()]
                     if v[2] in ('write47', 'drain47', 'flush47') and
                     (v[2] != 'write47' or v[4] == 'd2000000') and
                     int(v[6 if v[2] == 'flush47' else 5], 16) >= 2*518400]
        require(transfers == [(kind, h[1]) for h, streams in packets
                              for kind in ('write47', 'drain47', 'flush47')], 'file queue')
    decode = nlc.decoder() if packets else None
    rows, payloads = [], {}
    for i, r in enumerate(records[:n]):
        tick, y, w8 = r[1:4]
        require(r[0] == i+1 and tick in selected and selected[tick][1:] == (y, w8)
                and ref.side_slot(y) and 0x80000000 <= w8 < 0xf1000000 and not w8 % 128
                and tick in outputs and tick not in rejected, 'not a current valid selection')
        row = outputs[tick]
        dev = row['dev']
        fe = generations[dev]
        require(row['full'] and row['y'] == y and dev == selected[tick][0], 'incomplete W2')
        hashes = planes[dev, fe]
        raw_ns = once([int(s.split()[1]) for s in lines if s.startswith('TP ') and
                       s.endswith(' raw '+str(fe))], 'missing RAW')
        require(raw_ns > scheduled and raw_ns*48//1000 > armed, 'pre-start generation')
        order(r, records[i-1] if i else None)
        lifetime(lines, i+1, row, r)
        sample = dict(row, fe=fe, hashes=hashes, request=i+1, raw_ns=raw_ns,
                      ticks=list(r[4:8]), copy_us=(r[7]-r[5])/48,
                      completion_us=(r[20]-r[4])/48)
        if mode != 2:
            encoded = frame_jobs(jobs, i, r, hashes)
            sample.update(compressed=encoded, lengths=[r[36], r[52]],
                          pair_us=(r[46]-r[29])/48, ready_us=(r[14]-r[4])/48,
                          post_us=[(r[j+5]-r[j+3])/48 for j in (24, 40)],
                          queue_us=[(int(jobs[2*i+p]['job'][2])*48//1000-r[29+16*p])/48
                                    for p in (0, 1)],
                          callback_us=[(r[j+6]-r[j+5])/48 for j in (24, 40)])
            if mode == 4:
                require(fs[i+1][1][1:3] == [PACKET, r[13]] and
                        tick <= fs[i+1][2] <= r[21] and not r[18] and r[19] == r[13] and
                        r[14] <= r[15] <= r[16] <= r[17] <= r[20], 'short or foreign write')
                payloads[fe] = decoded(packets[i], r, hashes, encoded, decode)
                sample.update(open_us=(r[16]-r[15])/48, write_us=(r[17]-r[16])/48,
                              span=r[13])
        rows.append(sample)
    if n < limit:
        r = records[n]
        require(r[0] == n+1 and selected[r[1]][1:] == r[2:4], 'unexplained terminal request')
        require(records[n-1][20] <= r[4] and (mode != 4 or r[4] <= state[7]),
                'stop before the last request')
        cause = 2 if r[1] != records[n-1][1]+1 else 3 if not (
            0x80000000 <= r[3] < 0xf1000000 and not r[3] % 128) else 4 if not ref.side_slot(r[2]) else 0
        require(cause == state[3], 'wrong stop cause')
    timing = ref.cadence(rows, lines, build)
    matches = ref.residency(lines, {r['count']: r for r in rows}, selected)
    if packets:
        proofs = samples_many(model, scene, folder, payloads, master=master)
        for row in rows:
            proof = proofs[row['fe']]
            require(proof['status'] == proof['spatial'] == 'PASS' and
                    proof['develop'] == row['dev'] and proof['planes'] == row['hashes'] and
                    all(ref.exercised(v['low_nibble']) for v in proof['components'].values()),
                    'unproved samples')
            row['proof'] = proof
    contiguous = armed > 0 and n >= 3 and all(timing.values()) and len(payloads) == len(packets) == n
    return dict(mode=mode, arm_ticks=armed, scheduled_ns=scheduled, requested=limit,
                stop=state[3], file_sha256=nlc.digest(data) if packets else None,
                frames=rows, timing=timing, published=len(packets), decoded=len(payloads),
                other_w8=[r['fe'] for r in rows if not matches[r['count']]],
                segment='PASS' if contiguous else 'FAIL',
                target='PASS' if contiguous and n == limit else 'FAIL')


def audit(folder, master, seals, archive=None, model=None, scene=None, expect_empty=False):
    lines, image, cfg, state, records = witnesses(folder, master, seals)
    jobs = transactions(lines)
    for job in jobs:
        if 'out' in job:
            _, _, t, a, n, _ = job['out']
            require(lines.count(f'N48 range {t} {int(a, 16)} {n} 0 1') == 1, 'no successful encoded store')
    seen = ref.frames(lines, folder, image, cfg['build'])
    files = ref.root_files(folder/'card.img', nlc=True)
    if state[0] >> 8 == 1:
        require(not expect_empty, 'not a live arm')
        result = control(folder, archive, state, records, lines, jobs, files, seen[4])
    else:
        result = live(folder, master, model, scene, lines, cfg['build'], seen,
                      state, records, jobs, files, expect_empty)
    return dict(result, build=cfg['build'], exit=cfg['qemu_exit'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('master', type=Path)
    parser.add_argument('--seals', nargs=4, required=True, help='points.log, witness.bin, inputs.sha, boot.sha')
    parser.add_argument('--expect-empty', action='store_true',
                        help='require initial W8 refusal in the late C1.70 arm (segment FAIL)')
    parser.add_argument('--archive', type=Path)
    parser.add_argument('--model', type=Path)
    parser.add_argument('--scene', type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(**vars(args)), sort_keys=True))


if __name__ == '__main__':
    main()
