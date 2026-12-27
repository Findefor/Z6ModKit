"""Verify the closed mode-10 Off controls. Do not convert a menu word into a color claim."""
import argparse
import gzip
import json
from pathlib import Path
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import check_nikon_display_frames as display
import check_nikon_phase_entry as phase
import check_nikon_reroute as audit
from check_nikon_display_frames import color, fidelity, frames, graph, prod, require
from research_artifacts import fingerprint


def recording(lines, rows, events, build, clock):
    i = int(build == 'C1.62')
    prod.verify_flow(events, build)
    keys = prod.pick(rows, 'key')
    times = ([36086, 36350, 41000], [39000, 42000])[i]
    require([l for l in lines if l.startswith('expeed6.keys: movie-record ')] ==
            [f'expeed6.keys: movie-record {edge} at {(ms+delay)/1000:.3f} s'
             for ms in times for edge, delay in [('down', 0), ('up', 100)]]
            and [r['args'] for r in keys] == [[0, 1]]*len(times)
            and all(0 <= k['t']-ms*10**6 < 10**7 for k, ms in zip(keys, times)),
            'different key schedule or response')
    key = keys[-1]
    phases = prod.pick(rows, 'phase')
    start, stop = (prod.one(rows, tag) for tag in ('accepted', 'finished'))
    can = prod.one([r for r in rows if key['t'] < r['t'] < stop['t']], 'can')
    require([p['phase'] for p in phases] == list(range(8))
            and key['regs'][14] == (0x1020d26d, 0x1020d23f)[i] and key['phase'] == 3
            and key['regs'][0] == can['regs'][5] == (0xc1819614, 0xc18193b4)[i]
            and key['cpu'] == can['cpu'] == 0 and not can['regs'][0]
            and stop['phase'] == 4 and not stop['regs'][0] and not clock['start_log'],
            'different stop key or outcome')
    prod.order(keys[-2], phases[0], phases[1], start, phases[2], key, can, phases[3], stop)
    return dict(start=start['t'], key=key['t'], can=can['t'], transition=phases[3]['t'], stop=stop['t'])


def instance(archive, lines, rows, build, image, times, aux, jobs, writes):
    firsts = audit.profiles(lines, rows, build)
    require([r['frame34'][2] for r in firsts] == [21, 10], 'missing F1 or extra graph')
    f1 = firsts[-1]
    old, new = [r for r in prod.pick(rows, 'stream_init') if r['regs'][0] == 9]
    end, release = [r for r in prod.pick(rows, 'stream_end') if r['regs'][0] == 9]
    for first, begin in zip(firsts, (old, new)):
        j = rows.index(begin)
        audit.route.activation([first, prod.pick(rows[:j], 'job_input')[-1], *rows[j:j+3]],
                               build, first['frame34'][2])
    publish = rows[j+2]
    require(end['regs'][4] == 21 and release['regs'][4] == 10 and release['registered9'] == 1
            and old['t'] < end['t'] < f1['t'] < new['t'] < publish['t'] < times['key'] < release['t'],
            'unbound second registration')
    active = [r for r in rows if publish['t'] <= r['t'] < times['key']]
    require(all(r['frame34'][2] == 10 for r in prod.pick(active, 'refresh'))
            and all(r['regs'][3] == new['regs'][1] for r in prod.pick(active, 'stream_publish')
                    if r['regs'][0] == 9), 'changed mode or instance')
    reg = dict(init=new['t'], publish=publish['t'])
    if archive:
        # Stage 34 has the GDB setup/release probes but not the DC36 witnesses.
        require(not any(r['tag'] in ('stream_init', 'stream_end') and r['regs'][0] == 9
                        or r.get('registered9', 1) != 1 for r in active), 'registration gap')
        witnesses = None
    else:
        witnesses = graph.continuous(lines, rows, build, reg, graph.anchor(lines, release)['index'])
    loads = [e for e in prod.windows(lines, build, image) if e[0] >= 31_500_000_000]
    wide, narrow, _ = prod.frames(aux, lines, build, image, 'nlog', traffic=(jobs, writes))
    require(loads[0][2] == 'nlog' and all(e[2] == 'off' for e in loads[1:])
            and wide[-1]['time'] < f1['t'] and not narrow[0]['stores'] and narrow[1]['stores']
            and [k for k in loads if f1['t'] < k[0] < times['key']] ==
            [k for k in loads if f1['t'] < k[0] < k[1] < new['t']]
            and sum(f1['t'] < k[0] < new['t'] for k in loads) == 1, 'different upload')
    for job in wide+narrow:
        regs = (aux/f"regs-{job['raw']}.bin").read_bytes()
        active_weights(struct.unpack_from('<2H', regs, 0xbac))
    return dict(reg, witnesses=witnesses, f1=f1['t'], release=release['t'],
                first_raw=narrow[0]['raw'], first_store=narrow[1]['raw'], uploads=loads)


