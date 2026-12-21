"""Audit a cold #96 series; prepare a private, immutable diagnostic W1 playlist."""
import argparse
from collections import Counter
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import check_nikon_live_color as live
from check_nikon_live_color import color, digest, fidelity, lineage, require
from check_nikon_owner import queues, PC
import check_nikon_w8_families as families
from relink_nikon_w1_series import EXPECTED

# 81 FE ticks straddle the first key in all reference boots, without marker wrap.
FIRST, END = 43, 124


def schedule(rows):
    """Never borrow a future frame, infer a failed generation, or hide a hold."""
    require([r['fe'] for r in rows] == list(range(FIRST, END)), 'missing source tick')
    selected = []
    last = None
    for row in rows:
        if row['status'] == 'matched_scope':
            require(row['dev'] == row['fe'] + 3 and row['marker'] == row['fe']
                    and row['sha256'] and (not last or row['time'] > last['time']), 'unproven frame')
            last = row
        else:
            require(row['status'] in ('no_w1', 'no_same_develop_store'), 'unknown source gap')
        require(last is not None, 'no initial frame; do not backfill')
        selected.append(last)
    return selected


def index_bytes(trace_hash, selected):
    return bytes.fromhex(trace_hash) + bytes(row['dev'] for row in selected)


def prepare(directory, output, plan):
    """Stage only verified W1 files and a binary source-log commitment for /feed:ro."""
    output.mkdir(mode=0o700)
    for dev in sorted(set(plan[32:])):
        name = f'w1-{dev}.bin'
        os.link(directory/name, output/name)
    (output/'index.bin').write_bytes(plan)


def sequence(directory, jobs, writes):
    by_gen = {w['develop']: w for w in writes}
    result = []
    for g in range(FIRST, END):
        d = g + 3
        job = jobs[d]
        require(job['raw'] == g and job['pitch'] == 3024, 'wrong FE or pitch')
        row = dict(fe=g, dev=d, ns=job['time'], raw=job['hashes'][0], status='no_w1')
        if d in by_gen:
            w = by_gen[d]
            data = (directory/f'w1-{d}.bin').read_bytes()
            require(len(data) == live.W1_Y*3//2 and
                    [digest(data[:live.W1_Y]), digest(data[live.W1_Y:])] == w['planes']
                    and [data[1920*525+260+200*i] for i in range(8)] == w['taps'], 'different W1')
            row.update(status=w['status'], time=w['time'], marker=w['marker'], sha256=digest(data),
                       pair=w['pair'], w8=w['bus']['base'], turn=w['bus']['turn'])
        result.append(row)
    return result


def recording(directory, folder, cfg, lines, tone, traffic):
    jobs, writes, reads, nals = traffic
    report = live.rec.check(directory)
    trace, events = [[json.loads(s) for s in (folder/(name+'.jsonl')).read_text().splitlines()]
                     for name in ('ddc', 'events')]
    w = live.once([w for w in writes if w['develop'] == live.DEV], 'missing FE55')
    state = live.state(report, trace, cfg, lines, tone, jobs[live.DEV]['time'], w['time'], reads, nals)
    order = ['key', 'can', 'check', 'busy', 'derived', 'permission', 'allowed', 'precheck',
             'cached', 'condition', 'result']
    if tone == 'off':
        order += ['command', 'intent', 'before_request', 'admit', 'accepted']
    tags = set(order) | {'command', 'intent', 'before_request', 'admit', 'accepted'}
    timeline = live.correlate_stops(lines, trace, cfg['sites'], tags)
    tail = [r for r in timeline if r['time_ns'] >= state['edges_ns']['key']]
    require([r['tag'] for r in tail] == order, 'unexpected REC branch')
    state['path'] = {r['tag']: r['time_ns'] for r in tail}
    pc = str(PC['enqueue'][int(cfg['build'] == 'C1.62')])
    stamps = [int(r[1]) for s in lines if s.startswith('TP ') and (r := s.split())[2] == 'stop'
              and r[4:] == [pc, '0']]
    path = [e[0] for e in events if e[0] in ('request', 'admit', 'start', 'stop')]
    if tone != 'off':
        live.require_no_avc_artifacts(directory, folder)
        require(not stamps and not path and not any(e[0] == 'enqueue' for e in events),
                'unexpected recording queue')
    else:
        entries = queues(events, stamps)
        first = reads[0]
        y, c = first['programmed']
        writer = writes[first['writer']]
        require(path == ['request', 'admit', 'start'] and entries[2]['pair'] == [y[1], c[1]]
                and state['path']['accepted'] < stamps[0] < writer['time'] < stamps[1] < stamps[2]
                < y[0] < c[0] < first['time'] and writer['marker'] == first['generation'] == 108
                and writer['status'] == 'matched_scope', 'wrong first native AVC queue handoff')
        state.update(first_w1_ns=writer['time'])
    state.update(enqueues=len(stamps), first_three_ns=stamps[:3])
    return state


