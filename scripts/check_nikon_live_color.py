"""Read a matched cold FE55 triplet, never construct or transfer color registers."""
import argparse
import ctypes as ct
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import check_nikon_color_fidelity as color
import check_nikon_fidelity as fidelity
import check_nikon_lineage as lineage
import check_nikon_rec as rec
import check_nikon_nlog_scale as scale
from check_nikon_raw_precision import unpack_raw12
from check_nikon_cold import require
from check_nikon_rgb_route import BASE, HLG
from check_nikon_w8_transition import correlate_stops
from check_tone_bank_pixels import RGB, SITES, Y_GAINS
from relink_nikon_live_color import EXPECTED
from run_nikon_ddc import PATH_SITES, REC_SITES, request

FE, DEV = 55, 58
TONES = {'off': (0, 0), 'nlog': (1, 0), 'hlg': (0, 1)}
W1_Y = 1920 * 1080


def digest(data):
    return sha256(data).hexdigest()


def once(values, reason):
    require(len(values) == 1, reason)
    return values[0]


def rom_match(image, build, tone, regs):
    """Compare every padded window, not a prefix or just one shared channel."""
    ordinary, log = SITES[build][2:4]
    starts = {'off': ordinary, 'nlog': log, 'hlg': HLG[build]}
    matches = []
    for name, start in starts.items():
        offsets = [start-BASE+410*(i % 2 if name == 'off' else i) for i in range(6)]
        if all(regs[o:o+412] == image[a:a+410]+bytes(2) for o, a in zip(RGB, offsets)):
            matches.append(name)
    require(matches == [tone], 'wrong or ambiguous live RGB windows')
    return hex(starts[tone])


def conversion(lines, build, tone, generation=FE):
    """CPU0 record pair in the interval leading to the selected job."""
    selected = [s for s in lines if s.startswith('LT profile 0 ') or s.startswith('VF ') and ' job ' in s]
    i = once([i for i, s in enumerate(selected) if f' job {generation} ' in s], 'job not unique')
    require(i >= 3 and f' job {generation-1} ' in selected[i-3] and selected[i-2] == selected[i-1]
            and selected[i-1].startswith('LT profile 0 '), 'wrong conversion interval')
    record, choice, pointer, value = [int(x, 16) for x in selected[i-1].split()[3:]]
    preset = (fidelity.cold.PRESETS[build]['STANDARD'] if tone == 'off'
              else {'C1.70': 0x119ee338, 'C1.62': 0x119d59e8}[build])
    require(record and choice == 1 and pointer == preset
            and value == {'off': 0x84888c, 'nlog': 0x808080, 'hlg': 0x828284}[tone], 'wrong CPU0 preset')
    return dict(pointer=hex(pointer), converted=hex(value))