def active_weights(weights):
    require(weights == (256, 0), 'inactive or blended tone bank')


def deliveries(archive, rows, lines, build, events, times, jobs, writes, reads, nals, count):
    i = int(build == 'C1.62')
    entries, groups, records = display.packets(lines, events, build, times['start'], times['key'],
                                               reads, jobs, writes, [], first_pair_only=(count == 30))
    sends = prod.pick(rows, 'submit34')
    guards = [e[1] for e in events if e[0] == 'guard']
    stamps = [int(s[1]) for s in map(str.split, lines) if s[:1] == ['TP'] and s[2] == 'stop'
              and s[4:] == [str(audit.PC['guard'][i]), '0']]
    require(all(e[2] == 0xc181177c for e in events if e[0] == 'guard')
            and guards == [1]*len(entries)+[3]*(len(sends)-len(entries)), 'different guard')
    accepted = audit.accept(sends, guards, stamps, entries)
    work = [r for r in rows if r['tag'] in ('job_input', 'refresh', 'rgb_init', 'submit34')]
    slots = [tuple(map(int, (s[1], s[4], s[5]))) for s in map(str.split, lines)
             if s[:1] == ['TP'] and s[2:4] == ['slot', '1084']]
    for k in range(0, count, 15):
        read = reads[k]
        g, packet = frames.selected(groups, slots, k, read)
        require(g == k//3 and packet == entries[k+2] and packet['ordinal'] == k+3
                and not any(e['pair'] == packet['pair'] and e['ns'] < read['time']
                            for e in entries[k+3:]), 'lost packet or competing owner')
        if k not in records:
            records[k] = frames.load(k, read, packet, jobs, writes, times['start'], times['key'])
        record = records[k]
        send = accepted[k+2]
        p = work.index(send)
        frame, _ = audit.route.work_group(work[p-4:p]+[work[p+1]], build, 10, 3)
        f, _, m, flag, ordinal, _, cfg, lane, word, option = work[p-3]['frame34']
        x = send['regs']
        descriptor, one, zero, slot, submitted = send['packet34']
        require(f == frame == x[4] != 0 and (m, flag, lane, word, option) == (10, 1, 1, 1, 1)
                and cfg and ordinal == submitted and x[0] == x[13] != 0 and send['cpu'] == 1
                and x[2] == audit.route.OPS[build][1][1] and x[14] == audit.route.GRAPH_SITES[build].dispatch+3
                and slot and descriptor == slot+0x18 and (one, zero) == (1, 0)
                and times['start'] < send['t'] < packet['ns'] < record['load'] < times['key'],
                'foreign node, call or acceptance')
        for label, deadline in (('queued', record['enqueue']), ('slotted', record['program'][1])):
            frames.earlier_planes(lines, read['pair'], record[label], deadline)
    if archive:
        return records, dict(offers=len(sends), accepted=len(accepted), staging='BLOCKED')
    hits = list(frames.boundary.witnesses(lines, {v: k for k, v in display.sites(i).items()}))
    refill = display.refill(hits, entries, groups, i)
    order = display.refill_order(lines, hits, nals)
    delivery = display.delivery(lines, nals, hits, i, count)
    return records, dict(delivery, refill=refill, order=order, offers=len(sends), accepted=len(accepted))


