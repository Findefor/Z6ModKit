"""Direct preview evidence: separately check firmware profile, model bytes and FAT."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct

from check_nikon_cold import require
import check_nikon_direct_color as color
import run_nikon_ddc as ddc
import relink_nikon_route47_preview as preview


PLANE = 2880*1080
PILOT = 'c779b54f280f58fc7200d3af7a5deffc3a44de6396e213a07d52d4c70f155d76'
PILOT_SELECTOR = '3fc0e7d5dacd2054e953b5328bf82e641f247e29494b4e74f074b2887aa9cadb'
GUEST = {
    'C1.70': '4c8698093eeaf8fb34e73f8158ee81b69d111a6f8dbc58354d17a20d034bd005',
    'C1.62': '65193f6fd52b5506767a3bfbcfab4d7734241d209aee2d70e2fb5af863757330',
}


TASKS = {
    'ram': ('57ff3c8ad72351547628772dddf0fbdf37975c97609496c9137807ecd4dafb63',
            'd40ae3ff3ae27b871bcd632d320b4a5166bc841e7c01e6056250041228d105dd'),
    'burst': ('1360d98a62530af96d7514808350b0aa41dfeca3217142e420e70940dcb4e920', None),
    'pool': ('359a3598783a5b2b0cb897d53cc7d71e70b52b5178d878eb4701fd080259808e',
             'de8339102c820ee9cd98ffdb44e624baf6d80d24278e1aa6e3b5391dcb2fc5d9'),
}
KEYS = ('v@20,m@24,left@25,down@25.6,down@26.2,right@26.8,right@27.4,up@28,'
        'left@28.6,right@29.2,up@29.8,ret@30.4,left@31,m@31.6')


def recipe(folder, cfg, n, alignment):
    run = (folder/'run.json').read_bytes()
    require(sha256(run).hexdigest() == cfg['final']['run.json'], 'unsealed key schedule')
    observed = json.loads(run)
    require(observed['keys'] == KEYS and observed['case'] == 'record' and
            all(observed[k] == cfg[k] for k in ('master', 'build', 'pin')) and
            cfg['end_at'] == (45 if n == 100 else 39), 'different recipe or REC key')
    lane = cfg['build'].replace('C', '').replace('.', '')
    kind = 'burst' if alignment else 'ram' if n == 3 else 'pool'
    expected = TASKS[kind][int(lane == '162')]
    # Manifest binding, not permission to read arbitrary files named by the manifest.
    names = [entry.split(maxsplit=1) for entry in (folder/'inputs.sha').read_text().splitlines()]
    require(expected and [digest for digest, path in names
                          if Path(path).parts[-2:] == (lane+'-'+kind, 'frame.bin')] == [expected],
            'missing or wrong guest task pin')


def receipt(folder, n, ticks, skipped, alignment):
    raw = (folder/'receipt.bin').read_bytes()
    names = [entry.split(maxsplit=1) for entry in (folder/'boot.sha').read_text().splitlines()]
    require(len(raw) == 128 and [digest for digest, path in names if Path(path).name == 'receipt.bin']
            == [sha256(raw).hexdigest()], 'missing or changed guest receipt')
    pending, done, last, first, source, destination = struct.unpack_from('<6I', raw, 24)
    require((pending, done, first, last) == (0, n, ticks[0], ticks[-1]) and
            source == sum(v['cause'] == 'source' for v in skipped.values()) and
            destination == sum(v['cause'] == 'destination' for v in skipped.values()) and
            len(skipped) == source+destination == last-first+1-n, 'unaccounted guest ticks')
    require(not alignment or (source, destination) == (2, 5), 'changed alignment control')


def residency(lines, outputs, selected):
    """Check selected W8 against both real VF stores. Never infer a read from a match."""
    stores = {}
    for line in lines:
        if line.startswith('VF ') and ' store ' in line:
            _, t, _, dev, slot, y, c, pitch, width, ny, nc = line.split()
            stores.setdefault(int(dev), []).append((int(t), int(slot), int(y, 16), int(c, 16),
                                                    int(pitch), int(width), int(ny), int(nc)))
    matches = {}
    for tick, row in outputs.items():
        pair = stores.get(row['dev'], [])
        base = selected[tick][2]
        require(len(pair) == 2 and [s[1] for s in pair] == [0, 1] and
                all(t < row['t'] and c == y+3024*1130 and (p, w, ny, nc) == (3024, 2014, 1130, 565)
                    for t, _, y, c, p, w, ny, nc in pair), 'incomplete W8 store history')
        matches[tick] = base in (pair[0][2], pair[1][2])
    return matches


def root_files(card, *, nlc=False):
    """FAT32 root, exact-length chains and independent allocation checks (menu media contract)."""
    with card.open('rb') as image:
        def read(offset, length):
            image.seek(offset)
            data = image.read(length)
            require(len(data) == length, 'short FAT read')
            return data

        def word(data, offset, length=4):
            return int.from_bytes(data[offset:offset+length], 'little')

        mbr = read(0, 512)
        base = word(mbr, 454)*512
        require(base == 4194304 and mbr[510:] == b'\x55\xaa', 'wrong partition')
        boot = read(base, 512)
        cluster = 512*boot[13]
        start = base + 512*word(boot, 14, 2)
        span = 512*word(boot, 36)
        require(word(boot, 11, 2) == 512 and boot[16] == 2 and cluster
                and 0 < span < 16*1024**2, 'wrong FAT geometry')
        fat = read(start, span)
        require(fat == read(start+span, span), 'different FAT copies')
        data = start + 2*span
        used = set()

        def chain(number):
            # EOC is a link value, never a valid starting cluster.
            require(2 <= number < span//4, 'invalid initial FAT cluster')
            while number < 0xffffff8:
                require(2 <= number < span//4 and number not in used, 'invalid or shared FAT cluster')
                used.add(number)
                yield read(data+(number-2)*cluster, cluster)
                number = word(fat, 4*number) & 0xfffffff

        def directory(number):
            entries = {}
            ended = False
            for block in chain(number):
                # 00 ends the names, not the directory allocation. Still
                # reserve every cluster and check for cycles and aliases.
                if ended:
                    continue
                for offset in range(0, cluster, 32):
                    row = block[offset:offset+32]
                    if not row[0]:
                        ended = True
                        break
                    if row[0] != 0xe5 and not row[11] & 8:
                        require(row[:11] not in entries, 'duplicate FAT entry')
                        entries[row[:11]] = row
            return entries

        def first(row):
            return word(row, 26, 2) | (word(row, 20, 2) << 16)

        def walk(number, root=True):
            for key, row in directory(number).items():
                if key.rstrip() in (b'.', b'..'):
                    continue
                require(not key.upper().endswith(b'MOV'), 'unexpected movie on card')
                if row[11] & 16:
                    yield from walk(first(row), False)
                else:
                    yield key, row, root

        files = {}
        for key, row, root in walk(word(boot, 44)):
            length = word(row, 28)
            relevant = root and key.endswith(b'NLC' if nlc else b'BIN')
            require(not nlc or not key.upper().endswith(b'NLC') or relevant, 'non-root NLC')
            limit = 100*((6 << 20)+4096) if nlc else 2*PLANE
            require(not relevant or length <= limit, 'oversize card file')
            contents = bytearray()
            for chunk in chain(first(row)) if first(row) else ():
                require(length > 0, 'extra cluster')
                if relevant:
                    contents.extend(chunk[:length])
                length -= min(length, len(chunk))
            require(not length, 'short file')
            if relevant:
                files[key] = bytes(contents)
        return files


def identify(outputs, rejected, tick, y):
    if tick in outputs:
        require(tick not in rejected and outputs[tick]['y'] == y, 'contradictory output')
        return outputs[tick], 'FRESH'
    # Never promote an older exact payload into an observation of this generation.
    prior = [k for k, r in outputs.items() if k < tick and r['y'] == y]
    require(tick in rejected and prior and rejected[tick].startswith('window '),
            'missing acceptance or first failure')
    return outputs[max(prior)], 'STALE'


def verify_frame(data, record, row, hashes, *, stale=False):
    require(len(data) == 2*PLANE and record[0] == 7 and record[11] == PLANE and
            record[12] < 2**31 and record[13:18] == (0, PLANE, 0, PLANE, 0), 'write or close incomplete')
    require(record[1] == record[9] and record[2] == record[10] == row['y'] and
            record[3:7] == (0x33b900, 2880, 2880, 0x4380780) and record[7] & 1,
            'different or changing selected buffer')
    require((row['count'] < record[1] if stale else row['count'] == record[1]) and row['y']+0x33b900 == row['c'] and row['full'],
            'not the observed W2 or incomplete chroma')
    parts = [sha256(data[i:i+PLANE]).hexdigest() for i in (0, PLANE)]
    require(parts == hashes and parts[0] != parts[1], 'changed plane between tap, copy and file')
    return parts


def frames(lines, folder, image, build):
    count = 0
    accepted = set()
    current = None
    profiles, outputs, planes, generations, guest = {}, {}, {}, {}, []
    active = None
    tick = None
    widths, selected, rejected = {}, {}, {}
    for line in lines:
        v = line.split()
        if line.startswith('TP ') and v[2] == 'iip':
            count += 1
            tick = int(v[1])
            active = None
        elif line.startswith('BY fe '):
            g, d, mask, used, compared, errors = map(int, v[2:])
            require(mask == 15 and used in (1, 2, 4, 8) and compared == 3435200 and
                    not errors and d not in generations, 'different or missing FE bytes')
            generations[d] = g
        elif line.startswith('VF ') and v[2] == 'job':
            g = int(v[3])
            regs = (folder/f'regs-{g}.bin').read_bytes()
            require(list(map(int, v[4:12])) == [0, 3040, 12, 4, 4, 2014, 1130, 3024]
                    and g not in profiles and sha256(regs).hexdigest() == v[12],
                    'mismatched wide registers')
            status, details = color.fingerprint(regs, image, build, 'nlog')
            require(status == 'nlog', 'incomplete N-Log profile')
            profiles[g] = details['digest']
        elif line.startswith('D47 plane '):
            g, d, p = map(int, v[2:5])
            store = planes.setdefault((d, g), [])
            require(p == len(store) < 2, 'duplicate or misordered precision plane')
            store.append(v[5])
        elif line.startswith('R47 take '):
            active = None
            if v[3] == '0' and v[5] == '0':
                require(int(v[2]) == tick, 'unpaired take')
                active = (int(v[9]), int(v[12], 16))
                require(count not in selected, 'ambiguous scheduled row')
                selected[count] = (*active, int(v[18], 16))
        elif line.startswith('R47 path 54 1 2 ') and active:
            require(v[5:7] == ['8', '0'] and count not in accepted and count not in rejected,
                    'wrong window source or repeated acceptance')
            accepted.add(count)
        elif line.startswith('R47 path 54 0 ') and active:
            require(count not in rejected and count not in accepted, 'contradictory rejection')
            rejected[count] = ' '.join(v[7:])
        elif line.startswith('D47 emit '):
            require(active == (int(v[2]), int(v[3], 16)) and current is None, 'wrong emit')
            current = (int(v[3], 16), int(v[4], 16))
        elif line.startswith('R47 run ') and v[3:5] == ['54', '2'] and active:
            dev, y = active
            c = int(v[7], 16)
            require(count in accepted and count not in outputs and int(v[2]) == tick and int(v[6], 16) == y
                    and int(v[5]) == 0 and c-y == 0x33b900, 'wrong W2 geometry')
            shape = tuple(map(int, v[8:15]))
            widths[str(shape)] = widths.get(str(shape), 0)+1
            full = shape == (2880, 1080, 2880, 2880, 1080, 1080, 0)
            if full:
                require(current == (y, c) and dev in generations and generations[dev] in profiles,
                        'not a fresh prequantization tap')
            else:
                # A guard can reject every store *after* the software emit.
                # Preserve the zero-row observation; never count it as a valid copy.
                require(current is None or (current == (y, c) and
                        shape == (2880, 1080, 2880, 2880, 0, 0, 0)), 'partial precision write')
            outputs[count] = dict(count=count, t=tick, y=y, c=c, dev=dev, full=full)
            current = None
        elif line.startswith('FC ') and v[2] in ('open47', 'write47', 'close47') and v[-1].startswith('d1004'):
            guest.append((v[2], [int(x, 16) for x in v[3:7]], count))
    require(profiles and set(profiles) == set(generations.values()) == set(range(1, len(profiles)+1))
            and current is None and len(generations) == len(profiles), 'incomplete FE series')
    return outputs, generations, planes, widths, guest, selected, rejected


def exercised(histogram):
    """Live-gamut coverage, not an assertion that the chart emits every code."""
    values = [i for i, count in enumerate(histogram) if count]
    return (len(histogram) == 16 and len(values) >= 2 and
            all({bool(i & bit) for i in values} == {False, True} for bit in (1, 2, 4, 8)))


def side_slot(y):
    start, stride = 0xeaa20000, 2 * 0x33b900
    return y in range(start, start+6*stride, stride)


def gaps(taken, selected, rejected, outputs):
    """Independently enumerate every omitted display tick, without closing up time."""
    missing = {}
    seen = set(taken)
    require(len(seen) == len(taken), 'duplicate tick')
    for tick in range(taken[0], taken[-1]+1):
        require(tick in selected, 'missing tick between guest copies')
        if tick not in seen:
            dev, y, w8 = selected[tick]
            require(tick in rejected or tick in outputs, 'missing resolution of skipped turn')
            cause = ('source' if not (0x80000000 <= w8 < 0xf1000000 and w8 % 128 == 0) else
                     'destination' if not side_slot(y) else 'other')
            missing[tick] = dict(cause=cause, dev=dev, y=y, w8=w8, refusal=rejected.get(tick))
    return missing


def cadence(rows, lines, build):
    """The measured 25p chart alternates these two virtual intervals.

    Test independent clocks, not only file numbering or relative age.
    This is a fixture criterion, not a tolerance for camera timing.
    """
    raw = {}
    for line in lines:
        if line.startswith('TP ') and line.split()[2] == 'raw':
            _, ns, _, fe = line.split()
            require(int(fe) not in raw, 'duplicate RAW clock')
            raw[int(fe)] = int(ns)
    require(rows and all(r['fe'] in raw for r in rows), 'missing RAW clock')
    latency = {'C1.70': 34803328, 'C1.62': 35043328}[build]
    pairs = list(zip(rows, rows[1:]))
    return dict(
        generation=all(b['fe'] == a['fe']+1 for a, b in pairs),
        capture=all(b['count'] == a['count']+1 for a, b in pairs),
        phase=all(r['t']-raw[r['fe']] == latency for r in rows),
        interval=all(b['t']-a['t'] == raw[b['fe']]-raw[a['fe']] and
                     b['t']-a['t'] in (40002224, 39989168) for a, b in pairs),
        distinct=all(len({r['hashes'][p] for r in rows}) == len(rows) for p in (0, 1)),
    )


def audit(folder, master, monitor, seals, *, pilot=False, model=None, scene=None, alignment=False):
    cfg = json.loads((folder/'fixture.json').read_text())
    image = master.read_bytes()
    build = cfg['build']
    require(monitor == (PILOT if pilot else preview.EXPECTED), 'not the pinned monitor')
    require(ddc.host_status(cfg) == 'PASS' and cfg['binary'] == monitor and cfg['pin'] == ddc.full.PIN and
            sha256(image).hexdigest() == cfg['master'] == ddc.full.MASTERS[build] and cfg['arm'] == 'sham'
            and cfg['medium'] == 'record' and dict(cfg['settings'])[0xc02] == 5, 'foreign or incomplete boot')
    require(not any(k.endswith('.MOV') for k in cfg['final']), 'not a direct boot')
    raw_log, witness = [(folder/n).read_bytes() for n in ('points.log', 'witness.bin')]
    require([sha256(v).hexdigest() for v in (raw_log, witness)] == list(seals), 'changed trace or guest witness')
    lines = raw_log.decode().splitlines()
    require(json.loads(lines[-1]) == cfg and lines.count('  VTIME-END') == 2 and
            not any('VTIME-ERROR' in s or ' sync ' in s or ' nal ' in s for s in lines), 'unexpected AVC or exit')
    lines = lines[lines.index('Case: '+build+' record')+1:]
    index = int(build == 'C1.62')
    selector = PILOT_SELECTOR if pilot else preview.SELECTORS[index]
    require([s for s in lines if s.startswith('D47 preview ')] ==
            [f'D47 preview {index} {GUEST[build]} {selector}'] and
            any(s.startswith('MC40 factory ') and s.split()[4:5] == ['15'] and
                s.split()[6:8] == ['5', '10000'] for s in lines), 'missing guest preview')
    ddc_bytes = (folder/'ddc.jsonl').read_bytes()
    require(sha256(ddc_bytes).hexdigest() == cfg['final']['ddc.jsonl'], 'changed DDC')
    states = [json.loads(v)[2] for v in ddc_bytes.splitlines()]
    require(states and all(not (s['sink'] or s['0x3300'] or s['0x1688'] or s.get('phase')) for s in states) and
            [states[-1][k] for k in ('0x161e', '0x1620')] == [1, 5], 'not isolated FHD25 preview')
    outputs, generations, planes, widths, guest, selected, rejected = frames(lines, folder, image, build)
    files = root_files(folder/'card.img')
    n = len(witness)//128-1
    require(len(witness) == 128*(n+1) and n in (3, 25, 100), 'unexpected request count')
    recipe(folder, cfg, n, alignment)
    records = [struct.unpack_from('<20I', witness, 128*i) for i in range(1, n+1)]
    result = dict(build=build, jobs=len(generations), widths=widths, frames=[], exits=cfg['qemu_exit'])
    if pilot:
        require(n == 3 and not files and all(r[0] == 7 and not r[11] and not r[14] for r in records)
                and [x[0] for x in guest] == ['open47', 'write47', 'close47']*3
                and all(g[1][2] == 64 for g in guest[1::3]), 'changed negative control')
        return result
    from check_nikon_route47_samples import samples_many
    require(len(files) == n and [x[0] for x in guest] == ['open47', 'write47', 'write47', 'close47']*n,
            'missing guest FS operations')
    if alignment:
        require(build == 'C1.70' and n == 25, 'not the alignment negative control')
        result['failed'] = []
    payloads = {}
    for i, record in enumerate(records):
        key = ('FRAME%03dBIN' % (i+1)).encode()
        require(key in files, 'missing direct file')
        data = files[key]
        tick = record[1]
        fs = guest[4*i:4*i+4]
        require(fs[0][1][:3] == [0xd100fc00, 0x302, 0x20] and
                all(x[1][0] == record[12] for x in fs[1:]) and
                [x[1][1:3] for x in fs[1:3]] == [[0xd1800000+j*PLANE, PLANE] for j in range(2)]
                and tick == fs[0][2] <= fs[-1][2] <= record[18], 'foreign FD, buffer, length or clock')
        require(tick in selected and selected[tick][1] == record[2] and
                (n == 3 or selected[tick][2] == record[19]), 'wrong scheduled row')
        if alignment and i+1 in (4, 11):
            bad = outputs[tick]
            expected = planes[bad['dev'], generations[bad['dev']]]
            observed = [sha256(data[j:j+PLANE]).hexdigest() for j in (0, PLANE)]
            require(len(data) == 2*PLANE and bad['y'] == record[2] and
                    record[0] == 7 and record[13:18] == (0, PLANE, 0, PLANE, 0) and
                    record[1:3] == record[9:11] and observed != expected,
                    'not the closed corrupted-file counterexample')
            result['failed'].append(dict(file=i+1, tick=tick, y=bad['y'], w8=selected[tick][2],
                                         full=bad['full'], status='FAIL'))
            continue
        require(alignment or side_slot(record[2]), 'not in the observed six-slot SIDE interval')
        row, status = identify(outputs, rejected, tick, record[2])
        dev = row['dev']
        g = generations[dev]
        require(g not in payloads and dev <= selected[tick][0], 'repeated generation or future input')
        hashes = verify_frame(data, record, row, planes[dev, g], stale=status == 'STALE')
        result['frames'].append(dict(row, fe=g, hashes=hashes, request=tick, status=status,
                                     reason=rejected.get(tick), target=selected[tick][0]))
        payloads[g] = data
    if alignment:
        require([(v['file'], v['y'], v['full']) for v in result['failed']] ==
                [(4, 0xef5a6a00, True), (11, 0xc2d36f80, False)], 'changed negative examples')
    require(all(a['fe'] < b['fe'] and a['t'] < b['t'] for a, b in zip(result['frames'], result['frames'][1:]))
            and all(len({r['hashes'][p] for r in result['frames']}) == len(payloads) for p in (0, 1)), 'reused image')
    proofs = samples_many(model, scene, folder, payloads, master=master)
    for row in result['frames']:
        proof = proofs[row['fe']]
        require(proof['status'] == proof['spatial'] == 'PASS' and proof['develop'] == row['dev'] and
                proof['planes'] == row['hashes'] and all(exercised(v['low_nibble'])
                for v in proof['components'].values()), 'unproved samples, spatial or low bits')
        row['proof'] = proof
    # This is an address comparison at selection, not W8 payload attribution.
    copied = {r['count']: outputs[r['count']] for r in result['frames'] if r['status'] == 'FRESH'}
    same_w8 = residency(lines, copied, selected)
    result['other_w8_fe'] = [r['fe'] for r in result['frames']
                             if r['status'] == 'FRESH' and not same_w8[r['count']]]
    result['fresh'] = sum(r['status'] == 'FRESH' for r in result['frames'])
    result['all_fresh'] = 'PASS' if result['fresh'] == n else 'FAIL'
    result['span'] = records[-1][1]-records[0][1]+1
    if n > 3:
        result['outside_pool'] = [i+1 for i, record in enumerate(records) if not side_slot(record[2])]
        result['skipped'] = gaps([r[1] for r in records], selected, rejected, outputs)
        receipt(folder, n, [r[1] for r in records], result['skipped'], alignment)
        complete = not result['skipped'] and result['fresh'] == n
        timing = cadence(result['frames'], lines, build)
        result['continuous'] = 'PASS' if complete and all(timing.values()) else 'FAIL'
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('master', type=Path)
    parser.add_argument('--monitor', required=True)
    parser.add_argument('--seals', nargs=2, required=True, help='points.log then witness.bin')
    parser.add_argument('--alignment-control', action='store_true',
                        help='require both known failures; no all-fresh verdict')
    parser.add_argument('--pilot', action='store_true', help='check the idle-context negative only')
    parser.add_argument('--model', type=Path)
    parser.add_argument('--scene', type=Path)
    args = parser.parse_args()
    require(not (args.pilot and args.alignment_control), 'conflicting controls')
    require(args.pilot or (args.model and args.scene), 'missing sensor inputs')
    report = audit(args.folder, args.master, args.monitor, args.seals, pilot=args.pilot,
                   model=args.model, scene=args.scene, alignment=args.alignment_control)
    print(json.dumps(report, sort_keys=True))


if __name__ == '__main__':
    main()
