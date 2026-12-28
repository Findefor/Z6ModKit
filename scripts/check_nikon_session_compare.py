"""Cross two measured mode-10 RAWs and profiles in the offline model, never in the guest."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import check_nikon_direct_color as direct
import check_nikon_exposure_profile as exposure
import check_nikon_fidelity as fidelity
import check_nikon_live_color as live
import check_nikon_raw_precision as precision
import check_nikon_stream as stream
from check_nikon_cold import require
from check_nikon_phase_entry import MASTER
from run_nikon_ddc import host_status

TONES = ('off', 'nlog')
W, H = precision.W, precision.H


def events(path, cfg):
    """Hash the complete observer, retaining only this boot's record-side traces."""
    digest = sha256()
    rows = []
    build = cfg['build']
    record = False
    cases, ends, trailer = [], 0, None
    with path.open('rb') as log:
        for line in log:
            digest.update(line)
            if line.startswith(b'Case: '):
                cases.append(line.decode('ascii').strip())
                record = line.strip() == f'Case: {build} record'.encode()
            if line.strip() == b'VTIME-END':
                ends += 1
            require(b'VTIME-ERROR' not in line and b' fault ' not in line[:28], 'interrupted observer')
            if line.startswith(b'{"arm"'):
                trailer = json.loads(line)
            if record and line.startswith((b'LC fe ', b'FE34 ', b'TP ', b'PX ', b'VF ', b'BY ', b'DI ')):
                rows.append(line.decode('ascii').rstrip())
    require(cases == [f'Case: {build} defaults', f'Case: {build} record']
            and ends == 2 and trailer == cfg, 'wrong or truncated observer')
    return rows, digest.hexdigest()


def selected_job(lines, folder, cfg, fe):
    """The caller selects a verified FE. Independently rebind the original job and its PX input."""
    jobs, writes, reads, _ = fidelity.traffic(lines, False, long_session=True, unbound=[])
    stream.stable_inputs(lines, writes, reads)
    events, trace = ([json.loads(line) for line in (folder/f).read_text().splitlines()]
                     for f in ('events.jsonl', 'ddc.jsonl'))
    life = direct.prod.life
    rows = life.bind(lines, trace, cfg['sites'], cfg['cells'], [e for e in events if e[0] == 'key4'])
    start = direct.prod.one(rows, 'accepted')['t']
    keys = direct.prod.pick(rows, 'key')
    require(len(keys) == 2 and keys[-1]['phase'] == 3 and all(k['args'] == [0, 1] for k in keys),
            'missing manual STOP')
    index, read = live.once([(i, r) for i, r in reads.items() if r['generation'] == fe],
                            'not a unique matched FE input')
    w = writes[read['writer']]
    dev = w['develop']
    job = jobs[dev]
    require(job['raw'] == fe and job['pitch'] == 2016 and w['status'] == 'matched_scope'
            and start < job['time'] <= w['time'] < read['time'] < keys[-1]['t']
            and [s for s in lines if s.startswith('FE34 ') and int(s.split()[2]) == fe] ==
            [f"FE34 {job['time']} {fe} 2022 1138 15"], 'different or unbound FE job')
    frame = (folder/'aux'/f'input-{index}.bin').read_bytes()
    require(len(frame) == live.W1_Y*3//2
            and [live.digest(frame[:live.W1_Y]), live.digest(frame[live.W1_Y:])] == read['planes']
            and [s for s in lines if s.startswith('DI ') and int(s.split()[2]) == index] ==
            ['DI %d %d %d %s %s %s' % (read['time'], index, read['slot'], *read['pair'], live.digest(frame))],
            'foreign input')
    return job, dev, index