def restore(directory, aux, lines, end, historical):
    if historical:
        sources = [historical]
        manifest = None
    else:
        sources = aux.glob('rows-*.bin.gz')
        manifest = json.loads((aux/'auxiliary.json').read_text())
    for src in sources:
        path = directory/('rows-26.bin' if historical else src.stem)
        with gzip.open(src, 'rb') as f, path.open('xb') as out:
            shutil.copyfileobj(f, out, 1 << 20)
        require(fingerprint(path)[1] == src.stem if historical else fingerprint(path) == manifest[path.name],
                'changed row stream')
    seals = [(int(r[2]), int(r[3]), r[4]) for r in map(str.split, lines)
             if r[:2] == ['JR', 'seal'] and int(r[2]) <= end]
    return frames.lineage.sealed(directory, seals)


def trace(data, lines, calls, jobs, w, pitch=2016):
    dev, bus = w['develop'], w['bus']
    job = jobs[dev]
    row = dict(develop=dev, iip_turn=bus['turn'], w8_base=bus['base'], w1_ns=w['time'],
               bytes=bus['bytes'], pitch=job['pitch'], stores=job['stores'], generation=job['raw'])
    proof = frames.lineage.observe(data, row, lines, None, calls, jobs, {})
    prior = data[:proof['read_events'][0]]
    stores = prior[prior['kind'] == frames.lineage.STORE+128+dev]
    require(job['pitch'] == pitch and [s['ring'] for s in job['stores']] == [0, 1]
            and all(int(s['c'], 16)-int(s['y'], 16) == 1130*pitch for s in job['stores']),
            'wrong W8 geometry')
    expected = np.sort(np.concatenate([int(s['y'], 16)+np.arange(1695)*pitch for s in job['stores']]))
    require(proof['reader'] == 3 and not proof['mixed_rows'] and proof['read_count'] == 75090
            and len(stores) == 3390 and np.all(stores['dev'] == dev) and np.all(stores['size'] == 2014)
            and np.all(stores['ns'] == job['time']) and np.all(np.diff(expected) >= 2014)
            and np.array_equal(np.sort(stores['addr']), expected), 'missing active rows or mixed IIP')


