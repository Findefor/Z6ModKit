"""Verify direct mode-10 cold boots. No inherited HDMI or menu-to-pixel inference."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import check_nikon_direct_media as media
import check_nikon_mode10 as baseline
from check_nikon_mode10 import audit, color, display, fidelity, frames, graph, phase, prod, require
from relink_nikon_direct import EXPECTED, MATRIX
from check_nikon_direct_color import analyze

# Bind auxiliary measurements to one original cold observer (including the terminal fixture).
SEALS = {
    '170A': 'fe34c3670b6184f4f362fdb2423803aec80dbddd0b19acff353a87e660f7ee28',
    '170B2': 'c9c4f7f64c40bad2fb9f0c06cb2a6371079c47d477793d332473b47847a28968',
    '170C': '1061881b36364e1dd24ab76002585a62fd0a624e8f7334358dbef03d208d461e',
    '170D': '6149dfc403c8a806cff5650c0d487ccb8696dc8e2591d55a64f54ba296eb8cc8',
    '170D2': 'de485d386e16bbe9b3ed26e78be02e1753e977b7d3019dffe0807ab307facac1',
    '162A': '2ae3696c74378cc9fd7298af6b42ba0cd2b0318754aff0e1de36bbb19910e888',
    '162D': '24466eba2803af7a301ca9f8b5d3bad60e3c1225386d65d5d3e23fbd2b3cf4b6',
    '162B': 'dc28d96bf444a5a1b9160b7d4a1ecf7f80ad842a575127c1d92b1d9ce662a200',
}


def no_link(lines, rows):
    require([s for s in lines if s.startswith('LAB-HPD ')] == ['LAB-HPD 0 36000']
            and not any(l.startswith(('PR ', 'BR ')) for l in lines)
            and not any(r['tag'] in ('handler', 'display_write', 'callback', 'retry',
                                     'can_connect', 'notify', '0x3300') or r['0x3300']
                       or r.get('sink') != 0 for r in rows),
            'not a direct boot')
    require(all(r['frame34'][2] != 21 for r in prod.pick(rows, 'refresh'))
            and all(r['regs'][0] != 21 for r in prod.pick(rows, 'job_input'))
            and all(int(s.split()[4], 16) != 21 for s in lines
                    if s.startswith(('MC40 factory ', 'MC40 refresh '))), 'previous graph 21')


def boot(folder, name, image):
    if not __debug__:
        raise ValueError('run with assertions enabled')
    build = 'C1.'+name[1:3]
    i = int(build == 'C1.62')
    phase.original(image, build)
    display.stock(build, image)
    require(audit.rom(image, build)['a8'][10] == 77, 'different mode table')
    log = folder/'points.log'
    seal = phase.digest(log)
    require(seal == SEALS[name], 'foreign boot')
    lines = log.read_text().splitlines()
    cfg = json.loads((folder/'fixture.json').read_text())
    wire = json.loads((folder/'stream.json').read_text())
    initial = ('792bc14b0bf4650b05e4e631623cbb9caa006a92d4b3a93109203624fc991b49',
               display.INPUTS['C1.62', 'nlog'])[i]
    require(fidelity.digest(json.dumps(cfg['initial'], sort_keys=True).encode()) == initial
            and wire['observer'] == 'wire' and wire['deadline'] == 37600
            and fidelity.digest(json.dumps(wire['timed']).encode()) ==
            '5c9038ae1ac4e0cce1cc73060844706bfaa34bf800a66d9d8b04b0f3901bbe20',
            'changed flash, card, sensor input or EX schedule')
    sites = prod.life.markers(i, 'W')
    sites.update({k: p[i] for k, p in prod.EXTRA.items()})
    binary = MATRIX if i or name[3] in 'CD' else EXPECTED
    require(json.loads(lines[-1]) == cfg and cfg['build'] == build and cfg['master'] == phase.MASTER[name[:3]]
            and cfg['pin'] == fidelity.cold.PIN and cfg['binary'] == binary and cfg['lane'] == name[:3]
            and cfg['case'] == cfg['medium'] == 'record' and cfg['observer'] == 'rec' and cfg['bars'] == '1'
            and cfg['schedule'] == 'after_wide' and cfg['end_at'] == 48 and cfg['arm'] == 'sham'
            and cfg['settings'] == list(map(list, prod.ddc.request(1, 10, 'nlog')))
            and cfg['dump_w1'] and cfg['sites'] == sites and cfg['sink'] == prod.ddc.SINK[i]
            and cfg['snapshot'] == prod.ddc.full.CELLS[i][2] and phase.host_status(cfg) == 'PASS',
            'changed observer, controls or host outcome')
    require([l for l in lines if l.startswith('Case: ')] ==
            ['Case: '+build+' defaults', 'Case: '+build+' record']
            and not any(' fault ' in l[:28] or 'VTIME-ERROR' in l for l in lines), 'probe failure')
    j = lines.index('Case: '+build+' record')
    require(lines[:j].count('  VTIME-END') == lines[j:].count('  VTIME-END') == 1
            and not any(s.startswith(('DR42 ', 'LAB-HPD 1')) for s in lines[:j])
            and '  VTIME-AT 48' in lines[j:], 'missing cold boot or extra intervention')
    lines = lines[j:]
    for f in ('ddc.jsonl', 'events.jsonl', 'run.json'):
        require(phase.digest(folder/f) == cfg['final'][f], 'cross-run events')
    events, trace = ([json.loads(v) for v in (folder/f).read_text().splitlines()]
                     for f in ('events.jsonl', 'ddc.jsonl'))
    run = json.loads((folder/'run.json').read_text())
    require(run['events'] == events and not any(r[0] == 'probe_error' for r in events+trace)
            and all(run[k] == cfg[k] for k in ('build', 'master', 'pin', 'case'))
            and run['keys'] == 'v@20,r@35,r@38'
            and all(s.get(hex(k)) == v for _, _, s in trace for k, v in cfg['settings']),
            'wrong ledger or saved request')
    life = prod.life
    rows = life.bind(lines, trace, cfg['sites'], cfg['cells'], [e for e in events if e[0] == 'key4'])
    no_link(lines, rows)
    dispatch = life.requests(rows, i, [('boot', 1), ('lever', 1), ('start', 1), ('stop', 1)])
    result = life.recording(rows, trace, events, lines, cfg, 'C', dispatch)
    life.publication(rows, i, 'nlog', False, None)
    intent, request, admit, opener, start = [prod.one(rows, k) for k in
                                             ('intent', 'before_request', 'admit', 'opener', 'accepted')]
    prod.order(intent, request, admit, opener, start)
    require(request['regs'][0] == prod.verify_flow(events, build) and not admit['inhibit']
            and opener['preset'] == [1, 2, 0], 'changed admission or encoder preset')
    keys = prod.pick(rows, 'key')
    key = keys[-1]
    require(len(keys) == 2 and key['phase'] == 3 and key['regs'][14] == (0x1020d26d, 0x1020d23f)[i]
            and [r['args'] for r in keys] == [[0, 1]]*2, 'not manual START and STOP')
    times = dict(start=result['accepted'], key=key['t'], stop=result['stop'])
    return cfg, lines, rows, events, times, seal


def delta(before, after, arm, preset):
    require(len(before) == len(after) == 0x2f90 and before[0x2ce5] == 1
            and before[0x46c:0x470] == b'\1\0\0\0' and before[0x50a:0x50e] == bytes.fromhex('808c8884')
            and preset == b'\x80'*8+b'\xff'*10 and arm in ('A', 'B', 'C', 'D'), 'different color inputs')
    expected = bytearray(before)
    if arm != 'A':
        expected[0x46e] = 1
    if arm == 'C':
        expected[0x50b:0x50e] = preset[1:4]
    require(expected == after, 'absent or extra color delta')
    return {hex(k): [a, b] for k, (a, b) in enumerate(zip(before, after)) if a != b}


def registration(lines, rows, build, times, image, arm):
    """Match the sole live job-9 installation without assuming the Off-only tone word."""
    route = audit.route
    i = int(build == 'C1.62')
    site = (0x103217f2, 0x10320e7e)[i]
    positions = [j for j, s in enumerate(lines) if s.startswith('DR42 ')]
    factories = [j for j, s in enumerate(lines) if s.startswith('MC40 factory ') and s.split()[4] == 'a']
    require(positions and positions[0]+1 == factories[0]
            and (positions == [k-1 for k in factories] if arm == 'D' else len(positions) == 1),
            'missing or repeated color input')
    at = positions[0]
    _, pc, frame, linked, option, seen, ready, src, left, right, error = lines[at].split()
    before, after = bytes.fromhex(left), bytes.fromhex(right)
    p = int(src, 16)-0x10020000
    require(int(pc, 16) == site and (option, seen, ready, error) == (arm, '0', '1', '0')
            and p == (0x19d0932, 0x19b7fe2)[i], 'foreign site, repeated or missed intervention')
    # The guest has just attached R6 at frame+144, before either CPU0 conversion.
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
    thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    off = site-0x10020000
    require([(s.mnemonic, s.op_str) for s in thumb.disasm(image[off-4:off+2], site-4)] ==
            [('str.w', 'r6, [r4, #0x144]'), ('cmp', 'r0, #8')], 'wrong live attachment')
    changes = delta(before, after, arm, image[p:p+18])
    f, cfg = int(frame, 16), int(linked, 16)
    dc = lines[at-2].split()
    mc = lines[at+1].split()
    word = int.from_bytes(after[0x46c:0x470], 'little')
    require(dc[:3] == ['DC36', pc, '0'] and dc[7:12:2] == [frame, linked, 'a']
            and lines[at-1].startswith('DH36 '+pc+' ')
            and mc[:8] == ['MC40', 'factory', frame, '1', 'a', linked, '1', f'{word:x}']
            and bytes.fromhex(mc[-1]) == after[0x4f0:0x510], 'wrong live frame or CFG')
    for ordinal, index in enumerate(positions[1:], 2):
        fields = lines[index].split()
        _, other, obj, ptr, tag, used, ok, source, prior, final, rc = fields
        cpu = lines[index-2].split()
        factory = lines[index+1].split()
        require((other, tag, used, ok, source, rc) == (pc, 'D', '1', '1', src, '0')
                and cpu[:3] == ['DC36', pc, '0'] and cpu[7:12:2] == [obj, ptr, 'a']
                and lines[index-1].startswith('DH36 '+pc+' ')
                and factory[2:8] == [obj, f'{ordinal:x}', 'a', ptr, '1', '10001']
                and bytes.fromhex(factory[-1]) == bytes.fromhex(final)[0x4f0:0x510]
                and delta(bytes.fromhex(prior), bytes.fromhex(final), arm, image[p:p+18]) == changes,
                'different repeated factory or delta')
    first, = [r for r in prod.pick(rows, 'refresh') if r['frame34'][1:3] == [1, 10]]
    begin, = [r for r in prod.pick(rows, 'stream_init') if r['regs'][0] == 9]
    release, = [r for r in prod.pick(rows, 'stream_end') if r['regs'][0] == 9 and r['t'] > begin['t']]
    j = rows.index(begin)
    select = prod.pick(rows[:j], 'job_input')[-1]
    builder, post = rows[j+1:j+3]
    require(first['frame34'] == [f, 1, 10, 0, 0, 1, cfg, 1, word, 1]
            and first['phase'] == 2 and f and cfg
            and first['regs'][1:3] == [route.CALLBACKS[build][1], route.OPS[build][1][0]]
            and [builder['tag'], post['tag']] == ['stream_builder', 'stream_publish']
            and all(r['cpu'] == 0 for r in (first, select, begin, builder, post))
            and release['regs'][4] == 10 and release['registered9'] == 1, 'wrong F1 or stream')
    prod.order(first, select, begin, builder, post, release)
    _, call, ret, init, stream = route.STREAM[build]
    job = route.CALLER[build].input_job
    x, y, z, t = (r['regs'] for r in (select, begin, builder, post))
    require(x[14] == route.LINKS[build][3] and x[0] == 10 and y[14] == ret+1
            and y[:2] == [9, job] and y[8] == 9 and f == x[4] == y[4] == t[4]
            and first['regs'][0] == x[9] == y[9] != 0
            and z[:3] == [job, stream+0x88, stream+0x48] and z[9] == 9
            and z[14] == init+0xb3 and z[15] == route.BUILDER[build]
            and t[:4] == [9, 0, 0, job] and t[14] == call+0x2d
            and [r['registered9'] for r in (begin, builder, post)] == [0, 0, 1],
            'foreign job-9 builder or registration')
    active = [r for r in rows if post['t'] <= r['t'] < times['key']]
    require(post['t'] < times['start'] < times['key'] < release['t']
            and all(r['frame34'][2] == 10 for r in prod.pick(active, 'refresh'))
            and all(r['regs'][3] == job for r in prod.pick(active, 'stream_publish')
                    if r['regs'][0] == 9), 'changed registration')
    reg = dict(init=begin['t'], publish=post['t'], release=release['t'])
    end = graph.anchor(lines, release)['index']
    intervals = [graph.bracket(lines, k) for k in positions] if changes else []
    require(all(b < times['key'] or a > times['key'] for a, b in intervals), 'ambiguous STOP boundary')
    reg.update(writes_before_key=sum(b < times['key'] for _, b in intervals),
               witnesses=graph.continuous(lines, rows, build, reg, end), f1=first['t'],
               job=hex(job), frame=hex(f), cfg=hex(cfg), site=hex(site), changes=changes,
               before=fidelity.digest(before), after=fidelity.digest(after),
               writes=len(positions) if changes else 0, factories=len(factories))
    return reg


def deliveries(arm, rows, lines, build, events, times, jobs, writes, reads, nals, count):
    i = int(build == 'C1.62')
    expected_word = 0x10001 if arm == 'D' else 1
    entries, groups, records = display.packets(lines, events, build, times['start'], times['key'],
                                               reads, jobs, writes, [])
    require(sorted(records) == list(range(0, count, 15)), 'unbound published IDR or extra load')
    sends = prod.pick(rows, 'submit34')
    guards = [e[1] for e in events if e[0] == 'guard']
    stamps = [int(s[1]) for s in map(str.split, lines) if s[:1] == ['TP'] and s[2] == 'stop'
              and s[4:] == [str(audit.PC['guard'][i]), '0']]
    require(all(e[2] == 0xc181177c for e in events if e[0] == 'guard')
            and guards == [1]*len(entries)+[3]*(len(sends)-len(entries)), 'different guard')
    accepted = audit.accept(sends, guards, stamps, entries)
    work = [r for r in rows if r['tag'] in ('job_input', 'refresh', 'rgb_init', 'submit34')]
    for k, record in records.items():
        read = reads[k]
        packet = entries[k+2]
        require(record['packet'] == packet['ordinal'] == k+3, 'wrong packet ordinal')
        send = accepted[k+2]
        p = work.index(send)
        frame, _ = audit.route.work_group(work[p-4:p]+[work[p+1]], build, 10, 3)
        f, _, m, flag, ordinal, _, cfg, lane, word, option = work[p-3]['frame34']
        x = send['regs']
        descriptor, one, zero, slot, submitted = send['packet34']
        require(f == frame == x[4] != 0 and (m, flag, lane, word, option) == (10, 1, 1, expected_word, 1)
                and cfg and ordinal == submitted and x[0] == x[13] != 0 and send['cpu'] == 1
                and x[2] == audit.route.OPS[build][1][1] and x[14] == audit.route.GRAPH_SITES[build].dispatch+3
                and slot and descriptor == slot+0x18 and (one, zero) == (1, 0)
                and times['start'] < send['t'] < packet['ns'] < record['load'] < times['key'],
                'foreign node, call or acceptance')
        for label, deadline in (('queued', record['enqueue']), ('slotted', record['program'][1])):
            frames.earlier_planes(lines, read['pair'], record[label], deadline)
    hits = list(frames.boundary.witnesses(lines, {v: k for k, v in display.sites(i).items()}))
    refill = display.refill(hits, entries, groups, i)
    order = display.refill_order(lines, hits, nals)
    delivery = display.delivery(lines, nals, hits, i, count)
    return records, dict(delivery, refill=refill, order=order, offers=len(sends), accepted=len(accepted))


def pictures(aux, cfg, model, scene_path, lines, jobs, writes, reads, records, reg, seal, image):
    """Recompute the original model bytes offline only after publication. Never feed them back."""
    observations = []
    calls = frames.lineage.producer_calls(lines)
    used = [reads[k]['generation'] for k in sorted(records) if reads[k]['generation'] is not None]
    evidence = analyze(aux.parent, cfg['build'], image, used)
    first = evidence['first']
    require(first['factory_upper'] <= first['conversions'][0] < first['conversions'][1] < reg['f1']
            and first['refresh'] == reg['f1'] and first['cfg'] == reg['cfg']
            and first['settings'] == [int(bool(reg['changes'])), 0]
            and first['init'] < evidence['upload'][0] < evidence['upload'][1] < reg['init'],
            'not the original F1 color load')
    with TemporaryDirectory() as tmp:
        lib, exe = color.compile_replay(model, Path(tmp))
        scene = color.marked_scene(scene_path.read_bytes(), cfg['initial']['../scene.bin'])
        end = max(r['consumed']['dev'] for r in records.values() if r['consumed'])
        data = baseline.restore(Path(tmp), aux, lines, end, None)
        for k, rec in sorted(records.items()):
            read = reads[k]
            if read['generation'] is None:
                if read['writer'] is None:
                    continue  # media.inputs still checks the actual bytes and counts the presentations.
                w = writes[read['writer']]
                dev = w['develop']
                path = Path(tmp)/f'w1-{dev}.bin'
                if not path.exists():
                    path.symlink_to((aux/path.name).resolve(strict=True))
                surface = (aux/f'input-{k}.bin').read_bytes()
                negative = display.unresolved(Path(tmp), lines, jobs, w, surface)
                observations.append(dict(index=k, verified=False, boot=seal, raw=None, digest=color.digest(surface),
                                      load=read['time'], packet=rec['packet'], w1=w['time'], dev=dev,
                                      status=w['status'], base=w['bus']['base'], census=negative,
                                      stores=[x['y'] for x in jobs[dev]['stores']]))
                continue
            g = audit.consumption(aux, lines, rec, read)
            w = writes[read['writer']]
            dev = w['develop']
            job = jobs[dev]
            match = evidence['used'][g]
            require(g == job['raw'] and reg['publish'] < min(job['time'], rec['enqueue'])
                    and read['time'] < reg['release'] and w['status'] == 'matched_scope'
                    and [s for s in lines if s.startswith('FE34 ') and int(s.split()[2]) == g] ==
                    ['FE34 %d %d 2022 1138 15' % (job['time'], g)], 'out of session or wrong FE')
            regs = (aux/f'regs-{g}.bin').read_bytes()
            sample = color.render(lines, job, g)
            raw = color.render_scene(lib, scene, sample, g)
            frame = subprocess.check_output([exe], input=regs+raw)
            y = color.color.COLD_Y
            require(color.digest(regs) == job['registers'] and len(frame) == y*3//2
                    and [color.digest(v) for v in (raw, frame[:y], frame[y:])] == job['hashes']
                    and match['raw_sha256'] == job['hashes'][0] and match['dev'] == dev
                    and match['exposure'] == sample['exposure'], 'different RAW, register set or MIPU plane')
            baseline.trace(data, lines, calls, jobs, w)
            surface = (aux/f'input-{k}.bin').read_bytes()
            require([surface[1920*525+260+200*j] for j in range(8)] == w['taps'], 'wrong taps')
            observations.append(dict(index=k, verified=bool(rec['before_stop']), mode=10, profile=match['profile'],
                                  instance=reg['publish'], boot=seal, raw=g, raw_ns=job['time'], load=read['time'],
                                  newest=read['latest_raw'], exposure=sample['exposure'], register=job['registers'],
                                  digest=color.digest(surface), dev=dev, packet=rec['packet'], pair=rec['pair'],
                                  queued=rec['queued'], slotted=rec['slotted'], w1=rec['consumed']['ns'],
                                  raw_sha=job['hashes'][0], age=rec['raw_age'], enqueue=rec['enqueue']))
    return observations, evidence


def credit(sources, reg, seal):
    """Count all visible sources separately from the full-profile claim and newest metric."""
    live = [s for s in sources if s['shown'] and s['verified']]
    require(all(s['boot'] == seal and s['instance'] == reg['publish'] and s['mode'] == 10
                and s['raw_ns'] > reg['publish'] and s['load'] < reg['release'] for s in live),
            'foreign graph or boot')
    full = [s for s in live if s['profile'] == 'nlog']
    return dict(raws=[s['raw'] for s in live], newest=sum(s['raw'] == s['newest'] for s in live),
                full_raws=sorted({s['raw'] for s in full}), full_pixels=len({s['digest'] for s in full}),
                full_presentations=sum(s['shown'] for s in full))


def check(folder, image, model, scene):
    name = folder.name
    cfg, lines, rows, events, times, seal = boot(folder, name, image)
    build = cfg['build']
    reg = registration(lines, rows, build, times, image, name[3])
    jobs, writes, reads, nals = fidelity.traffic(lines, False, long_session=True, unbound=[])
    audit.stable_inputs(lines, writes, reads)
    with TemporaryDirectory() as tmp:
        root = folder
        if (folder/'identical').exists():
            # Identical final bytes may be stored once. Verify this boot's own FAT and VCL anyway.
            root = Path(tmp)
            require(not (folder/media.MOVIE).exists(), 'ambiguous movie')
            path = Path((folder/'identical').read_text().strip())
            (root/media.MOVIE).symlink_to(path.resolve(strict=True))
            for f in ('aux', 'card.img'):
                (root/f).symlink_to((folder/f).resolve(strict=True))
        path = root/media.MOVIE
        require(phase.digest(path) == cfg['final'][media.MOVIE], 'wrong MOV')
        count = len(display.movie.stream.inspect_movie(path)['video']['samples'])
        seq = [r for r in rows if r['t'] >= reg['f1']]
        records, worker = deliveries(name[3], seq, lines, build, events, times, jobs, writes, reads, nals, count)
        sources, proof = pictures(folder/'aux', cfg, model, scene, lines, jobs, writes, reads,
                                  records, reg, seal, image)
        result = media.check(root, cfg, lines, times, reads, nals, sources)
    result['credit'] = credit(result['sources'], reg, seal)
    result['credit']['first_pair'] = ('PASS' if result['visible']['visible_pair'] == 'PASS'
                                      and all(s['profile'] == 'nlog' for s in result['sources'][:2])
                                      else 'FAIL')
    result.update(registration=reg, times=times, worker=worker, color=proof, name=name,
                  boot=seal, build=build, initial=cfg['initial'])
    return result


def compare(first, a, second, b, png=None):
    require(a['build'] == b['build'] and a['name'][3] == 'A' and b['name'][3] in 'BCD'
            and a['boot'] != b['boot'] and a['initial'] == b['initial']
            and a['registration']['before'] == b['registration']['before'], 'not a controlled pair')
    def location(folder):
        # The input proof above has already checked the run's own FAT and hash.
        if folder and (folder/'identical').exists():
            path = Path((folder/'identical').read_text().strip()).resolve(strict=True)
            require(path.name == media.MOVIE, 'different file name')
            return path.parent
        return folder

    return media.compare(location(first), a, location(second), b, png)


def repeat(a, b):
    """Cold reproduction is separate from deduplicating final files."""
    require(a['build'] == b['build'] and a['name'][3] == b['name'][3]
            and a['boot'] != b['boot'] and a['initial'] == b['initial'], 'wrong repeat')
    fields = ('raw', 'raw_sha', 'digest', 'profile', 'shown', 'verified')
    signature = lambda r: [[s.get(field) for field in fields] for s in r['sources']]
    return dict(same_movie=a['media']['sha256'] == b['media']['sha256'],
                same_sources=signature(a) == signature(b),
                same_timing=a['times'] == b['times'],
                same_input_changes=a['registration']['writes'] == b['registration']['writes']
                and a['registration']['changes'] == b['registration']['changes'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('master', type=Path)
    parser.add_argument('model', type=Path)
    parser.add_argument('scene', type=Path)
    pair = parser.add_mutually_exclusive_group()
    pair.add_argument('--repeat-of', type=Path, help='independently verified same-arm cold boot')
    pair.add_argument('--against', type=Path, help='same-build A control')
    parser.add_argument('--png', type=Path, help='new side-by-side file for --against')
    args = parser.parse_args()
    if args.png and not args.against:
        parser.error('--png requires --against')
    image = args.master.read_bytes()
    result = check(args.capture, image, args.model, args.scene)
    if args.repeat_of:
        a = check(args.repeat_of, image, args.model, args.scene)
        result['repeat'] = repeat(a, result)
    if args.against:
        a = check(args.against, image, args.model, args.scene)
        result['comparison'] = compare(args.against, a, args.capture, result, args.png)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
