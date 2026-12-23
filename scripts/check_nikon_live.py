"""Audit current-RAW diagnostic recording. Requires the private guest trace and model sources."""
import argparse
import ctypes as ct
import json
from pathlib import Path
import re
import subprocess
import tempfile
from unittest.mock import patch

import check_nikon_preroll as pre
from check_nikon_preroll import avc, digest, fidelity, late, live, require, series
from relink_nikon_live import EXPECTED
from run_nikon_ddc import host_status
from run_nikon_live import KEYS, ENDS

IIP = {'iip_model.c': '91489d27bc439b5842f0842f0499cc29b87b918c0ffa033e4186fcaf2df0b105',
       'iip_model.h': '5aff57588f88b00aa02665c0672960a61cf3e6f9a9fbd0e1b0ce684c2f20b094',
       'iip_regs.h': 'b8d8ebdea38547116fa74129d47b07c5a54c548b717220aadb14520d0ccc7d8b'}
DRIVER = '''
#include "nikon_live_planes.h"
static LiveRoute route;
static LiveBuffers x;
void setup(const void *p, size_t n) {
    LOK(n == sizeof(route));
    memcpy(&route, p, n);
}
void frame(const void *regs, const void *raw, void *out) {
    live_develop(&x, regs, raw);
    live_scale(&x, &route);
    memcpy(out, x.middle, sizeof(x.middle));
    memcpy((char *)out + sizeof(x.middle), x.frame, sizeof(x.frame));
}
'''
Y = 2014*1130
MID = Y*3//2
NV12 = 1920*1080*3//2


def compile_model(model, iip, tmp, route):
    sensor, _ = live.compile_replay(model, tmp)
    for name, sha in IIP.items():
        data = (iip/name).read_bytes()
        require(digest(data) == sha, 'different IIP: '+name)
        (tmp/name).write_bytes(data)
    (tmp/'driver.c').write_text(DRIVER)
    subprocess.run(['cc', '-shared', '-fPIC', '-std=c11', '-O2', '-I', tmp, '-I', Path(__file__).parent,
                    '-o', tmp/'route.so', tmp/'driver.c', tmp/'mipu_model.c', tmp/'iip_model.c', '-lm'], check=True)
    lib = ct.CDLL(str(tmp/'route.so'))
    lib.setup.argtypes = [ct.c_void_p, ct.c_size_t]
    lib.frame.argtypes = [ct.c_void_p]*3
    lib.setup.restype = lib.frame.restype = None
    lib.setup(route, len(route))
    return sensor, lib


def render(sensor, scene, sample, g):
    require(0 < g < 4096, 'unmarked frame')
    if g >= 256:
        for i in range(4):
            scene[2350:2770, 672+1200*i:1872+1200*i] = 1480 if g & (256 << i) else 1012
    return live.render_scene(sensor, scene, sample, g)


def queue(lines, start, expected, *, skipped=0):
    """Order by events, not by an association to the nearest timestamp."""
    stages, takes, nals = {}, [], []
    latest = used = clock = 0
    pending = None
    ended = False
    for s in lines:
        if not s.startswith(('TP ', 'LV ', 'PR ', 'DI ', 'BR ', 'VF ', 'PX ')):
            continue
        r = s.split()
        require(r[0] not in ('PR', 'DI', 'BR') and r[2] != 'read', 'foreign input')
        if r[:2] == ['LV', 'stage']:
            t, g, count = map(int, r[2:5])
            skipped += int(latest != used)
            require(not pending and len(r) == 9 and all(re.fullmatch('[0-9a-f]{64}', h) for h in r[5:])
                    and t > max(start, clock) and (not latest or g == latest+1) and skipped == count,
                    'stage order or overwrite counter')
            stages[g] = (t, r[5:])
            latest, clock = g, t
        elif r[0] == 'TP' and r[2] == 'sync':
            require(not ended and pending is None and int(r[3]) == len(nals) and int(r[1]) >= clock
                    and r[4] in ('0', '1'), 'unexpected sync')
            clock = int(r[1])
            ended = r[4] == '1'
            if not ended:
                require(int(r[6]) & 4095 == 15, 'guest GOP')
                pending = 'take'
        elif r[:2] == ['LV', 'take']:
            require(pending == 'take' and latest > used and (not used or latest == used+1),
                    'stale or omitted generation')
            t, hashes = stages[latest]
            age = clock-t
            require(0 <= age < 33370000 and r[2:] == [str(clock), str(len(nals)), str(latest),
                    str(age), hashes[-1]], 'old, future or different input')
            takes.append(dict(sample=len(takes)+1, source_fe=latest, raw_ns=t, sync_ns=clock, age_ns=age,
                              raw=hashes[0], y=hashes[1], c=hashes[2], diagnostic_sha256=hashes[3]))
            used = latest
            pending = 'nal'
        elif r[0] == 'VF' and r[2] == 'nal':
            require(pending == 'nal' and r[1:-1] == [str(clock), 'nal', str(len(nals)), '1', '1']
                    and re.fullmatch('[0-9a-f]{64}', r[-1]), 'unpaired NAL')
            nals.append((clock, r[-1]))
            takes[-1]['vcl_sha256'] = r[-1]
            pending = None
    require(ended and not pending and len(nals) == expected
            and all(len({r[k] for r in takes}) == expected for k in ('raw', 'diagnostic_sha256')),
            'missing sync or repeated RAW/picture')
    return stages, takes, nals