def pictures(aux, cfg, model, scene_path, lines, jobs, writes, reads, records, reg, historical, seal):
    results = []
    calls = frames.lineage.producer_calls(lines)
    with TemporaryDirectory() as tmp:
        lib, exe = color.compile_replay(model, Path(tmp))
        scene = color.marked_scene(scene_path.read_bytes(), cfg['initial']['../scene.bin'])
        data = restore(Path(tmp), aux, lines, max(r['consumed']['dev'] for r in records.values()), historical)
        old = records[15]['queued']
        if old is not None and old['fe'] == 68:
            writer, = [w for w in writes if w['develop'] == old['dev']]
            require(writer['time'] == old['ns'] and writer['raw_candidate'] == 68, 'foreign queued W1')
            trace(data, lines, calls, jobs, writer, pitch=3024)
        prior = None
        for k, rec in sorted(records.items()):
            read = reads[k]
            w = writes[read['writer']]
            if read['generation'] is None:
                # A valid VCL and decode may carry a demonstrably mixed, pre-START W1.
                frame = (aux/f'input-{k}.bin').read_bytes()
                require(w['status'] == 'no_same_develop_store' and rec['queued'] == rec['slotted']
                        == rec['consumed'] and len(frame) == 3110400
                        and [color.digest(frame[:2073600]), color.digest(frame[2073600:])]
                        == w['planes'] == read['planes']
                        and [s for s in lines if s.startswith('DI ') and int(s.split()[2]) == k] ==
                        ['DI %d %d %d %s %s %s' % (read['time'], k, read['slot'], *read['pair'],
                                                     color.digest(frame))], 'different unbound input')
                dev = w['develop']
                require(dev == 92 and w['bus']['base'] == 'ed2aec00'
                        and [s['y'] for s in jobs[dev]['stores']] == ['edb82c00', 'ef5a6a00'],
                        'not the two non-matching W8 stores')
                name = "w1-%d.bin" % dev
                (Path(tmp)/name).symlink_to((aux/name).resolve())
                negative = display.unresolved(Path(tmp), lines, jobs, w, frame)
                results.append(dict(index=k, verified=False, boot=seal, raw=None, digest=color.digest(frame),
                                    load=read['time'], packet=rec['packet'], w1=w['time'], census=negative))
                prior = frame
                continue
            g = audit.consumption(aux, lines, rec, read)
            dev = w['develop']
            job = jobs[dev]
            require(rec['before_stop'] and g == job['raw'] and reg['publish'] < min(job['time'], rec['enqueue'])
                    and read['time'] < reg['release'] and w['status'] == 'matched_scope'
                    and [s for s in lines if s.startswith('FE34 ') and int(s.split()[2]) == g] ==
                    ['FE34 %d %d 2022 1138 15' % (job['time'], g)], 'out of session or wrong FE')
            regs = (aux/f'regs-{g}.bin').read_bytes()
            sample = color.render(lines, job, g)
            raw = color.render_scene(lib, scene, sample, g)
            frame = subprocess.check_output([exe], input=regs+raw)
            y = color.color.COLD_Y
            require(len(frame) == y*3//2 and [color.digest(v) for v in (raw, frame[:y], frame[y:])]
                    == job['hashes'], 'different RAW or either MIPU plane')
            trace(data, lines, calls, jobs, w)
            surface = (aux/f'input-{k}.bin').read_bytes()
            require([surface[1920*525+260+200*j] for j in range(8)] == w['taps'], 'wrong taps')
            source = dict(index=k, verified=True, mode=10, profile='off', instance=reg['publish'],
                          boot=seal, raw=g, raw_ns=job['time'], load=read['time'],
                          newest=read['latest_raw'], exposure=sample['exposure'], register=job['registers'],
                          digest=color.digest(surface), dev=dev, packet=rec['packet'], pair=rec['pair'],
                          queued=rec['queued'], slotted=rec['slotted'], w1=rec['consumed']['ns'],
                          raw_sha=job['hashes'][0], age=rec['raw_age'], enqueue=rec['enqueue'])
            if prior is not None:
                source.update(changes=display.movie.stream.contrast(prior, surface))
            results.append(source)
            prior = surface
    return results


def visible(timeline, sources, expected, seal):
    result = display.visible(timeline, sources)
    require({r['boot'] for r in sources} == {seal} and len({r['instance'] for r in sources}) == 1
            and all(s['mode'] == 10 and s['profile'] == 'off' for s in sources)
            and result['visible_pair'] == 'PASS' and [r['raw'] for r in sources] == expected
            and all(s['verified'] and s['shown'] for s in sources)
            and len({s['digest'] for s in sources}) == len({s['raw_sha'] for s in sources}) == len(expected)
            and all(a['raw_ns'] < b['raw_ns'] for a, b in zip(sources, sources[1:])),
            'not distinct visible Off sources')
    return result


