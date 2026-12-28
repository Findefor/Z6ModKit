"""Audit one cold direct mode-10 consumer, independently of movie visibility.

The caller supplies the FE ordinals established by the ownership/AVC audit.
Do not infer a color profile from a graph, a menu, or a CPU0 descriptor.
"""
import argparse
import json
from pathlib import Path
from struct import unpack_from

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

from check_nikon_decision_graph import witness
import check_nikon_producer as prod
from check_nikon_producer import color, require
import trace_nikon_mode_color as mc


def observations(root, build):
    """Project just the consumer PCs and model records out of the same ledger."""
    from relink_nikon_direct import EXPECTED, MATRIX
    i = int(build == 'C1.62')
    site = dict(factory=0x103217f2-0x974*i, refresh=0x102686b6-0x13c*i,
                job=0x102d4bdc-0x3b4*i, rgb=0x103628b4-0xad8*i)
    branch = {site['rgb']-12: 'clear', site['rgb']-4: 'copy', 0x10266012-0x13c*i: 'disarm'}
    cpu1 = {prod.OWNER[k][i]: k for k in ('config34', 'tables34')}
    codes = tuple(('%s %x ' % (tag, pc)).encode() for pc in [*site.values(), *branch, *cpu1]
                  for tag in ('DC36', 'DH36'))
    keep = (b'Case: ', b'TP ', b'RGB33 ', b'LT profile 0 ', b'MC40 ', b'{"arm"', b'LAB-HPD ',
            b'LC fe ', b'VF ', b'BY ', b'PX ', *codes)
    lines, tags = [], []
    with (root/'points.log').open('rb') as stream:
        for line in stream:
            require(b' fault ' not in line[:28] and b'VTIME-ERROR' not in line, 'observer failure')
            if line.startswith(b'DR42 '):
                tags.append(line.split(None, 5)[4].decode())
            if (line.startswith(keep) or line.startswith(b'IO34 expeed6.mipu ')
                    and int(line.split(None, 5)[4], 16) in MATRIX_WORDS):
                lines.append(line.decode().strip())
    cfg = json.loads((root/'fixture.json').read_text())
    require(json.loads(lines[-1]) == cfg and cfg['build'] == build and cfg['master'] == mc.BUILDS[build][0]
            and cfg['case'] == 'record' and cfg['arm'] == 'sham'
            and [s for s in lines if s.startswith('Case: ')] ==
            ['Case: '+build+' defaults', 'Case: '+build+' record'], 'not the direct boot')
    lines = lines[lines.index('Case: '+build+' record'):]
    require(not any(s.startswith('LAB-HPD 1 ') for s in lines), 'HPD raised')
    ledgers = []
    for path in ('ddc.jsonl', 'events.jsonl'):
        data = (root/path).read_bytes()
        require(color.digest(data) == cfg['final'][path], 'foreign ledger')
        ledgers.append(list(map(json.loads, data.splitlines())))
    rows = prod.life.bind(lines, ledgers[0], cfg['sites'], cfg['cells'],
                          [r for r in ledgers[1] if r[0] == 'key4'])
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
        elif line.startswith('DC36 ') and int(line.split()[1], 16) in cpu1:
            event = witness(lines, n)
            if event['cpu'] == 1:
                waiting.append(event)
                samples.append((cpu1[event['pc']], stamp, event, None, None))
        elif line.startswith('DC36 ') and int(line.split()[1], 16) in branch:
            event = witness(lines, n)
            if event['cpu'] == 0:
                samples.append((branch[event['pc']], stamp, event, None, None))
    require(all(r['frame34'][2] != 21 for r in prod.pick(rows, 'refresh'))
            and not any(tag == 'factory' and data[2] == 21 for tag, _, _, data, _ in samples),
            'graph 21 present')
    arm = color.once(list(set(tags)), 'missing or mixed direct arm')
    factories = sum(tag == 'factory' and data[2] == 10 for tag, _, _, data, _ in samples)
    require(arm in ('A', 'B', 'C', 'D') and len(tags) == (factories if arm == 'D' else 1),
            'different intervention count')
    measured = cfg['binary'] == MATRIX
    require(measured or cfg['binary'] == EXPECTED and arm in ('A', 'B'), 'unknown color observer')
    return lines, rows, samples, arm, measured