def coverage(lines, times, takes):
    """Do not mistake every sync for every FE between the original guest controls."""
    begin, stop = times['accepted'], times['finished']
    ticks = [(int(r[1]), int(r[3])) for line in lines if line.startswith('TP ')
             and (r := line.split())[2] == 'raw']
    selected = [(r['raw_ns'], r['source_fe']) for r in takes]
    active = [g for t, g in ticks if begin < t <= stop]
    require(active and selected[0][0] > begin and selected[0][0] <= stop and
            [r for r in ticks if selected[0][0] <= r[0] <= selected[-1][0]] == selected,
            'pre-START, absent or skipped scene generation')
    used = {g for t, g in selected}
    return dict(active=len(active), active_not_selected=[g for g in active if g not in used],
                drain=[g for t, g in selected if t > stop],
                first_sync_delay_ns=takes[0]['sync_ns']-begin)


KEY_EDGE = re.compile(r'expeed6\.keys: movie-record (?:down|up) at (\d+)\.(\d{3}) s')
PAUSE = re.compile(r'z6ii: EMU_PAUSE_AT: pausing at virtual (\d+) ms')
HPD = re.compile(r'LAB-HPD [01] (\d+)')
MS = 1_000_000


def clock_evidence(lines, end_at, *, phase_ms=0):
    """Tie RAW and AVC times to interleaved controls and the programmed timers."""
    floor = horizontal = vertical = raw = syncs = keys = terminal = 0
    pauses = []
    deadline = None
    ending = False
    for line in lines:
        if line.startswith('TP '):
            _, stamp, event, *args = line.split()
            ns = int(stamp)
            require(ns >= floor, 'virtual clock order or control anchor')
            floor = ns
            if event == 'raw':
                raw += 1
            if event == 'tg':
                register, value = map(int, args)
                if register == 0x3000:
                    horizontal = value & 0xFFFF
                if register == 0x3004:
                    vertical = value
            # The pinned model's EXPEED_H264=fe uses the live SIF TG period.
            period = (horizontal+1)*(vertical+1)*1000//72
            if event == 'arm':
                register, command, due = map(int, args)
                if register == 0x440 and command & 1:
                    require(deadline is None and 10**9//240 <= period <= 10**9
                            and phase_ms in (-2, 0, 2) and due == ns+period+phase_ms*MS, 'AVC start timer')
                    deadline, ending = due, False
                if register == 0xC00 and command == 0x2000:
                    require(deadline is not None and not ending and due == ns+MS,
                            'AVC ending timer')
                    deadline, ending = due, True
            if event == 'sync':
                require(ns == deadline and args[1] == str(int(ending)), 'AVC sync deadline')
                syncs += 1
                terminal += int(ending)
                deadline = None if ending else ns+period
        elif (key := KEY_EDGE.fullmatch(line)):
            # Key logs round virtual seconds to milliseconds.
            ns = int(key[1])*10**9 + int(key[2])*MS
            require(floor <= ns+MS//2, 'virtual clock order or REC anchor')
            floor = max(floor, ns-MS//2)
            keys += 1
        elif (pause := PAUSE.fullmatch(line)) or (hpd := HPD.fullmatch(line)):
            # These observers print truncated virtual milliseconds.
            ns = int((pause or hpd)[1])*MS
            require(floor < ns+MS, 'virtual clock order or pause/HPD anchor')
            floor = max(floor, ns)
            if pause:
                pauses.append(ns)
    require(raw and syncs and keys and terminal and deadline is None
            and pauses == [10**10, end_at*10**9], 'incomplete virtual clock evidence')
    return dict(raw=raw, syncs=syncs, key_edges=keys, terminal=terminal, pause_ns=pauses[-1])


def prove(directory, cfg, lines, stages, model, iip, *, observe=None):
    path = [s for s in lines if not (s.startswith('TP ') and ' sync ' in s or
                                     s.startswith('VF ') and ' nal ' in s)]
    jobs, writes, _, _ = fidelity.traffic(path, False, long_session=True)
    rows = series.sequence(directory, jobs, writes)
    ref = rows[55-series.FIRST]
    route = (directory/'live-route.bin').read_bytes()
    equal = 'LV equal 55 58 164696 198928 '+digest(route)
    require([s for s in lines if s.startswith('LV equal ')] == [equal] and
            lines[lines.index(equal)-1].startswith('JR seal 58 ') and
            lines[lines.index(equal)+1].startswith('VF taps 58 ') and
            ref['status'] == 'matched_scope' and ref['marker'] == 55, 'unbound calibration')
    by_fe = {j['raw']: j for j in jobs.values()}
    require(list(stages) == [g for g, j in by_fe.items() if j['time'] >= 40000000000], 'missing RAW stage')
    regs = (directory/'regs-55.bin').read_bytes()
    require(len(regs) == live.color.COLD_REGS and digest(regs) == jobs[58]['registers'], 'calibration color')
    scene = live.marked_scene((directory/'replay/scene.bin').read_bytes(), cfg['initial']['../scene.bin'])
    samples = {}
    for i, line in enumerate(lines):
        if line.startswith('LC fe '):
            g = int(line.split()[2])
            require(g not in samples, 'duplicate FE sample')
            samples[g] = live.render(lines[i:i+3], by_fe[g], g)
    with tempfile.TemporaryDirectory() as tmp:
        sensor, lib = compile_model(model, iip, Path(tmp), route)
        out = ct.create_string_buffer(MID+NV12)
        for g in [55, *stages]:
            job = by_fe[g]
            raw = render(sensor, scene, samples[g], g)
            require(len(raw) == 3040*1138 and digest(raw) == job['hashes'][0], 'sensor replay differs')
            lib.frame(regs, raw, out)
            data = out.raw
            h = [digest(raw), digest(data[:Y]), digest(data[Y:MID]), digest(data[MID:])]
            if observe is not None:
                observe(g, regs, raw, data[:MID])
            if g == 55:
                require(h[:3] == job['hashes'] and h[-1] == ref['sha256'], 'calibration is not byte exact')
            else:
                require(job['pitch'] == 2016 and job['hashes'][1:] != h[1:3]
                        and stages[g] == (job['time'], h), 'wrong color source or input binding')
    return dict(reference=ref, route=digest(route), exposure_ref=samples[55]['exposure'],
                exposure_active=sorted({samples[g]['exposure'] for g in stages}))


def single(directory, binary):
    cfg, folder, lines = fidelity.envelope(directory/'replay', directory.with_suffix('.log'))
    key = cfg['schedule']
    expected = dict(preroll_early=60, live300=300, live360=360)[key]
    require(cfg['binary'] == binary and cfg['observer'] == 'rec' and cfg['end_at'] == ENDS.get(key, 48)
            and cfg['arm'] == 'late' and cfg['lane'] == cfg['build'].replace('C1.', '1')
            and cfg['settings'] == list(map(list, live.request(1, 10, 'nlog')))
            and cfg['bars'] == '1' and cfg['medium'] == 'record' and cfg['dump_w1'] and set(cfg['quit_resets']) <= {'record', 'defaults'},
            'wrong diagnostic or reset')
    clock = clock_evidence(lines, cfg['end_at'])
    run = json.loads((folder/'run.json').read_text())
    events, trace = [[json.loads(s) for s in (folder/(name+'.jsonl')).read_text().splitlines()]
                     for name in ('events', 'ddc')]
    require(run['keys'] == KEYS[key] and [s for s in lines if s.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD 0 36000'] and events == run['events']
            and late.rec.classification(events, trace) == 'closed' and not any(r[0] == 'probe_error' for r in trace)
            and [r[2]['report'] for r in trace if r[0] == 'handler'] == [[1, 18], [0, 18]], 'guest control')
    late.cold.verify_transport(trace[:next(i for i, r in enumerate(trace) if r[0] == 'handler')+1])
    pointer = late.cold.verify_flow(events, cfg['build'])
    movie = folder/'DSC_0001.MOV'
    late.cold.check_card(folder/'card.img', movie)
    with patch.dict(pre.KEYS, KEYS):
        times = pre.transition(cfg, trace, lines, pointer)
    epochs = pre.profiles(directory, folder, cfg, lines, times)
    stages, takes, nals = queue(lines, times['accepted'], expected)
    banks, end = avc.inputs.batches(lines, cfg['build'], events, nals, True)
    require(times['accepted'] < nals[0][0] < times['finished'] < end, 'wrong recording interval')
    report = dict(build=cfg['build'], host=host_status(cfg), timing=clock, coverage=coverage(lines, times, takes),
                quit_resets=cfg['quit_resets'], schedule=KEYS[key], times=times, epochs=epochs, banks=len(banks),
                log=digest(directory.with_suffix('.log').read_bytes()),
                stages=len(stages), unused=[g for g in stages if g < takes[0]['source_fe'] or
                                           g > takes[-1]['source_fe']], frames=takes)

    for name in ('qmp_barriers', 'qemu_exit'):
        if name in cfg:
            report[name] = cfg[name]
    return report, cfg, lines, stages, movie, nals


def verify(directory, model, iip):
    report, cfg, lines, stages, movie, nals = single(directory, EXPECTED)
    report['movie'] = avc.movie(movie, nals, report['frames'])
    report['proof'] = prove(directory, cfg, lines, stages, model, iip)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--model', type=Path, required=True, help='pinned upstream qemu directory')
    parser.add_argument('--iip', type=Path, required=True, help='IIP sources from the linked model')
    args = parser.parse_args()
    result = verify(args.directory, args.model, args.iip)
    print(json.dumps(result, indent=2, sort_keys=True))
    if result['host'] != 'PASS' or result['movie']['clock'] != 'PASS':
        raise SystemExit(1)