def verify_bus(data, start, end, row, w, lines, calls, jobs):
    """No carry-in writer is sufficient: require both complete current planes."""
    d = row['dev']
    job, bus = jobs[d], w['bus']
    stores = [s for s in job['stores'] if s['y'] == bus['base']]
    store = live.once(stores, 'ambiguous W8 writer')
    require(store['rows'] == [1130, 565] and
            int(store['c'], 16) == int(store['y'], 16) + 1130*job['pitch']
            and job['time'] <= store['time'] <= w['time'], 'wrong W8 geometry')
    witness = dict(develop=d, iip_turn=bus['turn'], w8_base=bus['base'], w1_ns=w['time'],
                   bytes=bus['bytes'], pitch=job['pitch'], stores=stores, generation=row['fe'])
    # Restrict the sealed prefix to this job. Any needed older data becomes
    # "unseen", never silently attributed to the current store.
    proof = lineage.observe(data[start:end], witness, lines, None, calls, jobs, {})
    require(proof['reader'] == 3 and bus['cached'] and not proof['mixed_rows'] and
            proof['writers'][0]['time_ns'] == store['time'], 'not single-source W3 -> 2D -> W1')
    return dict(seal=end, reads=proof['read_count'], pixel_bytes=proof['buckets'][0],
                store_ns=store['time'], reader=proof['reader'])


def selected_row(row, next_ns, takes, publications):
    """Join one observed job-9 W8 publication and take, even when W1 is missing."""
    ns, take = live.once([(t, a) for t, a in takes.items() if row['ns'] <= t < next_ns],
                         'missing or multiple takes in FE interval')
    store = take['W8']
    require(store and take['W1'] and store['ns'] in publications and store['ns'] < ns
            and take['turn'] == row['fe'], 'missing native source row')
    origin = publications[store['ns']]
    require(origin['word'] == f"{store['value']:08x}" and origin['row'] == take['row']
            and origin['family'] == families.address_class(store['value']), 'different W8 source')
    if row['status'] == 'no_w1':
        require(origin['family'] in ('unaligned_dram', 'zero', 'below_dram'), 'unexplained missing W1')
    else:
        require(origin['family'] == 'eligible_dram' and ns == row['time']
                and int(row['w8'], 16) == store['value'] and row['turn'] == take['turn']
                and int(row['pair'][0], 16) == take['W1']['value'], 'wrong IIP input or destination')
    return dict(family=origin['family'], w8=origin['word'], row=take['row'], programmed=store['ns'],
                take=ns, w1_y=hex(take['W1']['value']))


