"""Audit one sealed menu/REC preview trace. No skipped packets or synthesized job IDs."""
import argparse
import json
from pathlib import Path
import struct

from check_nikon_cold import require
import check_nikon_lifecycle49 as history
import check_nikon_movie49_epochs as epochs
import check_nikon_nef48 as nef
import check_nikon_menu as ui45
import check_nikon_nlc48 as nlc
import check_nikon_route47_direct as direct
from check_nikon_route47_samples import samples_many

OLD_MODEL = '9a33f78cceca02757515dd36340bdc8864813fc750c077f6360e902f25b0ed36'
ALL_SLOTS = '399df9233357f1682eebe726310935967cce4f55816b3e2df6b2bffe9eee7af1'
MONITOR = 'ee6685a5bceee0ee07319c170eb48e240fb5272008e43da0cb230dfffe77aecb'
OBSERVER = '6cc052ee974a972670af154758f4bdea7bf4f9cd324aec3046a6353bb2ee9733'
ABI = {
    'C1.62': '162 9a5d9b044c25dfa50c3eed1619545466962c6cce69b1df35f10dcf97f567de5e 7103496d45235a1d52c43e5985717b5d31e0c8c8ec0982caa90dd8238e302750',
    'C1.70': '170 a934a7d1cbbf1258461ece5e4a5255ef1a6a8986085c72e7be084d4a81be53e1 7ad1ead59cbd04d5353887f6eea75f26e817c81a7dd58e0cab124e871ebd5224',
    '170R': '170 81d8c4badbfb300fa28669f9108885116433e62737769a67ed2bbb6b3d9f5ff4 65a0b64d322845eacd0b13efc47efaceb26481df55e8056d8ed6d6607c726e1c',
}
# The command schedule and guest are independently pinned, not inferred from the file.
NORMAL = ',r@35.4,r@35.56,r@36.8,r@37.92'
LONG = ',r@35,r@39.12'
OFF = ',m@39.5,left@40.1,right@40.7,right@41.3,down@41.9,ret@42.5,left@43.1,m@43.7'
TRACE50 = '600b830e5e6e383730a165f4cbe1d8475366fff518808c106b6aca70e866d7f6'
WATCH50 = '90cdfe76c599f3227f1485ac7f715848fdb322ae1eb2292cd8d8928054c10803'
RING170 = 'cbe35bc088e7bec6a5437a13cf2be4e2a18bb5310342a41e92c35373c7b924b8'
RING162 = '9b6b3f46c0c1b0a27848197f537f5d8b2d631b71ac248f7f4d4e23d64727a98b'
BOUNDARY = {'170N99': 99, '170N101': 101, '162N100': 100, '162N101': 101}
RUNS = {
    '162N101': ('C1.62', RING162, ',r@35,r@39.16', OFF),
    '170N99': ('C1.70', RING170, ',r@35,r@39.08', OFF),
    '162N100': ('C1.62', RING162, LONG, OFF),
    '170N101': ('C1.70', RING170, ',r@35,r@39.16', OFF),
    '162Long': ('C1.62', '81589c04e1996c3ebfe2be1770402c7daee0d63a879566847a787687fe5ba61c', LONG, OFF),
    '170Long': ('C1.70', 'fd21ccc55fe6b3075a3626ddf3e72cb9fad01477d46a2c9598fdb9cc5b414db0', LONG, OFF),
    '162U': ('C1.62', '81589c04e1996c3ebfe2be1770402c7daee0d63a879566847a787687fe5ba61c', NORMAL, OFF),
    '170U': ('C1.70', 'fd21ccc55fe6b3075a3626ddf3e72cb9fad01477d46a2c9598fdb9cc5b414db0', NORMAL, OFF),
    '170T': ('C1.70', 'fd21ccc55fe6b3075a3626ddf3e72cb9fad01477d46a2c9598fdb9cc5b414db0', NORMAL, OFF),
    '170S': ('C1.70', 'bd22ecef7986677070e37d0aa011179941c988c1dc3104ca3694620559cfebba', NORMAL, OFF),
    '170R': ('C1.70', '4970d559c93b66f32ce9580bf782ae95d06c035e7fcab5d05d4e005fee3ffcd8', NORMAL, OFF),
}