def descriptor(build, image, frame, init, call, after):
    """Check the readback and original call arguments against this serialized selector."""
    tag, t, event, _, _ = call
    _, t2, end, data, payload = after
    ctx, settings, selector, index, state, out, pointer = data
    args = event['regs']
    start = mc.SITES_RGB[build][-1]
    src = unpack_from('<I', image, start+0x122-mc.BASE)[0]
    require(init['t'] <= t <= t2 and event['cpu'] == end['cpu'] == 0
            and args[4] == end['regs'][4] == ctx == init['regs'][0]
            and args[0] == ctx+0x3da0 and end['regs'][0] == ctx+0x3de0
            and settings == frame['frame34'][6]+0x1500 and out == frame['regs'][0]+0x21c
            and state & 255 == int(frame['frame34'][1] == 1)
            and pointer == (mc.UPLOAD[build][3] if selector else 0)
            and end['regs'][14] == start+(0xb3 if selector else 0xab)
            and payload == mc.override_block(image, build, selector), 'unbound descriptor readback')
    require((tag == 'copy' and args[1:3] == [src, 64]) if selector else
            (tag == 'clear' and args[1] == 64), 'different descriptor call')
    return dict(branch=tag, pointer=hex(pointer), descriptor_sha256=color.digest(payload),
                latch=state & 255, init=init['t'], lower=t, upper=end['upper'])


def inputs(build, cfg, source, conversions, job, work, enum):
    """Preserve the distinction between the narrow preset and the wide enum."""
    triple = list(source[27:30])
    require(len(source) == 32 and source.startswith(b'STANDARD')
            and triple in ([140, 136, 132], [128]*3), 'different movie preset')
    preset = prod.fidelity.cold.PRESETS[build]['STANDARD']
    record = [cfg+0x4f0, 1, preset, int.from_bytes(bytes(triple), 'little')]
    require([c[3] for c in conversions] == [record]*(1+int(job is not None)),
            'missing or changed CPU0 conversion')
    result = dict(components=triple, preset=hex(preset), conversions=[c[1] for c in conversions])
    if job is not None:
        _, when, w, data, cache = job
        task, selected, wide, reuse, settings, cached = data
        expected = [24, 28, 24] if triple[0] == 140 else [12, 20, 20]
        require(task == w['regs'][4] and task and wide and selected == cached == work+0x7c
                and selected != task+0x24 and reuse == 1 and settings == cfg+0x1500
                and len(cache) == 20 and cache[6] == (3 if enum else 1)
                and list(cache[14:17]) == expected
                and conversions[-1][1] <= when, 'wrong mode-10 cache')
        result.update(selected=hex(selected), cache6=cache[6], narrow=expected, job_lower=when)
    return result


def selection(arm, frame, initialized, previous):
    """Skipped frames restore the last settings pair, not necessarily their own enum."""
    direct = arm == 'D' or (frame == 1 and arm in ('B', 'C'))
    word = 1 | (int(direct) << 16)
    triple = bytes([128]*3 if frame == 1 and arm == 'C' else [140, 136, 132])
    return word, triple, [int(direct), 0] if initialized else previous