def prove_frames(directory, folder, cfg, lines, tone, jobs, writes, model):
    """Exhaustive attribution of the requested interval from this guest alone."""
    rows = sequence(directory, jobs, writes)
    families.verify_timers(lines)
    takes = families.row_sources(lines)
    publications = families.publications(lines, cfg['build'])
    for row in rows:
        row['selection'] = selected_row(row, jobs[row['dev']+1]['time'], takes, publications)
        row['preset'] = live.conversion(lines, cfg['build'], tone, row['fe'])
    seals = [(int(r[2]), int(r[3]), r[4]) for r in map(str.split, lines) if r[:2] == ['JR', 'seal']]
    require([s[0] for s in seals] == [w['develop'] for w in writes], 'missing or reordered W1 seal')
    data = lineage.sealed(directory, seals)
    stops = {d: n for d, n, _ in seals}
    calls = lineage.producer_calls(lines)
    by_gen = {w['develop']: w for w in writes}
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        image = flash.read(fidelity.cold.graph.Graph(fidelity.cold.graph.ROOT).nodes[
            'claim.nikon-ddc']['runs'][cfg['build']]['size'])
    require(digest(image) == cfg['master'], 'wrong source master')
    scene = live.marked_scene((directory/'replay/scene.bin').read_bytes(), cfg['initial']['../scene.bin'])
    with TemporaryDirectory() as tmp:
        lib, exe = live.compile_replay(model, Path(tmp))
        for row in rows:
            g, d = row['fe'], row['dev']
            job = jobs[d]
            regs = (directory/f'regs-{g}.bin').read_bytes()
            require(len(regs) == color.COLD_REGS and digest(regs) == job['registers'], 'wrong register file')
            rgb = live.rom_match(image, cfg['build'], tone, regs)
            fe = live.render(lines, job, g)
            raw = live.render_scene(lib, scene, fe, g)
            require(digest(raw) == row['raw'], 'RAW does not match the sensor replay')
            frame = subprocess.check_output([exe], input=regs+raw)
            require(len(frame) == color.COLD_FRAME and
                    [digest(frame[:color.COLD_Y]), digest(frame[color.COLD_Y:])] == job['hashes'][1:],
                    'MIPU pixels do not match')
            row.update(registers=job['registers'], rgb_rom=rgb, exposure=fe['exposure'], gains=fe['gains'],
                       developed=job['hashes'][1:])
            if row['status'] == 'matched_scope':
                begin = int(data['ns'].searchsorted(job['time']))
                row['bus'] = verify_bus(data, begin, stops[d], row, by_gen[d], lines, calls, jobs)
    return rows


def verify_source(directory, model, reference, tone):
    cfg, folder, lines = fidelity.envelope(directory/'replay', directory.with_suffix('.log'))
    cfg0, _, old = fidelity.envelope(reference/'replay', reference.with_suffix('.log'))
    require(cfg['binary'] == EXPECTED and cfg0['binary'] == live.EXPECTED
            and dict(cfg, binary=cfg0['binary']) == cfg0 and cfg['observer'] == 'rec'
            and cfg['bars'] == '1' and cfg['dump_w1'] and cfg['schedule'] == 'live_color'
            and cfg['end_at'] == 36 and cfg['medium'] == 'record' and not cfg['quit_resets']
            and cfg['settings'] == list(map(list, live.request(1, 10, tone))), 'different source control')
    traffic = fidelity.traffic(lines, False, long_session=True)
    require(traffic == fidelity.traffic(old, False, long_session=True), 'observer changed traffic')
    jobs, writes, reads, nals = traffic
    state = recording(directory, folder, cfg, lines, tone, traffic)
    rows = prove_frames(directory, folder, cfg, lines, tone, jobs, writes, model)
    selected = schedule(rows)
    trace = digest(directory.with_suffix('.log').read_bytes())
    key = state['edges_ns']['result']
    valid = [r for r in rows if 'bus' in r]
    require(valid[0]['time'] < key < valid[-1]['ns'], 'not across REC')
    plan = index_bytes(trace, selected)
    return dict(build=cfg['build'], tone=tone, source_log=trace, plan=digest(plan),
                total_jobs=len(jobs), total_w1=len(writes), state=state,
                counts=dict(Counter(r['status'] for r in rows)),
                before=sum(r['time'] < key for r in valid), after=sum(r['ns'] > key for r in valid),
                rows=rows), plan


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source', type=Path)
    cli.add_argument('reference', type=Path, help='same-tone #96 control')
    cli.add_argument('--model', type=Path, required=True)
    cli.add_argument('--tone', choices=live.TONES, required=True)
    cli.add_argument('--feed', type=Path, help='new private directory on the same filesystem')
    args = cli.parse_args()
    report, plan = verify_source(args.source, args.model, args.reference, args.tone)
    if args.feed:
        prepare(args.source, args.feed, plan)
    print(json.dumps(report, indent=2, sort_keys=True))
