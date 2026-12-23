"""Audit color retention, actual stream DMA and guest publication separately."""
import argparse
from collections import Counter
import ctypes as ct
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import check_nikon_live as ref
from check_nikon_live import avc, digest, fidelity, late, live, pre, require, series
from relink_nikon_active import EXPECTED

# Only the host comparison reads an old command tape. Pin each build;
# use this guest's own calibration registers, scene and FE job parameters.
ROUTE = {'C1.70': '0ecbca469f92bca54d253e2d61fa5d4285cca30c038f70845d426ae1f3e5dc0e',
         'C1.62': 'e293a5cecdcb1419f1930a166699e496fa5de936c343a4792e62c0135c4789c2'}
PROFILES = {3024: '3ccb77424338c814662fd7e0fcc8b74e22964ee7617edd2b3c7e039f1dc0aea3',
            2016: '3091864e93f348d80309917bcf6dc446dc96405712b867ec55874b1b2c10c475'}
FIXED_AGE_LIMIT_NS = 33370000
PERIOD = {FIXED_AGE_LIMIT_NS, 33356944}


def programmed_rows(lines, *, latch=False):
    """Validate every original take, before any diagnostic selection."""
    avc.inputs.verify_timers(lines)
    return avc.inputs.row_sources(lines, latch=latch)