def consumer(scope, samples, build, image, arm):
    frames, used = mc.refresh_order(scope, build)
    init = dict(zip(used, prod.pick(scope, 'rgb_init')))
    armed, pending, selected, matched, layer = True, {}, [], [], []
    for item in samples:
        tag, stamp, event, data, payload = item
        if tag == 'factory' and data[2] == 10:
            require(data[3] not in pending, 'reused pending CFG')
            pending[data[3]] = (item, [], [])
        elif tag == 'profile' and data[0]-0x4f0 in pending:
            pending[data[0]-0x4f0][1].append(item)
        elif tag == 'job' and data[4]-0x1500 in pending:
            pending[data[4]-0x1500][2].append(item)
        if stamp < scope[0]['t']:
            continue
        if tag == 'disarm':
            require(armed and event['regs'][4] == (0xc18647bc, 0xc1864344)[build == 'C1.62']
                    and not event['regs'][0], 'wrong clear of setup latch')
            armed, last_armed = False, len(selected)
        elif tag == 'refresh':
            n = len(selected)+1
            require(n <= len(frames) and data[3] in pending, 'missing factory')
            r = frames[n-1]
            frame, idx, kind, cfg, lane, word, enum, bank, flags, active, block, phase = data
            fact, conversions, jobs = pending.pop(cfg)
            expected_word, triple, settings = selection(arm, n, n in init, selected[-1]['settings'] if selected else None)
            require((idx, kind, stamp) == (n, 10, r['t']) and event['regs'] == r['regs'][:15]
                    and r['frame34'][:3] == [frame, n, 10] and r['frame34'][6:9] == [cfg, lane, word]
                    and event['phase'] == (phase >> 16 & 255)
                    and lane == 1 and fact[3][6:8] == [0, 0]
                    and data[:6] == fact[3][:6] and fact[4] == payload
                    and fact[2]['regs'][4:9:2] == [frame, cfg, 10]
                    and word == expected_word and payload[27:30] == triple
                    and [enum, bank] == settings
                    and (active, block) == (1, 0) and flags & 255 == int(armed)
                    and len(jobs) == int(n in init), 'different frame or settings F'+str(n))
            values = inputs(build, cfg, payload, conversions, jobs[0] if jobs else None, r['regs'][0], word >> 16)
            selected.append(dict(frame=n, cfg=hex(cfg), word=hex(word), phase=event['phase'],
                                 factory_phase=fact[2]['phase'], factory_lower=fact[1],
                                 factory_upper=fact[2]['upper'],
                                 before=fact[3][6:8], settings=data[6:8], refresh=stamp, **values))
        elif tag in ('copy', 'clear'):
            layer.append(item)
        elif tag == 'rgb':
            n = len(selected)
            require(n in init and len(layer) == 1 and data[2:4] == selected[-1]['settings'],
                    'missing call or foreign serialized settings')
            selected[-1].update(descriptor(build, image, frames[n-1], init[n], layer.pop(), item))
            matched.append(n)
    require(len(used) >= 2 and not armed and not layer and len(selected) == len(frames)
            and matched == used and selected[0]['phase'] == 2 and selected[used[1]-1]['phase'] == 3,
            'missing follow-up or wrong phase')
    return dict(refresh=len(frames), init=len(used), last_armed=last_armed, first=selected[0],
                second=selected[1], next=selected[used[1]-1], last=selected[used[-1]-1],
                same_cfg=next((x for x in selected[1:] if x['cfg'] == selected[0]['cfg']), None))


def transfer(scope, samples, build, report, load, end):
    """Distinguish a copied descriptor from the only actual CPU1 transfer."""
    begin, finish, tone = load
    first, following = report['first'], report['next']
    require(first['init'] < begin < finish < following['init']
            and tone == ('nlog' if first['settings'][0] else 'off'), 'not the F1 upload')
    # "wire" samples the CPU1 argument, not six independent RAM digests.
    i = int(build == 'C1.62')
    request = (0xc2379568, 0xc23768e8)[i]
    starts = prod.pick(scope, 'rgb_init')
    calls = [s for s in samples if s[0] in ('config34', 'tables34') and scope[0]['t'] <= s[1] < end]
    require(len(calls) == 2*len(starts), 'missing CPU1 table call')
    for n, (config, tables) in enumerate(zip(calls[::2], calls[1::2])):
        c, t = config[2]['regs'], tables[2]['regs']
        setup = int(n == 0)
        require((config[0], tables[0]) == ('config34', 'tables34')
                and starts[n]['t'] <= config[1] <= tables[1] <= tables[2]['upper']
                <= (starts[n+1]['t'] if n+1 < len(starts) else end)
                and c[0] == t[0] and c[1] == t[5] == request+28 and c[2] == setup
                and t[1] == (request+0x634)*setup
                and c[14] == ((0x102e7d4f, 0x102e7a43) if setup else (0x102e811b, 0x102e7e0f))[i]
                and t[14] == (0x102e77c5, 0x102e74b9)[i], 'foreign CPU1 list')
    require(calls[1][1] <= begin, 'upload before CPU1 call')
    return dict(list=hex(calls[1][2]['regs'][1]), lower=calls[1][1], upper=calls[1][2]['upper'],
                regular_null=len(starts)-1, next_config_lower=calls[2][1],
                next_null_upper=calls[3][2]['upper'])