def capture(folder, fe, tone, master, scene, lib):
    fixture = (folder/'fixture.json').read_bytes()
    cfg = json.loads(fixture)
    build = cfg['build']
    require(type(fe) is int and fe > 0 and build in ('C1.62', 'C1.70')
            and cfg['master'] == live.digest(master) == MASTER['1'+build[-2:]]
            and cfg['pin'] == fidelity.cold.PIN and host_status(cfg) == 'PASS'
            and cfg['case'] == cfg['medium'] == 'record' and cfg['arm'] == 'sham' and cfg['bars'] == '1'
            and cfg['initial']['../scene.bin'] == live.digest(scene), 'different build, scene or incomplete host')
    for f in ('run.json', 'events.jsonl', 'ddc.jsonl'):
        require(live.digest((folder/f).read_bytes()) == cfg['final'][f], 'different guest ledger')
    lines, boot = events(folder/'points.log', cfg)
    job, dev, index = selected_job(lines, folder, cfg, fe)
    regs = (folder/'aux'/f'regs-{fe}.bin').read_bytes()
    require(live.digest(regs) == job['registers'], 'register bytes differ')
    status, profile = direct.fingerprint(regs, master, build, tone)
    require(status == tone, 'partial profile')
    sample = live.render(lines, job, fe)
    raw = live.render_scene(lib, live.marked_scene(scene, cfg['initial']['../scene.bin']), sample, fe)
    require(len(raw) == live.color.COLD_RAW and live.digest(raw) == job['hashes'][0], 'different RAW')
    info = dict(build=build, boot=boot, fixture_sha256=live.digest(fixture), fe=fe, dev=dev,
                exposure=sample['exposure'], green=sample['green'], gains=sample['gains'], compand=sample['compand'],
                raw_sha256=job['hashes'][0], regs_sha256=job['registers'], profile_sha256=profile['digest'],
                source_sample=index+1, raw_ns=job['time'], measured_planes=job['hashes'][1:])
    return info, raw, regs


def delta(a, b):
    """Signed changes in the original sample grids, not a difference of RGB previews."""
    diff = b.astype(np.int16)-a.astype(np.int16)
    return dict(changed=int(np.count_nonzero(diff)), mean_delta=float(diff.mean()),
                mae=float(np.abs(diff).mean()), max_abs=int(np.abs(diff).max()))


def raw_difference(a, b):
    require(len(a) == len(b) == live.color.COLD_RAW, 'wrong packed RAW length')
    left, right = map(precision.unpack_raw12, (a, b))
    return dict(equal=a == b, changed_bytes=int(np.count_nonzero(np.frombuffer(a, 'u1') !=
                                                                np.frombuffer(b, 'u1'))),
                raw12=delta(left, right), off=exposure.raw_summary(a), nlog=exposure.raw_summary(b))