def check(work, name, image, model):
    archive = name == '162C'
    historical = None
    if archive:
        aux = work/'producer34'/name
        require(phase.digest(aux.with_suffix('.log')) == audit.BOOTS[name][0], 'foreign archive')
        cfg, folder, lines, rows = prod.observed(aux, 'C1.62')
        events = json.loads((folder/'run.json').read_text())['events']
        trace_rows = list(map(json.loads, (folder/'ddc.jsonl').read_text().splitlines()))
        clock = phase.timeline(rows, trace_rows)
        historical = work/'storage375/rows'/'960ebdb04b724d68136e753ad5976975d1e256df39e078c606a695598bdf60b3.gz'
    else:
        folder = work/'mode10_40'/name
        aux = folder/'aux'
        cfg, lines, rows, events, clock = phase.boot(folder, name)
    build = cfg['build']
    phase.original(image, build)
    require(audit.rom(image, build)['a8'][10] == 77, 'different mode table')
    times = recording(lines, rows, events, build, clock)
    jobs, writes, reads, nals = fidelity.traffic(lines, False, long_session=True, unbound=[])
    audit.stable_inputs(lines, writes, reads)
    seq = [r for r in rows if r['t'] >= 31_500_000_000]
    reg = instance(archive, lines, seq, build, image, times, aux, jobs, writes)
    closing = prod.life.close_times(lines, build, times['stop'])
    stored = {'170T': work/'mode10_40/170P', '162C': folder, '162U': folder}
    path = stored[name]/'DSC_0001.MOV'
    require(phase.digest(path) == cfg['final'][path.name], 'not the guest file')
    fidelity.cold.check_card(folder/'card.img', path)
    report = display.movie.stream.inspect_movie(path)
    media = display.rec.media_result(report)
    samples = report['video']['samples']
    timeline = fidelity.publication(samples, path.read_bytes(), reads, nals)
    expected = {'170T': [139, 154], '162C': [137, 152, 167, 174], '162U': [142, None, 164, 187]}[name]
    require(all(s['pts'] == s['dts'] == k*1001 and s['presented'] == bool(k)
                for k, s in enumerate(samples)), 'changed timestamp or edit list')
    require(media['status'] == 'PASS' and len(timeline) == media['coded'] == len(expected)*15
            and times['start'] < timeline[0]['ns'] <= timeline[-1]['ns'] < closing['fs_close'],
            'missing or wrong media')
    records, worker = deliveries(archive, seq, lines, build, events, times, jobs, writes, reads, nals, len(timeline))
    sources = pictures(aux, cfg, model, work/'producer34/162C/replay/scene.bin', lines, jobs, writes,
                       reads, records, reg, historical, audit.BOOTS[name][0] if archive else phase.LOG[name])
    color.lineage.decoded(path, timeline, {s['index']+1: s['digest'] for s in sources})
    if name == '162U':
        verdict = display.visible(timeline, sources)
        require(verdict['coded_pair'] == verdict['visible_pair'] == 'FAIL'
                and [s['raw'] for s in sources] == expected and verdict['visible_verified'] == 3
                and sources[1]['w1'] < times['start'] and sources[1]['census']['mixed_rows'] == 12,
                'observer anomaly, not an ordinary two-source control')
    else:
        verdict = visible(timeline, sources, expected, audit.BOOTS[name][0] if archive else phase.LOG[name])
        require(records[15]['queued']['fe'] == 68 and records[15]['slotted']['fe'] == 68
                and records[15]['queued']['ns'] < reg['f1'] and records[15]['consumed']['fe'] == expected[1],
                'missing negative: old N-Log at packet 18')
    require(phase.host_status(cfg) == 'PASS', 'incomplete host termination')
    return dict(name=name, host=phase.host_status(cfg), times=times, closing=closing, worker=worker,
                registration=reg, media=media, sources=sources, visible=verdict,
                dts_pts=[[s['dts'], s['pts']] for s in samples[:4]],
                unpublished=[[k, r['time'], r['generation']] for k, r in reads.items() if k >= len(timeline)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', choices=('170T', '162C', '162U'))
    parser.add_argument('master', type=Path)
    parser.add_argument('model', type=Path)
    parser.add_argument('work', type=Path)
    a = parser.parse_args()
    print(json.dumps(check(a.work, a.name, a.master.read_bytes(), a.model), sort_keys=True))


if __name__ == '__main__':
    main()