MATRIX_WORDS = tuple(base+4*i for base in (0xb00, 0xb64) for i in range(5))
WRITERS = (0x1036dcd8, 0x1036dcec, 0x1036dd02, 0x1036dd18, 0x1036dd2c,
           0x1036e000, 0x1036e014, 0x1036e02a, 0x1036e040, 0x1036e054)


def matrix_batch(rows, build, config, tables, frame):
    """The matrix structure precedes the independently nullable RGB list."""
    i = int(build == 'C1.62')
    require(len(rows) == 10, 'missing matrix words')
    words, times, sources = [], [], []
    for n, line in enumerate(rows):
        r = line.split()
        require(len(r) == 22 and r[:3] == ['IO34', 'expeed6.mipu', '1'], 'not CPU1 MIPU')
        stamp = int(r[3])
        off, value, pc, *regs = (int(x, 16) for x in r[4:])
        require(off == MATRIX_WORDS[n] and pc == WRITERS[n]-0x7fc*i
                and regs[14] == (0x102e82c3 if n < 5 else 0x102e82cd)-0x30c*i
                and value == regs[3 if n % 5 == 0 else 2], 'wrong matrix writer or word')
        if n in (0, 5):
            require(regs[0] == config[2]['regs'][0] and regs[1], 'foreign matrix device or input')
            sources.append(regs[1])
        words.append(value)
        times.append(stamp)
    require(sources == [frame[6]+0xbf4, frame[6]+0xc08] and times == sorted(times)
            and config[1] <= times[0] <= times[-1] <= tables[2]['upper'], 'misbound matrix pair')
    return dict(frame=frame[1], cfg=hex(frame[6]), first=times[0], last=times[-1],
                source=hex(sources[0]), words=words)


def matrix_calls(lines, scope, samples, build, end):
    """Associate all ten channel-0 words with the same CPU1 invocation by log order."""
    calls = [s for s in samples if s[0] in ('config34', 'tables34') and scope[0]['t'] <= s[1] < end]
    frames, used = mc.refresh_order(scope, build)
    updates = []
    require(len(calls) == 2*len(used), 'unbound matrix configuration')
    for n, config, tables in zip(used, calls[::2], calls[1::2]):
        rows = [s for s in lines[config[2]['index']+1:tables[2]['index']] if s.startswith('IO34 ')]
        updates.append(matrix_batch(rows, build, config, tables, frames[n-1]['frame34']))
    measured = [s for s in lines if s.startswith('IO34 ') and scope[0]['t'] <= int(s.split()[3]) < end]
    require(len(measured) == 10*len(updates), 'unassigned matrix write')
    return updates


def check_matrix(regs, stamp, updates):
    """Do not assign a matrix based on callback order or an adjacent frame number."""
    latest = next((u for u in reversed(updates) if u['first'] <= stamp), None)
    require(latest and latest['last'] <= stamp and latest['words'] ==
            [unpack_from('<I', regs, offset)[0] for offset in MATRIX_WORDS], 'mixed or stale matrix')
    return latest['first']


def fingerprint(regs, image, build, tone):
    """Full Stage 34 digest, plus the active weights not covered by that digest."""
    require(len(regs) == color.color.COLD_REGS, 'incomplete MIPU registers')
    base = color.rom_match(image, build, tone, regs)
    values = prod.profile_fingerprint(regs)
    digest = color.digest(json.dumps(values, sort_keys=True).encode())
    weights = unpack_from('<2H', regs, 0xbac)
    status = tone if digest == prod.FINGERPRINT[tone] and weights == (256, 0) else 'partial'
    ranges = []
    for address in color.Y_GAINS:
        table = unpack_from('<257H', regs, address)
        ranges.append([min(table), max(table)])
    # mipu_model.c reads R0/G0/B0 only; +BAC is for Y2Y/Y2C, not RGB.
    return status, dict(values, rom=base, weights=weights, gain_ranges=ranges, digest=digest,
                        active_rgb=[hex(x) for x in color.RGB[::2]])


def sensor_change(changes, raw, stamp, start, sample, values):
    """Run boundaries only. Keep the model's FE controls separate from MIPU offsets."""
    state = dict(exposure=sample['exposure'], green=sample['green'], gains=sample['gains'],
                 mipu={k: values[k] for k in ('cfa_q8', 'site_pre', 'site_post', 'tone_offset')})
    if not changes or any(changes[-1][k] != v for k, v in state.items()):
        changes.append(dict(raw=raw, time=stamp, delta_start_ns=stamp-start, **state))