def render(lines, job, generation=FE):
    """One FE parameter sample just ahead of the PX digest of this exact RAW."""
    i = once([i for i, s in enumerate(lines) if s.startswith(f'LC fe {generation} ')], 'missing FE parameters')
    fields = lines[i].split()[3:]
    require(len(fields) == 19 and lines[i+1] == f'TP {job["time"]} raw {generation}'
            and lines[i+2].endswith(' '+job['hashes'][0]), 'unbound FE render')
    shape = list(map(int, fields[:7]))
    exposure = float.fromhex(fields[7])
    green = list(map(int, fields[8:10]))
    gains = list(map(float.fromhex, fields[10:14]))
    addrs = fields[15:]
    require(shape == [6064, 1138, 2022, 1138, 2, 0, 3040] and 0 < exposure < float('inf')
            and gains == [(sum(green)//2)/4096]*4 and len(set(addrs)) == 4
            and addrs[job['mirror'].bit_length()-1] == job['address'], 'wrong FE geometry, gain or slot')
    return dict(shape=shape, exposure=exposure, green=green, gains=gains, compand=fields[14],
                slot=job['mirror'], raw_address=job['address'])


def exposures(lines, jobs, fe):
    """Check stability across *observed renders*, not a preconfigured sensor setting."""
    require(sum(s.startswith('LC fe ') for s in lines) == len(jobs), 'missing or extra FE samples')
    # Each LC is immediately before TP raw and PX raw. Restrict render's lookup to that triple.
    by_raw = {j['raw']: j for j in jobs.values()}
    values = [render(lines[i:i+3], by_raw[int(s.split()[2])], int(s.split()[2]))
              for i, s in enumerate(lines) if s.startswith('LC fe ')]
    return dict(count=len(values),
                exposure_values=sorted({v['exposure'] for v in values}),
                gain_values=sorted({tuple(v['green']) for v in values}),
                matches_fe55=sum(v['exposure'] == fe['exposure'] and v['green'] == fe['green']
                                 for v in values))


def require_silent_avc(lines, reads, nals):
    """No encoder activity, including slot-only or reset-only traces."""
    require(not reads and not nals, 'unexpected encoder activity')
    for line in lines:
        fields = line.split()
        require(fields[:1] not in (['DI'], ['OW'])
                and not (fields[:1] == ['TP'] and
                         (fields[2:3] == ['sync'] or fields[2:4] == ['slot', '1084'])),
                'unexpected encoder activity')


def require_no_avc_artifacts(directory, folder):
    events = (folder/'events.jsonl').read_text().splitlines()
    require(not any(directory.glob('input-*.bin'))
            and not any(json.loads(event)[0] == 'owner' for event in events),
            'unexpected encoder activity in capture artifacts')


def state(report, trace, config, lines, tone, developed, written, reads, nals):
    log, hlg = TONES[tone]
    mask = 512*log + 1024*hlg
    decision = once(report['decisions'], 'need one REC condition')
    require(report['observed_keys'] == 1 and report['keys'] == 'v@20,r@35'
            and (5, fidelity.cold.FREE) in report['slot']
            and decision['live'] == [0, log, hlg, 0, 0] and decision['gate'] == [1, log, hlg]
            and decision['cache'][1:] == [int(not mask), mask] and not decision['inhibit']
            and decision['scalar'] == int(not mask), 'wrong live state or condition')
    sites = config['sites']
    idx = int(config['build'] == 'C1.62')
    required = ('commit', 'key', 'condition', 'result', 'intent', 'accepted')
    require(all(sites[k] == v[idx] for k, v in {**REC_SITES, **PATH_SITES}.items()
                if k in required) and sites['intent'] == (0x103ec07c, 0x103ed7a0)[idx],
            'wrong observation PCs')
    timeline = correlate_stops(lines, trace, sites, required)
    key = once([r for r in timeline if r['tag'] == 'key'], 'unpaired REC')
    commit = [r for r in timeline if r['tag'] == 'commit' and r['time_ns'] < key['time_ns']][-1]
    edges = [r for r in timeline if r['tag'] != 'commit']
    require([r['tag'] for r in edges] == ['key', 'condition', 'result'] + ([] if mask else ['intent', 'accepted'])
            and commit['time_ns'] < developed < written < 35_000_000_000 <= key['time_ns']
            and all(r['state']['snapshot_tone'] == [0, log, hlg] and r['state']['sink'] == 1
                    and r['state']['0x168c'] == 1 for r in [commit, *edges[:3]]),
            'wrong sink, snapshot, or order of commit, W1 and REC')
    if mask:
        require(report['stage'] == 'no_intent_observed', 'unexpected REC intent')
        require_silent_avc(lines, reads, nals)
    else:
        require(report['stage'] == 'no_stop_observed' and nals and 0 in reads
                and reads[0]['time'] > edges[-1]['time_ns'] and reads[0]['writer'] is not None,
                'no positive Off AVC control')
        require(reads[0].get('generation') == 108, 'first Off AVC read lacks confirmed FE108')
    return dict(cache=decision['cache'], scalar=decision['scalar'], commit_ns=commit['time_ns'],
                edges_ns={r['tag']: r['time_ns'] for r in edges}, reads=len(reads), nals=len(nals),
                first_read=reads.get(0))


def branch(lines, write):
    """Bind paths to the same evaluator, rather than to a recurring turn number."""
    bus = write['bus']
    ms, turn = write['time']//10**6, bus['turn']
    paths = [s.split() for s in lines if s.startswith(f'PX {ms} path {turn} ')]
    require([int(p[4]) for p in paths] == [3, 1, 2, 4] and bus['cached'], 'wrong branch order')
    calls = lineage.producer_calls(lines)
    evidence = {}
    for path, shape, expected in zip(paths, [(1024, 576, 1024), (1920, 1080, 1920),
                                             (1920, 1080, 2880), (1024, 576, 1024)],
                                    ['w3<31<2a<(10000000)14<3d<2d<(10000000)w8', None,
                                     'w2<36<29<(10000000)14*', 'w4<37<2b<(10000000)14*']):
        win = int(path[4])
        require(tuple(map(int, path[7:])) == (*shape, shape[-1]), 'wrong output shape')
        if expected:
            require(calls[DEV, turn, win] == (int(path[5], 16), 0, 0, expected), 'different shared output')
        else:
            require(path[5:7] == write['pair'], 'different W1 pair')
        evidence[win] = path[5:7]
    return evidence


def journal(directory, lines, job, write, jobs):
    seals = [(int(r[2]), int(r[3]), r[4]) for r in map(str.split, lines) if r[:2] == ['JR', 'seal']]
    data = lineage.sealed(directory, seals)
    bus = write['bus']
    row = dict(develop=DEV, iip_turn=bus['turn'], w8_base=bus['base'], w1_ns=write['time'],
               bytes=bus['bytes'], pitch=job['pitch'], stores=job['stores'], generation=FE)
    proof = lineage.observe(data, row, lines, None, lineage.producer_calls(lines), jobs, {})
    require(proof['reader'] == 3 and proof['mixed_rows'] == 0, 'not a single W3 read source')
    return proof


def w1_pixels(directory, write):
    frame = (directory/f'w1-{DEV}.bin').read_bytes()
    taps = [frame[1920*525+260+200*i] for i in range(8)]
    require(len(frame) == W1_Y*3//2 and taps == write['taps']
            and [digest(frame[:W1_Y]), digest(frame[W1_Y:])] == write['planes'], 'wrong W1 pixels')
    return frame


def compile_replay(source, tmp):
    for name, expected in {
            'iip_model.c': '66d7c4844ba12ac59b34656c729aae11bb53f262ff8c49187e236c35b06c6541',
            'z6ii_fw.h': '3f8ba0ec541d2c2852b404a5c0d2d6226816d962037a97d22e21d32cb1c073fd'}.items():
        require(digest((source/name).read_bytes()) == expected, 'wrong '+name)
    lib = scale.frontend(source, tmp)
    driver = tmp/'cold.c'
    driver.write_text(color.COLD_C)
    exe = tmp/'cold'
    subprocess.run(['cc', '-std=c11', '-O2', '-I', tmp, '-o', exe, driver,
                    tmp/'mipu_model.c', '-lm'], check=True)
    return lib, exe


def scene_replay(lib, path, expected, sample, raw):
    scene = marked_scene(path.read_bytes(), expected)
    require(render_scene(lib, scene, sample, FE) == raw, 'full Sensor/FE replay differs')
    return digest(scene.tobytes())


def marked_scene(data, expected):
    require(digest(data) == expected == '6be9a2c779b0598794ea661b47e2eabbd503da74bd46c111f2755893886c0d81'
            and data[:16] == b'NKSCENE1'+struct.pack('<II', 6064, 4040), 'wrong scene')
    return np.frombuffer(data, '<u2', offset=16).reshape(4040, 6064).copy()


def render_scene(lib, scene, sample, generation):
    for bit in range(8):
        scene[1580:2300, 672+600*bit:1272+600*bit] = 1480 if generation & (1 << bit) else 1012
    sensor = scale.Scene(6064, 4040, scene.ctypes.data_as(ct.POINTER(ct.c_uint16)))
    iw, ih, ow, oh, depth, dpcm, pitch = sample['shape']
    require(0 < iw <= 6064 and 0 < ih <= 4040 and (ow, oh, depth, dpcm, pitch) == (2022, 1138, 2, 0, 3040),
            'unexpected FE job')
    job = scale.FeJob(iw, ih, 0, 0, ow, oh, depth, dpcm, pitch, sample['exposure'],
                      (ct.c_float*4)(*sample['gains']), None)
    out = (ct.c_uint8 * (pitch*oh))()
    require(lib.fe_render(ct.byref(sensor), ct.byref(job), out) == 0, 'sensor render failed')
    return bytes(out)


def pixels(regs, raw, developed, w1):
    """Interior bar taps, not an assertion that the two output grids have the same origin."""
    taps = np.arange(8)*200+320
    codes = unpack_raw12(raw)[528, taps+4]
    levels = sorted(set(map(int, codes)))
    require(len(levels) == 2 and sum(int(x == levels[-1]) << i for i, x in enumerate(codes)) == FE,
            'wrong RAW marker')
    y = np.frombuffer(developed, 'u1', color.COLD_Y).reshape(-1, 2014)[524, taps]
    trace = color.stages(np.repeat(codes[:, None], 3, axis=1), regs)
    require(np.array_equal(color.quantize(trace['full_codes'])[:, 0], y), 'flat bar prediction mismatch')
    return dict(raw=codes.tolist(), developed=y.tolist(), w1=[w1[1920*525+260+200*i] for i in range(8)],
                stages={k: v[[3, 0]].tolist() for k, v in trace.items()})


def arm(directory, tone, lib, exe):
    config, folder, lines = fidelity.envelope(directory/'replay', directory.with_suffix('.log'))
    build = config['build']
    require(config['binary'] == EXPECTED and config['observer'] == 'rec' and config['bars'] == '1'
            and config['dump_w1'] and config['schedule'] == 'live_color' and config['end_at'] == 36
            and config['medium'] == 'record' and config['settings'] == list(map(list, request(1, 10, tone)))
            and not config['quit_resets'], 'wrong build, observer, request, timing or host failure')
    report = rec.check(directory)
    if tone != 'off':
        require_no_avc_artifacts(directory, folder)
    trace = [json.loads(s) for s in (folder/'ddc.jsonl').read_text().splitlines()]
    jobs, writes, reads, nals = fidelity.traffic(lines, False, long_session=True)
    job = jobs[DEV]
    w = once([w for w in writes if w['develop'] == DEV], 'no unique W1')
    require(job['raw'] == FE and job['pitch'] == 3024 and w['raw_candidate'] == w['marker'] == FE
            and w['status'] == 'matched_scope', 'not current wide input')
    fe = render(lines, job)
    regs, raw, frame, fixture = color.cold_fixture(directory/f'develop-{FE}.bin', lines)
    require(fixture['develop_generation'] == DEV and fixture['time_ns'] == job['time']
            and fixture['registers_sha256'] == job['registers'], 'different developer')
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        image = flash.read(fidelity.cold.graph.Graph(fidelity.cold.graph.ROOT).nodes[
            'claim.nikon-ddc']['runs'][build]['size'])
    require(digest(image) == config['master'], 'wrong embedded master')
    rgb = rom_match(image, build, tone, regs)
    scene = scene_replay(lib, directory/'replay/scene.bin', config['initial']['../scene.bin'], fe, raw)
    require(subprocess.check_output([exe], input=regs+raw) == frame, 'full MIPU replay differs')
    w1 = w1_pixels(directory, w)
    gain_ranges = [[int(min(t)), int(max(t))] for t in (color.table(regs, o, 257) for o in Y_GAINS)]
    result = dict(build=build, initial=config['initial'], source=scene, fe=fe, fixture=fixture,
                  conversion=conversion(lines, build, tone), renders=exposures(lines, jobs, fe),
                  rgb_rom=rgb, gain_ranges=gain_ranges, planes=w['planes'], w1_ns=w['time'],
                  paths=branch(lines, w), journal=journal(directory, lines, job, w, jobs),
                  bars=pixels(regs, raw, frame, w1),
                  rec=state(report, trace, config, lines, tone, job['time'], w['time'], reads, nals))
    return result, (raw, frame[:color.COLD_Y], frame[color.COLD_Y:], w1[:W1_Y], w1[W1_Y:]), regs


def triplet(arms):
    common = []
    for tone in TONES:
        r = arms[tone]
        common.append((r['build'], r['source'], {k: v for k, v in r['initial'].items() if k != 'flash.img'},
                       r['rec']['cache'][0]))
    require(common[0] == common[1] == common[2] and 'card.img' in common[0][2], 'unmatched initial inputs')
    require(len({r['initial']['flash.img'] for r in arms.values()}) == 3, 'reused flash')
    require(len({tuple(r['fixture']['knobs']['rgb_windows_sha256']) for r in arms.values()}) == 3,
            'shared RGB')
    require(arms['nlog']['gain_ranges'] == [[4096, 4096]]*4, 'non-unity N-Log gains')
    require(len({tuple(r['planes']) for r in arms.values()}) == 3, 'no W1 distinction')


def same_raw(arms, data):
    """The two override arms need not pick the same mirror. Compare their actual bytes."""
    log, hlg = (arms[k] for k in ('nlog', 'hlg'))
    require(data['nlog'][0] == data['hlg'][0], 'unmatched N-Log and HLG RAW')
    for key in ('rggb_q8', 'pre_offset', 'post_offset', 'tone_offset',
                'primary_q10', 'ycc_q9', 'gain_weights'):
        require(log['fixture']['knobs'][key] == hlg['fixture']['knobs'][key], 'different '+key)
    require(log['gain_ranges'][:2] == hlg['gain_ranges'][:2] == [[4096, 4096]]*2
            and log['bars']['stages']['tone_index'] == hlg['bars']['stages']['tone_index']
            and log['bars']['stages']['rgb_q15'] != hlg['bars']['stages']['rgb_q15']
            and data['nlog'][1] != data['hlg'][1] and data['nlog'][3] != data['hlg'][3],
            'uncontrolled lookup contrast')
    for r in arms.values():
        require(r['renders']['count'] == r['renders']['matches_fe55'], 'unstable scale or gain')
        require(r['bars']['developed'] == r['bars']['w1'], 'different W1 bar levels')


def crossing(exe, captures, registers):
    """Host only: intact FE buffers × intact register files. No IIP or guest continuation."""
    controls = {}
    for source, (raw, y, c, _, _) in captures.items():
        row = {}
        for profile, regs in registers.items():
            frame = subprocess.check_output([exe], input=regs+raw)
            require(len(frame) == len(y)+len(c), 'short crossed developer output')
            yy, cc = frame[:len(y)], frame[len(y):]
            if profile == source:
                require((yy, cc) == (y, c), 'diagonal differs from guest')
            row[profile] = dict(y_sha256=digest(yy), c_sha256=digest(cc),
                                bar_y=[yy[524*2014+x] for x in (920, 320)],
                                changed_y=int(np.count_nonzero(np.frombuffer(yy, 'u1') != np.frombuffer(y, 'u1'))),
                                changed_c=int(np.count_nonzero(np.frombuffer(cc, 'u1') != np.frombuffer(c, 'u1'))))
        require(len({r['y_sha256'] for r in row.values()}) == len(registers),
                'indistinguishable whole-register control')
        controls[source] = row
    return controls


def longer_control(directory, short):
    """Check the older observer independently, without transferring its absent FE parameters."""
    config, folder, lines = fidelity.envelope(directory/'replay', directory.with_suffix('.log'))
    report = rec.check(directory)
    require(config['binary'] == 'f71d53cc78dea91e132f5a2928911177c25816ce8355f1ba5888bebcac48ba61'
            and config['end_at'] == 48 and config['observer'] == 'rec' and config['bars'] == '1'
            and report['build'] == short['build'] == 'C1.70' and report['host'] == 'PASS'
            and report['keys'] == 'v@20,r@35,r@38' and report['initial'] == short['initial']
            and report['input'] == list(map(list, request(1, 10, 'nlog')))
            and report['observed_keys'] == len(report['decisions']) == 2
            and report['stage'] == 'no_intent_observed' and all(
                d['cache'] == short['rec']['cache'] and d['scalar'] == 0
                and d['live'] == [0, 1, 0, 0, 0] for d in report['decisions']), 'wrong 48 s control')
    jobs, writes, reads, nals = fidelity.traffic(lines, False, long_session=True)
    require_silent_avc(lines, reads, nals)
    require_no_avc_artifacts(directory, folder)
    w = once([w for w in writes if w['develop'] == DEV], 'wrong control W1')
    fixture = color.cold_fixture(directory/f'develop-{FE}.bin', lines)[-1]
    require(w['status'] == 'matched_scope' and w['marker'] == FE
            and w['planes'] == short['planes'] and w['time'] == short['w1_ns']
            and fixture == short['fixture'] and journal(directory, lines, jobs[DEV], w, jobs) == short['journal'],
            'changed W1 witness')
    w1_pixels(directory, w)
    return dict(observed_keys=2, stage=report['stage'], matches_fe55=True, loads=0, nals=0)


def compare(directories, source):
    require(len(directories) == len(TONES), 'expected Off, N-Log and HLG')
    with TemporaryDirectory() as tmp:
        lib, exe = compile_replay(source, Path(tmp))
        arms, data, registers = {}, {}, {}
        for tone, directory in zip(TONES, directories):
            arms[tone], data[tone], registers[tone] = arm(directory, tone, lib, exe)
        triplet(arms)
        same_raw(arms, data)
        delta = {}
        for a, b in [('off', 'nlog'), ('off', 'hlg'), ('nlog', 'hlg')]:
            delta[a+'-'+b] = {name: int(np.count_nonzero(np.frombuffer(x, 'u1') != np.frombuffer(y, 'u1')))
                              for name, x, y in zip(('raw_bytes', 'Y', 'C', 'W1_Y', 'W1_C'), data[a], data[b])}
        return dict(status='PASS', arms=arms, changed_bytes=delta,
                    host_only_raw_by_registers=crossing(exe, data, registers))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--model', type=Path, required=True)
    cli.add_argument('captures', type=Path, nargs=3, metavar='CAPTURE', help='Off N-Log HLG in order')
    cli.add_argument('--long-control', type=Path, help='separate C1.70 N-Log 48 s capture')
    args = cli.parse_args()
    report = compare(args.captures, args.model)
    if args.long_control:
        report['long_control'] = longer_control(args.long_control, report['arms']['nlog'])
    print(json.dumps(report, indent=2, sort_keys=True))