def planes(frame, taps):
    """One pre-clamp triple per 2×2 block. Verify the tap against every stored code."""
    require(len(frame) == live.color.COLD_FRAME and taps.shape == (W*H//4, 3)
            and np.isfinite(taps).all(), 'incomplete MIPU output or tap')
    codes = live.color.quantize(taps).reshape(H//2, W//2, 3)
    y, cb, cr = exposure.split8(frame)
    require(np.array_equal(y, codes[:, :, 0].repeat(2, 0).repeat(2, 1))
            and np.array_equal(cb, codes[:, :, 1]) and np.array_equal(cr, codes[:, :, 2]),
            'tap differs from stored Y/C')
    report = {}
    for i, (name, plane) in enumerate(zip(('y', 'cb', 'cr'), (y, cb, cr))):
        values = taps[:, i]
        report[name] = dict(min=int(plane.min()), max=int(plane.max()), mean=float(plane.mean()),
                            samples=plane.size, at_0=int(np.count_nonzero(plane == 0)),
                            at_255=int(np.count_nonzero(plane == 255)),
                            below_0_blocks=int(np.count_nonzero(values < 0)),
                            above_255_blocks=int(np.count_nonzero(values > 255)),
                            max_before_clamp=float(values.max()))
    return dict(sha256=live.digest(frame), y_sha256=live.digest(frame[:live.color.COLD_Y]),
                c_sha256=live.digest(frame[live.color.COLD_Y:]), planes=report)


def difference(left, right):
    return {name: delta(a, b) for name, a, b in zip(('y', 'cb', 'cr'),
                                                   exposure.split8(left), exposure.split8(right))}


def cross(captures, exe, tap):
    """Keep complete register snapshots intact. Compare each diagonal to guest Y/C."""
    frames, cells = {}, {}
    for source in TONES:
        info, raw, _ = captures[source]
        for profile in TONES:
            regs = captures[profile][2]
            frame = subprocess.check_output([exe], input=regs+raw)
            tapped, codes = precision.replay(tap, regs, raw, 2016, tapped=True)
            require(frame == tapped, 'instrumented replay changed Y/C')
            cell = planes(frame, codes)
            if source == profile:
                require([cell['y_sha256'], cell['c_sha256']] == info['measured_planes'],
                        'diagonal differs from measured MIPU Y/C')
            frames[source, profile] = frame
            cells[f'{source}_{profile}'] = dict(cell, diagonal=source == profile)
    for source in TONES:
        if captures['off'][1] == captures['nlog'][1]:
            require(frames['off', source] == frames['nlog', source], 'identical RAW rendered differently')
    return frames, cells


def diagram(frames, captures):
    """One 1:1 full-range BT.709 RGB preview. No per-image normalization or LUT."""
    margin, gap, head, label = 32, 24, 108, 58
    width, height = 2*W+2*margin+gap, 2*(H+label)+head+gap+margin
    canvas = np.full((height, width, 3), (18, 23, 30), dtype=np.uint8)
    build = captures['off'][0]['build']
    labels = [(margin, 20, 34, f'{build}    MIPU REPLAY    /    CALCULATED - NOT MOV FRAMES'),
              (margin, 66, 23, 'Same RAW across each row    /    Full-range BT.709    /    No LUT    /    1 to 1')]
    for row, source in enumerate(TONES):
        info = captures[source][0]
        for col, profile in enumerate(TONES):
            x = margin+col*(W+gap)
            y = head+row*(H+label+gap)
            role = 'DIAGONAL VERIFIED' if source == profile else 'CROSS REPLAY'
            title = 'Off' if profile == 'off' else 'Full N-Log'
            raw = 'Off' if source == 'off' else 'N-Log'
            labels.append((x, y+10, 25, f'{title}    /    {raw} RAW FE{info["fe"]}    '
                                        f'{info["raw_sha256"][:12]}    /    {role}'))
            canvas[y+label:y+label+H, x:x+W] = exposure.preview(frames[source, profile])
    fonts = ('/System/Library/Fonts/Menlo.ttc', '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf')
    font = next((f'fontfile={name}' for name in fonts if Path(name).is_file()), 'font=monospace')
    filters = ','.join(f'drawtext={font}:text={text}:x={x}:y={y}:fontsize={size}:fontcolor=white'
                       for x, y, size, text in labels)
    png = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-xerror', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
        '-s', f'{width}x{height}', '-i', 'pipe:0', '-vf', filters, '-frames:v', '1',
        '-threads', '1', '-pix_fmt', 'rgb24', '-c:v', 'png', '-f', 'image2pipe', 'pipe:1'],
        input=canvas.tobytes())
    require(png.startswith(b'\x89PNG\r\n\x1a\n') and png.endswith(b'IEND\xaeB\x60\x82'), 'incomplete PNG')
    return png


def compare(off, nlog, master, model, scene, off_fe, log_fe, png=None):
    if not __debug__:
        raise RuntimeError('run with assertions enabled')
    require(png is None or not png.exists(), 'PNG already exists')
    image, scene_bytes = master.read_bytes(), scene.read_bytes()
    with TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        lib, exe = live.compile_replay(model, scratch)
        _, tap = precision.compile_replays(model, scratch)
        captures = {'off': capture(off, off_fe, 'off', image, scene_bytes, lib),
                    'nlog': capture(nlog, log_fe, 'nlog', image, scene_bytes, lib)}
        first, second = captures['off'][0], captures['nlog'][0]
        require(first['build'] == second['build'] and first['boot'] != second['boot'],
                'different build or same boot')
        frames, cells = cross(captures, exe, tap)
    result = dict(status='PASS', scope='calculated MIPU replay only, not MOV evidence', build=first['build'],
                  master_sha256=live.digest(image), scene_sha256=live.digest(scene_bytes),
                  sources={tone: captures[tone][0] for tone in TONES},
                  raw=raw_difference(captures['off'][1], captures['nlog'][1]), cells=cells,
                  profile_delta={tone: difference(frames[tone, 'off'], frames[tone, 'nlog']) for tone in TONES},
                  raw_delta={tone: difference(frames['off', tone], frames['nlog', tone]) for tone in TONES},
                  diagonal_delta=difference(frames['off', 'off'], frames['nlog', 'nlog']))
    if png is not None:
        data = diagram(frames, captures)
        with png.open('xb') as output:
            output.write(data)
        result.update(png_sha256=live.digest(data), display='BT.709 full range to RGB, no LUT, 1:1')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('off', 'nlog', 'master', 'model', 'scene'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--off-fe', required=True, type=int)
    parser.add_argument('--log-fe', required=True, type=int)
    parser.add_argument('--png', type=Path, help='new 2x2 PNG, never overwrite')
    print(json.dumps(compare(**vars(parser.parse_args())), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