def registers(root, lines, build, image, upload, start, end, generations, updates):
    """Verify every develop. Report actual FE exposure separately from MIPU matches."""
    jobs, _, _, _ = prod.fidelity.traffic(lines, False, long_session=True, unbound=[])
    samples = [j for j, line in enumerate(lines) if line.startswith('LC fe ')]
    expected = {f'regs-{j["raw"]}.bin' for j in jobs.values()}
    require(len(samples) == len(jobs) == len(expected)
            and {p.name for p in root.glob('regs-*.bin')} == expected, 'unpaired registers')
    used, profiles, all_jobs, sensor_changes = {}, {}, [], []
    for (dev, job), pos in zip(jobs.items(), samples):
        g = job['raw']
        regs = (root/f'regs-{g}.bin').read_bytes()
        require(job['pitch'] == 2016 and color.digest(regs) == job['registers']
                and job['time'] > upload[1], 'foreign registers or develop before upload')
        sample = color.render(lines[pos:pos+3], job, g)
        matrix_time = check_matrix(regs, job['time'], updates) if updates else None
        status, values = fingerprint(regs, image, build, upload[2])
        sensor_change(sensor_changes, g, job['time'], start, sample, values)
        key = values['digest']
        if values['weights'] != (256, 0):
            key += ':%d:%d' % values['weights']
        profiles[key] = values
        all_jobs.append((g, status, job['time'], key))
        if g in generations:
            require(start < job['time'] < end and job['stores'], 'not an active recording develop')
            used[g] = dict(profile=status, fingerprint=key, dev=dev, time=job['time'],
                           matrix_write=matrix_time,
                           raw_sha256=job['hashes'][0], regs_sha256=job['registers'],
                           exposure=sample['exposure'], green=sample['green'], gains=sample['gains'],
                           compand=sample['compand'])
    require(used and set(used) == set(generations), 'missing requested FE generation')
    statuses = {v['profile'] for v in used.values()}
    changes = []
    for a, b in zip(all_jobs, all_jobs[1:]):
        if b[3] != a[3]:
            prev, curr = profiles[a[3]], profiles[b[3]]
            changes.append(dict(raw=b[0], lower=a[2], upper=b[2],
                                fields=sorted(k for k in curr if k != 'digest' and curr[k] != prev[k])))
    return dict(used=used, profiles=profiles, profile=statuses.pop() if len(statuses) == 1 else 'partial',
                jobs=len(jobs), first_raw=all_jobs[0], last_raw=all_jobs[-1],
                transitions=changes, sensor_changes=sensor_changes)


def analyze(root, build, image, generations):
    require(color.digest(image) == mc.BUILDS[build][0], 'unknown EG master')
    lines, rows, samples, arm, measured = observations(root, build)
    scope, start, end = mc.mode_interval(rows)
    samples = [item for item in samples if item[1] < end]
    report = consumer(scope, samples, build, image, arm)
    report['arm'] = arm
    loads = prod.windows(lines, build, image)
    upload = color.once([e for e in loads if scope[0]['t'] <= e[0] < end], 'missing/repeated upload')
    require(all(hi < scope[0]['t'] and tone == 'off' for lo, hi, tone in loads if lo < scope[0]['t']),
            'unexpected override before mode 10')
    report['upload'] = upload
    report['cpu1'] = transfer(scope, samples, build, report, upload, end)
    updates = matrix_calls(lines, scope, samples, build, end) if measured else []
    report['matrix'] = (dict(calls=len(updates), first=updates[0], next=updates[1],
                             changes=[b['first'] for a, b in zip(updates, updates[1:])
                                      if b['words'] != a['words']]) if measured else None)
    report.update(registers(root/'aux', lines, build, image, upload, start, end, generations, updates))
    return report


# Published FE55 references, not learned from the direct boots.
COEFFICIENTS = (
    ((1024, 0, 0, 0, 1024, 0, 0, 0, 1024), (200, 313, -1, -61, -531, 592, 498, -500, 2)),
    ((951, 322, -249, -59, 1511, -428, 12, -253, 1265), (153, 301, 58, -86, -170, 256, 256, -214, -42)),
)