def panels(folder, lines, keys, build):
    ui45.keys(lines, keys)
    for t, expected, count in [(30300, 0, 6), (30900, 1, 7), (42900, 0, 10)]:
        row = nef.once([s for s in lines if s.startswith(f'PANEL45 {t} ')], 'missing screen')
        pixels = (folder/f'screen-{t}.ppm').read_bytes().split(b'\n', 3)
        text = (folder/f'screen-{t}.txt').read_bytes()
        require(len(pixels) == 4 and len(pixels[3]) == 1024*682*3 and
                row.split()[2:] == [nlc.digest(pixels[3]), nlc.digest(text)], 'unbound screenshot')
        words = [[int(v, 16) for v in s.split()] for s in text.decode().splitlines()]
        require(words[5] == [expected, count] and words[6] ==
                sum(ui45.expected_events(int(build == 'C1.62'))[:count], []), 'menu receipt')
        if t == 30300:
            ui45.verify_screen(words, t, int(build == 'C1.62'), row.split()[2])
        else:
            panel = {30900: '149e6928348cc6fb381b55f46450fc42608b753bcaee9a92a79f63b7dc09ef9a',
                     42900: '2620ff7b47cb68943452c3b0356369ded536cfedbdca0edf11f1711d453d68f4'}
            require(row.split()[2] == panel[t], 'wrong visible 25p On/Off')
            require(words[2][0] == 0xfd0002 and words[1][2] == 2, 'not on parent page')


def sealed(folder, master, seal):
    data = (folder/'seals.sha').read_bytes()
    require(nlc.digest(data) == seal, 'untrusted run')
    pairs = [s.split(maxsplit=1) for s in data.decode().splitlines()]
    require([Path(p).name for h, p in pairs] ==
            ['points.log', 'witness.bin', 'receipt.bin', 'inputs.sha', 'boot.sha', 'recipe']
            and nlc.digest((folder/'recipe').read_bytes()) == pairs[5][0], 'mixed recipe')
    recipe = (folder/'recipe').read_text().split()
    require(recipe[0] in RUNS, 'unknown contract')
    lane, guest, presses, off = RUNS[recipe[0]]
    control = recipe[0] == '170R'
    monitor = OLD_MODEL if control else MONITOR if recipe[0] in ('170T', '170S') else ALL_SLOTS
    if recipe[0] in BOUNDARY or folder.name in BOUNDARY:
        require(recipe[0] == folder.name, 'different counter contract')
        n = BOUNDARY[recipe[0]]
        model = 'trace' if n == 101 else 'allslots'
        require(recipe == [folder.name, 'ring', model, str(n)], 'mixed counter experiment')
        if model == 'trace':
            monitor = TRACE50
    keys = direct.KEYS + presses + off

    def pins(build, _):
        require(build == lane, 'wrong guest version')
        return [('menu.bin', guest), ('n48.so', WATCH50 if monitor == TRACE50 else OBSERVER)]

    lines, image, cfg, witness, _ = nef.preview_boot(
        folder, master, [pairs[i][0] for i in (0, 1, 3, 4)], monitor=monitor, pins=pins, keys=keys)
    for name in ('ui.bin', 'completion.bin', 'screen-30900.txt', 'screen-42900.txt'):
        bound = [s.split(maxsplit=1) for s in (folder/'boot.sha').read_text().splitlines()]
        require([h for h, p in bound if Path(p).name == name] == [nlc.digest((folder/name).read_bytes())],
                'changed '+name)
    require([s for s in lines if s.startswith('CARD49 ')] == ['CARD49 '+history.CARD] and
            [s for s in lines if s.startswith('ABI49 ')] == ['ABI49 '+ABI['170R' if control else lane]], 'wrong FAT or binding')
    lines = [s for s in lines if not s.startswith(('T49 ', 'G49 ', 'L49 ', 'U49 '))]
    times = [round(float(s)*1000) for s in presses.split(',r@')[1:]]
    init = nef.once([s.split() for s in lines if s.startswith('INIT45 ')], 'initializer count')
    require(init[1:3] == [lane[1:].replace('.', ''), guest], 'changed running guest')
    panels(folder, lines, keys, lane)
    require([s for s in lines if s.startswith('expeed6.keys: movie-record ')] ==
            [f'expeed6.keys: movie-record {k} at {(t+dt)/1000:.3f} s'
             for t in times for k, dt in [('down', 0), ('up', 100)]], 'REC edges')
    return lines, image, cfg, witness, times