def evidence(directory, binary=EXPECTED, *, phase_ms=0, latch=False):
    cfg, folder, lines = fidelity.envelope(directory/'replay', directory.with_suffix('.log'))
    key = cfg['schedule']
    expected = dict(preroll_early=60, live300=300)[key]
    require(cfg['binary'] == binary and cfg['observer'] == 'rec' and cfg['end_at'] == ref.ENDS.get(key, 48)
            and cfg['arm'] == 'late' and cfg['lane'] == cfg['build'].replace('C1.', '1')
            and cfg['settings'] == list(map(list, live.request(1, 10, 'nlog')))
            and cfg['bars'] == '1' and cfg['medium'] == 'record' and cfg['dump_w1'], 'wrong recorder')
    run = json.loads((folder/'run.json').read_text())
    events, trace = [[json.loads(s) for s in (folder/(name+'.jsonl')).read_text().splitlines()]
                     for name in ('events', 'ddc')]
    require(run['keys'] == ref.KEYS[key] and [s for s in lines if s.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD 0 36000'] and events == run['events']
            and late.rec.classification(events, trace) == 'closed' and not any(r[0] == 'probe_error' for r in trace)
            and [r[2]['report'] for r in trace if r[0] == 'handler'] == [[1, 18], [0, 18]], 'guest control')
    late.cold.verify_transport(trace[:next(i for i, r in enumerate(trace) if r[0] == 'handler')+1])
    pointer = late.cold.verify_flow(events, cfg['build'])
    movie = folder/'DSC_0001.MOV'
    late.cold.check_card(folder/'card.img', movie)
    with patch.dict(pre.KEYS, ref.KEYS):
        times = pre.transition(cfg, trace, lines, pointer)
    epochs = pre.profiles(directory, folder, cfg, lines, times)
    ref.clock_evidence(lines, cfg['end_at'], phase_ms=phase_ms)
    programmed_rows(lines, latch=latch)
    path = [s for s in lines if not (s.startswith('TP ') and ' sync ' in s or
                                     s.startswith('VF ') and ' nal ' in s)]
    jobs, writes, reads, _ = fidelity.traffic(path, False, long_session=True)
    require(not reads and not any(s.startswith(('PR ', 'DI ', 'BR ', 'LV ', 'D10 ', 'PX read ')) for s in lines),
            'foreign inputs')
    nals = [(int(r[1]), r[6]) for s in lines if s.startswith('VF ') and (r := s.split())[2] == 'nal']
    banks, end = avc.inputs.batches(lines, cfg['build'], events, nals, True)
    require(len(nals) == expected and times['accepted'] < nals[0][0] < times['finished'] < end, 'wrong syncs')
    return cfg, lines, jobs, writes, banks, nals, times, epochs, movie


def current_bus(bus):
    # The same grid may be evaluated on demand at W1 when W3 is absent.
    # Require both the source-byte census and the precise consumer split.
    extra, consumers = ((164696, [0, 256, 0, 5507546, 0]) if bus['cached'] else
                        (164256, [0, 5507362, 0, 0, 0]))
    return (bus['bytes'] == [5343106, 0, 0, 0, 0, 0, 0, extra, 0]
            and bus['consumers'] == consumers)


def choose(mode, original, stores):
    if mode == 'single':
        require(len(stores) == 1, 'not a one-store control')
        return original
    require(mode in ('off', 'color', 'w8', 'route', 'handoff') and len(stores) == 2, 'invalid selector')
    return stores[0] if mode in ('w8', 'route', 'handoff') and original not in stores else original


def rows(lines, jobs, writes, mode, destinations=None):
    """Join original RS takes to model input, actual stores and every completed W1."""
    resolved = {}
    witness = {}
    completed = 0
    latest_raw = 0
    reads = []
    sync = None
    take = row = bound = path = None
    started = False
    for s in lines:
        if s.startswith('TP '):
            event = s.split()
            tag = event[2]
            if tag == 'raw':
                latest_raw = int(event[3])
            elif tag in ('iip', 'sync'):
                require(path is None and len(witness) == completed, 'incomplete W1 before timer')
                if tag == 'sync':
                    sync = (completed, latest_raw) if event[4] == '0' else None
                else:
                    require(sync is None, 'IIP timer between sync and AVC read')
                    take = row = bound = None
                    started = False
        elif s.startswith('RS take '):
            r = s.split()
            if r[3] == '0':
                require(take is None and not started, 'duplicate IIP take')
                take = r
        elif s.startswith('AC row '):
            _, _, t, d, turn, old, new, dst = s.split()
            gen = int(d)
            j = jobs[gen]
            stores = j['stores']
            require(take and row is None and not started and gen not in witness and
                    take[2:6] == [t, '0', turn, str((int(turn)-1) % 8)] and
                    take[6] == dst and take[-1] == old and j['pitch'] == 2016 and
                    ([v['ring'] for v in stores] in ([0], [1]) if mode == 'single'
                     else [v['ring'] for v in stores] == [0, 1]) and gen not in resolved and
                    all(j['time'] == v['time'] < int(t) and v['rows'] == [1130, 565] and
                        int(v['c'], 16)-int(v['y'], 16) == 1130*2016 for v in stores)
                    and new == choose(mode, old, [v['y'] for v in stores]), 'unbound W8 selection')
            resolved[gen] = [int(t), int(turn), old, new, dst]
            row = gen
        elif s.startswith('AC bind '):
            _, _, t, d, _, _, original, y, c = s.split()
            require(destinations is not None and row == int(d) and not started and bound is None and
                    destinations.get(row) == (int(t), original, [y, c]), 'binding not before IIP')
            bound = [y, c]
        elif s.startswith('PX '):
            px = s.split()
            if px[2] == 'path':
                started = True
                if px[4] == '1':
                    require(take and path is None and completed == len(witness) and
                            px[1:4] == [str(int(take[2])//10**6), 'path', take[4]] and
                            (px[5:7] == bound if bound is not None else px[5] == take[6]),
                            'unbound W1 DMA path')
                    path = px[5:7]
            elif px[2] == 'w1':
                require(path == px[6:8] and len(witness) == completed+1, 'W1 DMA proof order')
                completed += 1
                take = path = None
        elif s.startswith('AC written '):
            _, _, t, d, y, c, h = s.split()
            gen = int(d)
            require(path == [y, c] and take and t == take[2] and
                    completed == len(witness) < len(writes) and gen not in witness, 'unbound writer')
            w = writes[completed]
            require(gen == w['develop'] and int(t) == w['time'] and w['pair'] == path and
                    (row is None or row == gen), 'different W1 generation')
            source = take[-1] if row is None else resolved[row][3]
            require(int(take[4]) == w['bus']['turn'] and source == w['bus']['base'],
                    'different IIP consumer')
            witness[gen] = h
        elif s.startswith('AC load '):
            require(path is None and sync is not None and sync[0] == completed, 'AVC read before W1 DMA proof')
            reads.append(sync)
            sync = None
    require(len(witness) == completed == len(writes), 'missing W1 witness')
    return resolved, witness, reads


def exclude_other_outputs(lines):
    """The legacy PX-read check does not see the new synchronous AC reads."""
    other = []
    inputs = set()
    for line in lines:
        if line.startswith('PX '):
            r = line.split()
            if r[2] == 'path' and r[4] != '1':
                other.extend(fidelity.plane_ranges(*r[5:7], *map(int, r[7:])))
        elif line.startswith('AC load '):
            y, c = line.split()[8:10]
            inputs.update(fidelity.plane_ranges(y, c, 1920, 1080, 1920, 1920))
    for a, b in inputs:
        require(all(b <= c or d <= a for c, d in other), 'other observed window overlaps AVC input')


def program_positions(lines):
    slots = {}
    for i, line in enumerate(lines):
        if line.startswith('TP '):
            event = line.split()
            if event[2:4] == ['slot', '1084']:
                slots.setdefault(int(event[4]), []).append((i, int(event[1]), int(event[5])))
    return slots


def programmed_before(positions, slot, before):
    for j, (stamp, address) in enumerate(zip(slot['program_ns'], slot['pair'])):
        history = positions.get(slot['slot']+j, ())
        latest = next((entry for entry in reversed(history) if entry[0] < before), None)
        if latest is None or latest[1:] != (stamp, int(address, 16)):
            return False
    return True


def transfer_order(lines):
    """Check synchronous producer/consumer spans before using decoded summaries.

    A time field alone cannot establish that the store or load was observed
    before a later boundary. The word arm adds a single load to the byte span.
    """
    tick = None
    clock = -1
    for i, line in enumerate(lines):
        if line.startswith(('TP ', 'OW ')):
            event = line.split()
            ns = int(event[1])
            require(clock <= ns, 'bank receipt or timer out of order')
            clock = ns
            tick = event if event[0] == 'TP' else None
        elif line.startswith('VF '):
            event = line.split()
            if event[2] == 'store' and event[8] == '2014':
                require(tick and tick[1:4] == [event[1], 'dev', event[3]],
                        'W8 store outside its development')
        elif line.startswith('AC written '):
            t, gen = line.split()[2:4]
            span = [s.split() for s in lines[i+1:i+6]]
            require(len(span) == 5 and span[0][:3] == ['VF', 'taps', gen] and
                    span[1][:3] == ['VF', t, 'eval'] and span[2][:2] == ['BY', 'mem'] and
                    span[3][:3] == ['TP', t, 'w1'] and span[4][0:1] == ['PX'] and span[4][2] == 'w1',
                    'W1 receipt detached from DMA completion')
        elif line.startswith('AC load '):
            t, index = line.split()[2:4]
            require(i > 0 and lines[i-1].split()[:5] == ['TP', t, 'sync', index, '0'],
                    'AVC read detached from sync')
            end = i+1
            if end < len(lines) and lines[end].startswith('WB load '):
                require(lines[end].split()[2:4] == [t, index], 'different word load')
                end += 1
            require(end < len(lines) and lines[end].split()[:4] == ['VF', t, 'nal', index],
                    'AVC read detached from VCL')


def chain(lines, jobs, writes, banks, nals, mode, times, destinations=None):
    transfer_order(lines)
    exclude_other_outputs(lines)
    resolved, witness, reads = rows(lines, jobs, writes, mode, destinations)
    frames = []
    raw_times = [j['time'] for j in jobs.values()]
    iip_times = [int(s.split()[1]) for s in lines if s.startswith('TP ') and s.split()[2] == 'iip']
    positions = program_positions(lines)
    actual = [(i, s.split()) for i, s in enumerate(lines) if s.startswith('AC load ') or
              (s.startswith(('TP ', 'VF ')) and s.split()[2] in ('sync', 'nal'))]
    require(len(reads) == len(nals) and len(actual) == 3*len(nals)+1 and
            actual[-1][1][2:5] == ['sync', str(len(nals)), '1'],
            'unexpected input count')
    for i, (ns, vcl) in enumerate(nals):
        (sync_pos, sync), (_, load), (_, nal) = actual[i*3:i*3+3]
        slot = banks[i//3][i%3]
        require(sync[:5] == ['TP', str(ns), 'sync', str(i), '0'] and int(sync[6]) & 4095 == 15
                and len(load) == 13 and load[:7] == ['AC', 'load', str(ns), str(i), str(slot['slot']), *slot['pair']]
                and nal == ['VF', str(ns), 'nal', str(i), '1', '1', vcl], 'slot/read/IDR order')
        require(programmed_before(positions, slot, sync_pos), 'AVC slot programmed after sync')
        count, raw_at_sync = reads[i]
        require(count and writes[count-1]['time'] < ns and
                (count == len(writes) or ns <= writes[count]['time']), 'W1 write and AVC read order')
        require(0 < raw_at_sync <= len(raw_times) and raw_times[raw_at_sync-1] <= ns and
                (raw_at_sync == len(raw_times) or ns <= raw_times[raw_at_sync]), 'RAW and sync order')
        earlier = writes[:count]
        latest = earlier[-1]
        pair = load[8:10]
        require(int(load[7]) == latest['develop'] and pair == (latest['pair'] if mode == 'route' else list(slot['pair'])),
                'AVC address not selected by this arm')
        f = dict(sample=i+1, sync_ns=ns, pair=pair, slot=slot['slot'], programmed=list(slot['pair']),
                 latest=latest['develop'], diagnostic_sha256=load[-1], vcl_sha256=vcl, status='unbound')
        frames.append(f)
        if not any(w['pair'] == pair for w in earlier):
            continue
        w = fidelity.binding(earlier, pair, load[10:12], ns)
        gen = w['develop']
        require(witness[gen] == load[-1], 'full W1 differs from encoder')
        j = jobs[gen]
        f.update(source_fe=j['raw'], raw_ns=j['time'], develop=gen, raw=j['hashes'][0], y=j['hashes'][1],
                 c=j['hashes'][2], w1_ns=w['time'], age_ns=ns-j['time'], w8=w['bus']['base'])
        if j['time'] <= times['accepted']:
            f['status'] = 'before_start'
        elif gen not in resolved:
            f['status'] = 'unbound'
        elif not any(v['y'] == f['w8'] for v in j['stores']):
            f['status'] = 'foreign_w8'
        else:
            require(current_bus(w['bus']), 'partial, stale or unrecognized IIP read')
            f['consumer'] = 'W3' if w['bus']['cached'] else 'W1'
            f['original_w8'] = resolved[gen][2]
            f['status'] = 'current' if gen == latest['develop'] else 'older'
            if f['status'] == 'current':
                require(f['source_fe'] < len(raw_times) and f['w1_ns'] < raw_times[f['source_fe']]
                        and f['w1_ns'] == max(t for t in iip_times if t < ns),
                        'not latest FE at IIP or not latest IIP at sync')
                f['next_raw_period_ns'] = raw_times[f['source_fe']]-f['raw_ns']
                f['newer_raw_at_sync'] = raw_at_sync-f['source_fe']
    return frames


def fixed_age_gate(frames):
    """Compatibility report: this is a fixed age limit, not the measured period."""
    failed = [f['sample'] for f in frames if f['age_ns'] >= FIXED_AGE_LIMIT_NS]
    return dict(status='FAIL' if failed else 'PASS', failed=failed,
                newer_raw=sum(f['newer_raw_at_sync'] for f in frames))


def age_gate(frames):
    """Judge age against this RAW's next interval and count newer RAW independently."""
    require(frames and all(f['next_raw_period_ns'] > 0 for f in frames), 'missing observed RAW period')
    elapsed = [f['sample'] for f in frames if f['age_ns'] >= f['next_raw_period_ns']]
    found_newer = [f['sample'] for f in frames if f['newer_raw_at_sync']]
    return dict(fixed_limit_ns=FIXED_AGE_LIMIT_NS,
                actual_period=dict(status='FAIL' if elapsed else 'PASS', failed=elapsed,
                                   periods_ns=sorted({f['next_raw_period_ns'] for f in frames})),
                newest_raw_at_sync=dict(status='FAIL' if found_newer else 'PASS', failed=found_newer))


def continuity(frames):
    require(frames and all(f['status'] == 'current' and f['raw_ns'] < f['w1_ns'] < f['sync_ns']
            and f['age_ns'] == f['sync_ns']-f['raw_ns'] and f['newer_raw_at_sync'] in (0, 1)
            and max(f['w1_ns']-f['raw_ns'], f['sync_ns']-f['w1_ns']) < max(PERIOD)
            for f in frames), 'not a fresh W8/W1 chain')
    for a, b in zip(frames, frames[1:]):
        require(b['source_fe'] == a['source_fe']+1 and b['develop'] == a['develop']+1
                and all(b[k]-a[k] in PERIOD for k in ('raw_ns', 'w1_ns', 'sync_ns')), 'discontinuous stream')
    require(all(len({r[k] for r in frames}) == len(frames) for k in ('raw', 'diagnostic_sha256')),
            'duplicate RAW or W1')


PROFILE_DRIVER = """
#include <stddef.h>
size_t profile(const void *regs, uint8_t *dest) {
    MipuJob j = {0};
    mipu_job_from_regs(&j, regs);
    size_t off = offsetof(MipuJob, matrix_src), n = offsetof(MipuJob, decompand_src) - off;
    memcpy(dest, (const uint8_t *)&j + off, n);
    return n;
}
"""


def profile_history(lines, by_fe, mode):
    profiles = [s.split() for s in lines if s.startswith('AC job ')]
    require([int(r[2]) for r in profiles] == list(range(55, len(by_fe)+1)), 'missing retention history')
    anchor = profiles[0][5]
    for r in profiles:
        pitch = by_fe[int(r[2])]['pitch']
        require(len(r) == 7 and r[3:5] == [str(pitch), mode] and
                r[5] == PROFILES[pitch] and
                r[6] == (r[5] if mode == 'off' else anchor), 'profile not held or mixed arms')
    return anchor


def check_registers(lib, directory, by_fe):
    """Fingerprint exactly the decoded field range that the model retains."""
    lib.profile.argtypes = [ct.c_void_p]*2
    lib.profile.restype = ct.c_size_t
    buf = ct.create_string_buffer(0x6000)
    for g, j in by_fe.items():
        regs = (directory/f'regs-{g}.bin').read_bytes()
        require(len(regs) == 0x6000 and digest(regs) == j['registers'], 'register extent')
        n = lib.profile(regs, buf)
        require(n == 3384 and digest(buf.raw[:n]) == PROFILES[j['pitch']], 'wrong measured profile')


def replay(directory, cfg, lines, jobs, writes, frames, mode, model, iip, tape):
    """External comparisons only, never on a guest input mount."""
    route = tape.read_bytes()
    require(digest(route) == ROUTE[cfg['build']], 'wrong reference route')
    by_fe = {j['raw']: j for j in jobs.values()}
    anchor = profile_history(lines, by_fe, mode)
    calibration = series.sequence(directory, jobs, writes)[55-series.FIRST]
    require(calibration['status'] == 'matched_scope' and calibration['marker'] == 55, 'calibration')
    regs = (directory/'regs-55.bin').read_bytes()
    scene = live.marked_scene((directory/'replay/scene.bin').read_bytes(), cfg['initial']['../scene.bin'])
    samples = {}
    for i, line in enumerate(lines):
        if line.startswith('LC fe '):
            g = int(line.split()[2])
            require(g not in samples, 'duplicate FE sample')
            samples[g] = live.render(lines[i:i+3], by_fe[g], g)
    require(len(samples) == len(jobs), 'missing FE parameters')
    selected = {f['source_fe']: f for f in frames if f['status'] in ('current', 'older')}
    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(ref, 'DRIVER', ref.DRIVER+PROFILE_DRIVER):
            sensor, lib = ref.compile_model(model, iip, Path(tmp), route)
        check_registers(lib, directory, by_fe)
        out = ct.create_string_buffer(ref.MID+ref.NV12)
        for g in [55, *selected]:
            job = by_fe[g]
            raw = ref.render(sensor, scene, samples[g], g)
            require(len(raw) == 3040*1138 and digest(raw) == job['hashes'][0], 'sensor replay differs')
            lib.frame(regs, raw, out)
            data = out.raw
            h = [digest(data[:ref.Y]), digest(data[ref.Y:ref.MID]), digest(data[ref.MID:])]
            if g == 55:
                require(h[:2] == job['hashes'][1:] and h[2] == calibration['sha256'], 'calibration mismatch')
            else:
                f = selected[g]
                require(job['pitch'] == 2016 and (h[:2] == job['hashes'][1:]) == (mode != 'off')
                        and (h[2] == f['diagnostic_sha256']) == (mode != 'off'), 'different color or IIP')
    return dict(reference=calibration, route=digest(route), compared=len(selected), color=anchor,
                exposure_ref=samples[55]['exposure'], exposure_active=sorted({samples[g]['exposure'] for g in selected}))


def verify(directory, model, iip, tape, mode):
    cfg, lines, jobs, writes, banks, nals, times, epochs, movie = evidence(directory)
    require(not any(s.startswith(('AC bind ', 'WB ')) for s in lines), 'different intervention')
    frames = chain(lines, jobs, writes, banks, nals, mode, times)
    result = dict(build=cfg['build'], host=ref.host_status(cfg), mode=mode, times=times, epochs=epochs,
                  log=digest(directory.with_suffix('.log').read_bytes()), frames=frames,
                  counts=Counter(f['status'] for f in frames), movie=avc.movie(movie, nals, frames))
    if mode == 'route':
        continuity(frames)
        result['coverage'] = ref.coverage(lines, times, frames)
        result['single_period'] = fixed_age_gate(frames)
        result['freshness'] = age_gate(frames)
    else:
        require(frames[0]['status'] == 'current' and any(f['status'] != 'current' for f in frames),
                'expected one current picture and a discontinuity')
    result['proof'] = replay(directory, cfg, lines, jobs, writes, frames, mode, model, iip, tape)
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    p.add_argument('--model', type=Path, required=True)
    p.add_argument('--iip', type=Path, required=True)
    p.add_argument('--tape', type=Path, required=True)
    p.add_argument('--mode', choices=['color', 'w8', 'route', 'off'], required=True)
    report = verify(**vars(p.parse_args()))
    print(json.dumps(report, indent=2, sort_keys=True))
    if report['host'] != 'PASS' or report['movie']['clock'] != 'PASS':
        raise SystemExit(1)