def construction(t, build, enum, reads, writes):
    """Isolated CPU0 only. Record the first stores, not an alleged cold-boot PC."""
    i = int(build == 'C1.62')
    first = (0x1038217c, 0x103821f8) if enum else (0x103829e6, 0x10381884)
    dest = [0xc06, *range(0xbf4, 0xc06, 2), *range(0xc08, 0xc1a, 2), 0x1508, 0x1552]
    require([a for pc, a, size, n in writes] == dest
            and all(n == len(reads) and size == (2 if a < 0x1500 else 1) for pc, a, size, n in writes)
            and [writes[k][0] for k in (1, 10)] == [pc-0x9a8*i for pc in first],
            'matrix computation before input or after serialization')
    primary, ycc = t.unpack(mc.CFG+0xbf4, '9h'), t.unpack(mc.CFG+0xc08, '9h')
    require((primary, ycc) == COEFFICIENTS[enum], 'unexpected constructed matrices')
    return dict(primary_q10=primary, rgb_to_ycc_q9=ycc, first_stores=[hex(writes[k][0]) for k in (1, 10)])


def candidate(root, build, image):
    """Separate archival copy control; never a source of guest settings."""
    require(color.digest(image) == mc.BUILDS[build][0], 'unknown EG master')
    before, _, prior = mc.pair(root, build)
    src = (0x119f0932 if build == 'C1.70' else 0x119d7fe2)-mc.BASE
    movie = image[src:src+18]
    fields = [k for k in range(18) if movie[k] != before[0x50a+k]]
    require(fields == [1, 2, 3] and movie == prior[0x50a:0x51c], 'wrong movie component delta')
    cfg = bytearray(before)
    result = []
    for case in range(5):
        enum, n = int(case > 0), max(0, case-1)
        cfg[0x46e] = enum
        cfg[0x50b:0x50b+n] = movie[1:1+n]
        t = mc.Native(image, mc.BUILDS[build][1])
        reads, writes = [], []

        def write(cpu, kind, address, width, value, unused):
            field = address-mc.CFG
            if field < 0xc1a or field in (0x1508, 0x1552):
                writes.append((cpu.reg_read(mc.PC), field, width, len(reads)))

        def observe(cpu, kind, address, width, value, unused):
            field = address-mc.CFG
            if field in (0x46c, 0x46e, 0x46f, 0x50b, 0x50c, 0x50d, 0x544, 0x2ce5):
                reads.append((cpu.reg_read(mc.PC), field, width))

        hook = t.cpu.hook_add(UC_HOOK_MEM_READ, observe, begin=mc.CFG+0x46c, end=mc.CFG+0x2ce6)
        stores = t.cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=mc.CFG+0xbf4, end=mc.CFG+0x1552)
        values = mc.prepare(t, build, bytes(cfg))
        t.cpu.hook_del(stores)
        t.cpu.hook_del(hook)
        delta = 0x13c if build == 'C1.62' else 0
        triple = [(0x102748b0, 0x50b), (0x102749e2, 0x50c), (0x10274adc, 0x50d)]
        expected_reads = []
        for gate in (0x102751ea, 0x102755ee):
            expected_reads.extend(triple+[(gate, 0x2ce5), (gate+14, 0x46e)])
            if not enum:
                expected_reads.append((gate+22, 0x46f))
        require(reads == [(pc-delta, k, 1) for pc, k in expected_reads], 'different color input reads')
        expected = (12, 20, 20)[:n]+(24, 28, 24)[n:]
        require(values['converted'] == tuple(cfg[0x50b:0x50e])
                and values['narrow'] == values['selected'] == expected
                and values['control'][0] == (3 if enum else 1)
                and values['serialized'] == (enum, 0), 'different component conversion')
        values['isolated_matrices'] = construction(t, build, enum, reads, writes)
        result.append(dict(values, cfg_sha256=color.digest(cfg), reads=[hex(pc) for pc, _, _ in reads]))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=('C1.70', 'C1.62'))
    parser.add_argument('master', type=Path)
    parser.add_argument('root', type=Path)
    parser.add_argument('generations', type=int, nargs='*')
    parser.add_argument('--candidate', action='store_true', help='use the 170C or 162R archival root')
    a = parser.parse_args()
    args = a.root, a.build, a.master.read_bytes()
    print(json.dumps(candidate(*args) if a.candidate else analyze(*args, a.generations), sort_keys=True))