def cadence_list(data, lines, build):
    """Observe the original calls, including the negative BODY control."""
    n, frame, cfg, pool = struct.unpack_from('<4I', data, 16)
    old = build == 'C1.62'
    require(n == 1 and frame and cfg and pool == (0xc235b6c0 if old else 0xc235e300),
            'wrong SIDE invocation')
    calls = [s.split() for s in lines if s.startswith('FC ') and s.split()[2:4] == ['list49', '5']]
    factors = [s.split() for s in lines if s.startswith('FC ') and s.split()[2] == 'factor49' and s.split()[14] == '5']
    body = 0xc235b4f0 if old else 0xc235e130
    require([[int(x, 16) for x in v[3:7]] for v in calls] == [[5, 2, 6, body], [5, 5, 6, pool]]
            and [v[3] for v in factors] == ['1', '1'], 'not the original period-one list')
    starts = [s.split() for s in lines if s.startswith('P49 ') and ' start49 ' in s]
    require(any(v[3] == f'{frame:x}' and v[5] == '15' and v[8:12] == [f'{cfg:x}', '5', '6', '10000']
                for v in starts), 'unbound setup')


def completions(data, lines, seen, *, after_close=None, before_arm=0):
    outputs, generations, _, _, _, selected, rejected = seen
    magic, enabled, n = struct.unpack_from('<3I', data)
    require(len(data) == 0x9000 and (magic, enabled) == (0x514c4142, 1) and 0 < n <= 512,
            'lost wait history')
    queues = [struct.unpack_from('<4I', data, offset) for offset in (256, 720)]
    require(all(got > 0 and 0 <= sent-got <= 4 and not fault
                for sent, got, fault, empty in queues), 'unpaired queue')
    records = list(struct.iter_unpack('<16I', data[4096:]))[:n]
    stamps = []
    for i, line in enumerate(lines):
        if line.startswith('P49 ') and ' resume49 ' in line and line.split()[5] == '15':
            v = line.split()
            r = lines[i+1].split()
            require(r[2:4] == ['resume49', '1'], 'not a returned wait')
            stamps.append((int(v[1]), [int(x, 16) for x in v[3:]], int(r[7], 16), int(r[9], 16)))
    require(len(stamps) == n, 'unreported job')
    for i, (a, (ns, v, work, frame)) in enumerate(zip(records, stamps)):
        tick = a[1]
        if after_close is not None and ns*48//1000 > after_close and a[7] > after_close:
            require(a[0] == i+1 and a[2] == v[0] == frame and a[3] == v[1] and a[10] == work and
                    a[7] <= ns*48//1000, 'unbound post-close event')
            continue
        require(a[0] == i+1 and a[2] == v[0] == frame and a[3] == v[1] and a[10] == work and
                a[11] == v[4] and a[13] == v[5] and a[14] == v[8] == 0x10000 and
                a[15] == v[6] == 5 and a[5:7] == (0x80800000, 1) and a[4] & a[5] == 0x00800000
                and 0 <= ns*48//1000-a[7] < 40*48000, 'wrong work, wake, profile or clock')
        require(tick in selected and selected[tick][1:] == a[8:10], 'unbound completion')
        # A returned Nikon wait is not a successful write. Account for an
        # explicit rejected preview before the pre-arm bank rotation; do
        # not bridge any gap in raw, tick or work numbers even there.
        if tick in rejected:
            require(i < before_arm and not history.valid(a[9]) and
                    rejected[tick].startswith('window 8 outside DRAM') and tick not in outputs,
                    'rejected frame in active interval')
        else:
            require(tick in outputs and outputs[tick]['full'] and
                    outputs[tick]['t']*48//1000 < a[7], 'unbound completion')
        if i:
            prev = records[i-1]
            require(tick == prev[1]+1 and a[3] == prev[3]+1 and
                    generations[selected[tick][0]] == generations[selected[prev[1]][0]]+1 and
                    prev[7] < a[7] and (tick in rejected or prev[7] < outputs[tick]['t']*48//1000),
                    'nonconsecutive job')
    return records, queues


def menu(folder, build, times):
    receipt = (folder/'receipt.bin').read_bytes()
    require(struct.unpack_from('<II', receipt) == (0, 10), 'menu did not return Off')
    choices = [struct.unpack_from('<7I', receipt, 8+28*i) for i in range(10)]
    require([list(r) for r in choices] == ui45.expected_events(int(build == 'C1.62')), 'wrong menu action')
    for t, expected in ((30900, [1, 7]), (42900, [0, 10])):
        words = (folder/f'screen-{t}.txt').read_text().splitlines()[5].split()
        require([int(w, 16) for w in words] == expected, 'wrong displayed menu state')
    ui = list(struct.iter_unpack('<16I', (folder/'ui.bin').read_bytes()))
    count, old, restored, status, calls, error, banks, total = ui[0][:8]
    require(0 < count < 256 and old == restored == {'C1.70': 0x1024736f, 'C1.62': 0x10247233}[build]
            and not status and calls and not error and not banks and 0 < total <= BOUNDARY.get(folder.name, 100), 'unclean menu exit')
    events = ui[1:1+count]
    edges = [r for r in events if r[0] == 10]
    require(len(edges) == len(times) and all(0 <= r[1]-t*48000 < 480000
            for r, t in zip(edges, times)), 'wrong button or clock')
    require(all(a[1] <= b[1] for a, b in zip(events, events[1:])), 'UI order')
    return events, total


def sessions(events, rows, targets):
    pos = 0
    for clip, target in enumerate(targets, 1):
        chunk = []
        while pos < len(events):
            event = events[pos]
            pos += 1
            chunk.append(event)
            if event[0] == 22:
                break
        published = [r for r in rows if r[22] == clip]
        n = len(published)
        kinds = [e[0] for e in chunk]
        # A manual stop can occur during the last NEF pair. It may
        # drain that request only, never start a copy after the edge.
        require(n == target and [k for k in kinds if k not in (10, 11)] == [12, 13, 20]+[14]*n+[21, 22]
                and kinds[:4] == [10, 11, 12, 13] and kinds[-2:] == [21, 22]
                and kinds.count(10) == kinds.count(11) == 2, 'not two unbroken manual sessions')
        start, opening, ready = chunk[:3]
        pos_stop = kinds.index(10, 2)
        end, stop = chunk[pos_stop:pos_stop+2]
        closed, idle = chunk[-2:]
        require(start[15] > 0 and start[2] == 0 and start[5] == 1 and opening[2] == 1 and ready[2] == 2 and
                ready[5] == 2 and end[2] == 2 and not end[4] and stop[0] == 11 and stop[4] == 1 and
                closed[5] == 3 and idle[2:6] == (0, 6, 1, 1) and not any(e[14] for e in chunk) and
                all(e[12] == clip for e in chunk[2:]) and idle[8:12] == (n,)*4, 'failed button/close')
        markers = [e for e in chunk if e[0] == 14]
        for j, (m, r) in enumerate(zip(markers, published)):
            draining = m[1] >= end[1]
            require((not draining or j == n-1) and m[5] == (3 if draining else 2) and
                    m[7] == r[23] and m[8:12] == (j+1,)*4 and m[13] == j+4 and
                    r[23] == start[7]+4+j and start[1] < r[4] <= r[5] < end[1] and
                    r[4] <= r[20] <= m[1] <= closed[1], 'missing output, wrong wait or late copy')
        yield start, end, published
    require(pos == len(events) and [r[22] for r in rows] == sorted(r[22] for r in rows)
            and all(1 <= r[22] <= len(targets) for r in rows), 'trailing events or switched session')


def file_calls(lines):
    calls, transfers = [], []
    for line in lines:
        if not line.startswith('FC '):
            continue
        v = line.split()
        tag = v[2]
        if tag in ('write47', 'open47', 'close47') and v[-1].startswith('d1000'):
            calls.append((tag, tuple(int(x, 16) for x in v[3:7])))
        if tag in ('drain47', 'flush47'):
            size = int(v[6 if tag == 'flush47' else 5], 16)
            if size >= 2*518400:
                transfers.append((tag, size))
    return calls, transfers


def directory(calls, clip, rows, data):
    n = len(rows)
    require(n and [tag for tag, _ in calls] == ['open47']+['write47']*n+['close47']
            and calls[0][1][:3] == (0xd1040000+(clip-1)*32, 0x302, 0x20)
            and len({args[0] for _, args in calls[1:]}) == 1, 'unexpected file service')
    packets = list(nlc.packets(data, first_sequence=rows[0][57]))
    require(len(packets) == n, 'whole-packet loss')
    for j, ((_, args), r) in enumerate(zip(calls[1:-1], rows)):
        require(args[1:3] == (r[60], r[13]) and r[60] == nef.PACKET+0x700000*(j % 4)
                and r[14] <= r[15] <= r[16] <= r[17] <= r[20] and not r[18] and r[19] == r[13],
                'wrong slot or short write')
    return packets


def payload(r, pair, packet, hashes, decode):
    y, uv = pair
    a, b = r[24:40], r[40:56]
    base = r[60]
    nef.binding(y, a, r[0]*2-1, nef.INPUT, base+64)
    nef.binding(uv, b, r[0]*2, nef.INPUT+nef.PLANE, base+(64+a[12]+63)//64*64)
    require(r[12] <= a[3] <= a[8] <= b[3] <= b[8] <= r[14], 'not sequential')
    encoded = [nef.transferred(y, a, hashes[0]), nef.transferred(uv, b, hashes[1])]
    h, streams = packet
    require(h[1:4] == (r[13], r[57], r[59]) and h[8:10] == (a[12], b[12]) and
            h[11:13] == ((a[6]-a[5])//48000, (b[6]-b[5])//48000) and
            b[8]//48000 <= h[13]+h[3] <= r[14]//48000 and h[14:] == r[10:12]
            and list(map(nlc.digest, streams)) == encoded, 'packet not from current NEF pair')
    return nlc.decode_pair(packet, hashes, decode)


def source(r, waits, outputs):
    n = r[23]
    require(2 <= n <= len(waits), 'foreign wait')
    a, b = waits[n-2:n]
    require(a[1]+1 == b[1] == r[1] and a[3] == r[57] == r[56]-1 == b[3]-1 and
            a[8] == r[58] != r[2] and b[8:10] == r[2:4] and
            all(direct.side_slot(w[8]) and history.valid(w[9]) for w in (a, b)) and
            a[7]//48000 <= r[59] <= b[7]//48000 and b[7] <= r[4] and
            r[7]//48000-r[59] < 100, 'not a private N after different N+1')
    require(outputs[a[1]]['t'] < outputs[b[1]]['t'] and
            outputs[b[1]]['t']*48//1000 <= b[7] <= r[4], 'wrong successor publication')
    return outputs[a[1]], a[9]


def first_after_rec(raw, edge_ms, guest_ticks, first_fe):
    """Bracket both the host key and the guest dispatch with observed RAWs."""
    require(first_fe > 1 and first_fe in raw and first_fe-1 in raw, 'missing REC boundary')
    before, after = raw[first_fe-1], raw[first_fe]
    require(before <= edge_ms*1000000 < after and before*48//1000 <= guest_ticks < after*48//1000,
            'not the first post-REC RAW')
    # A missing, additional or reordered RAW event must not manufacture a bracket.
    previous = None
    for fe, ns in raw.items():
        if previous is not None:
            require(fe == previous[0]+1 and ns-previous[1] in (40002224, 39989168),
                    'nonconsecutive RAW clock')
        previous = fe, ns
    edge = next(fe for fe, ns in raw.items() if ns > edge_ms*1000000)
    first = next(fe for fe, ns in raw.items() if ns*48//1000 > guest_ticks)
    require(edge == first == first_fe, 'skipped first post-REC RAW')
    return first, edge


def terminal(witness, rows):
    """The last result must still be the current UV job, with no late callback."""
    header = struct.unpack_from('<64I', witness)
    require(rows and not any(header[:8]+header[13:]) and
            header[8:13] == (2*len(rows), nef.OK, rows[-1][46], 0, 4), 'unexpected terminal NEF state')


def audit(folder, master, seal, model, scene):
    lines, image, cfg, witness, times = sealed(folder, master, seal)
    build = cfg['build']
    seen = direct.frames(lines, folder, image, build)
    outputs, generations, planes, _, _, selected, rejected = seen
    data = (folder/'completion.bin').read_bytes()
    cadence_list(data, lines, build)
    events, total = menu(folder, build, times)
    waits, queues = completions(data, lines, seen, after_close=events[-1][1], before_arm=events[0][7]-8)
    rows = list(struct.iter_unpack('<64I', witness))[1:total+1]
    require([r[0] for r in rows] == list(range(1, total+1)) and not any(witness[(total+1)*256:]),
            'trailing or missing witness')
    terminal(witness, rows)
    jobs = nef.transactions(lines)
    require(len(jobs) == 2*total, 'unexpected NEF job')
    files = direct.root_files(folder/'card.img', nlc=True)
    calls, transfers = file_calls(lines)
    require(transfers == [(tag, r[13]) for r in rows for tag in ('drain47', 'flush47')],
            'unbound transfer')
    markers = [s for s in lines if s.startswith(('N48 cpu ', 'N48 range ', 'R47 run '))]
    stores = set(markers)
    # Old observer did not cover three packet slots. Retain the real
    # write callback, complete source and FAT proofs but flag that gap.
    full_dma = cfg['binary'] in (ALL_SLOTS, TRACE50)
    dma_count = 0
    for job in jobs:
        _, _, t, a, n, _ = job['out']
        if full_dma or int(a, 16) < 0xd2700000:
            require(f'N48 range {t} {int(a, 16)} {n} 0 1' in stores, 'missing encoded store')
            dma_count += 1
    raw, reads = {}, {}
    for line in lines:
        if line.startswith('TP ') and ' raw ' in line:
            _, ns, _, fe = line.split()
            require(int(fe) not in raw, 'duplicate RAW')
            raw[int(fe)] = int(ns)
        if line.startswith('I49 '):
            ns, out, win, calls_n, size = map(int, line.split()[1:])
            if (out, win) == (54, 2):
                require(ns not in reads, 'duplicate W2 read trace')
                reads[ns] = (calls_n, size)
    decode = nlc.decoder()
    # The port changes initial graph start-up. Keep the legacy absolute
    # phase as a separate outcome, even when the new run never drifts.
    initial = nef.once([o for o in outputs.values() if generations[o['dev']] == 1], 'no launch phase')
    phase = initial['t']-raw[1]
    require(initial['full'] and 0 < phase < 40000000 and initial['t'] < times[0]*1000000,
            'no independent pre-REC phase')
    if build == 'C1.70':
        require(phase == 35114272, 'different pre-registered 170S phase')
    elif len(times) == 2:
        require(phase == 35293496, 'different pre-registered 162U phase')
    payloads, results = {}, []
    targets = (BOUNDARY.get(folder.name, 100),) if len(times) == 2 else (1, 25)
    for clip, (start, end, group) in enumerate(sessions(events, rows, targets), 1):
        # Eight ticks before REC cover both hardware-model banks.
        before = waits[start[7]-8:start[7]]
        require(len(before) == 8 and before[-1][7] <= start[1] < waits[start[7]][7] and
                all(direct.side_slot(a[8]) and history.valid(a[9]) for a in before),
                'unproved pre-REC rotation')
        name = f'Z6NL{clip-1:03d} NLC'.encode()
        data = files.pop(name)
        n = len(group)
        parts = directory(calls[:n+2], clip, group, data)
        del calls[:n+2]
        frames = []
        for j, r in enumerate(group):
            row, w = source(r, waits, outputs)
            fe = generations[row['dev']]
            require(fe not in payloads and start[1] < raw[fe]*48//1000 < end[1], 'stale or duplicate')
            nef.order(r, rows[r[0]-2] if r[0] > 1 else None)
            nef.lifetime(markers, r[0], row, r)
            hashes = planes[row['dev'], fe]
            payloads[fe] = payload(r, jobs[2*r[0]-2:2*r[0]], parts[j], hashes, decode)
            frames.append(dict(row, fe=fe, hashes=hashes, w8=w, request=r[57], raw_ns=raw[fe],
                               w2_read=reads[row['t']], wait=r[23]-1, copy_us=(r[7]-r[5])/48,
                               write_us=(r[17]-r[16])/48, span=r[13], age_ms=parts[j][0][13]))
        first, edge = first_after_rec(raw, times[2*clip-2], start[1], frames[0]['fe'])
        timing = direct.cadence(frames, lines, build)
        require(all(ok for k, ok in timing.items() if k != 'phase') and
                all(f['t']-f['raw_ns'] == phase for f in frames), 'not consecutive or phase drift')
        matched = direct.residency(lines, {f['count']: f for f in frames}, selected)
        for f in frames:
            f['current_w8'] = matched[f['count']]
        results.append(dict(session=clip, actual=n, requested=times[2*clip-2], button=start[1],
                            first=first, edge=edge, from_first=first == edge == frames[0]['fe'],
                            strict=full_dma and first == edge == frames[0]['fe'] and all(timing.values()),
                            stop=end[1], sha256=nlc.digest(data), size=len(data), frames=frames,
                            w8_valid=history.metrics([history.valid(f['w8']) for f in frames]),
                            w8_current=history.metrics([f['current_w8'] for f in frames]),
                            w8_reads=history.metrics([False]*n) if all(0 <= f['w2_read'][1] < 2014*1130
                                                                     for f in frames) else None,
                            w2_intact=history.metrics([True]*n), timing=timing))
    require(not files and not calls and len(payloads) == total, 'extra file, call or repeat')
    epochs.qualify(epochs.audit(folder, seal, build), [f for c in results for f in c['frames']], len(waits))
    proofs = samples_many(model, scene, folder, payloads, master=master)
    for session in results:
        for f in session['frames']:
            proof = proofs[f['fe']]
            require(proof['status'] == proof['spatial'] == 'PASS' and
                    proof['develop'] == f['dev'] and proof['planes'] == f['hashes'] and
                    all(direct.exercised(v['low_nibble']) for v in proof['components'].values()),
                    'unproved samples')
            f['proof'] = proof
    return dict(build=build, sessions=results, exit=cfg['qemu_exit'], queues=queues, phase_ns=phase,
                dma_count=dma_count, dma_expected=len(jobs), waits=len(waits), after_close=[list(w) for w in waits if w[7] > events[-1][1]],
                rejected_w8={w[1]: rejected[w[1]] for w in waits if w[1] in rejected},
                invalid_side=[a[0] for a in waits if not direct.side_slot(a[8])])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('folder', 'master', 'model', 'scene'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--seal', required=True, help='independently retained SHA-256 of seals.sha')
    print(json.dumps(audit(**vars(parser.parse_args())), sort_keys=True))
