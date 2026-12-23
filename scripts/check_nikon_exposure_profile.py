"""Separate sensor exposure from a measured MIPU profile in archived Live27 data."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import check_nikon_color_fidelity as color
import check_nikon_live as recording
import check_nikon_live_color as live
import check_nikon_nlog_scale as scale
import check_nikon_raw_precision as mipu
from check_nikon_cold import require
from check_nlog_tables import nlog_code


CASES = {'C1.70': (133, 134, 2.095, 16.765), 'C1.62': (138, 139, 1, 1)}
TONE = ('nlog', 'off')
BLACK14, WHITE14 = 1008, 16383
W, H = mipu.W, mipu.H
QW, QH = W // 2, H // 2
LEVELS = np.array([0, .001, .002, .004, .008, .016, .032, .06, .09, .18, .36, .72, 1.0])
SHADOWS = np.linspace(0, .01, 24)
HIGHLIGHTS = np.linspace(.035, 1., 24)
COLORS = np.asarray(color.chart.COLORS, dtype=np.float64) / 4095 * .25


def job_binding(d, job, lines, sensor, scene, exe, tap):
    g = job['raw']
    sample = live.render(lines, job, g)
    registers = (d/f'regs-{g}.bin').read_bytes()
    require(len(registers) == color.COLD_REGS and live.digest(registers) == job['registers'], 'unbound registers')
    raw = live.render_scene(sensor, scene, sample, g)
    require(live.digest(raw) == job['hashes'][0], 'archived RAW reconstruction differs')
    frame, _ = mipu.replay(exe, registers, raw, job['pitch'])
    require([live.digest(frame[:color.COLD_Y]), live.digest(frame[color.COLD_Y:])] == job['hashes'][1:],
            'archived developed Y/C differs')
    tapped, _ = mipu.replay(tap, registers, raw, job['pitch'], tapped=True)
    require(tapped == frame, 'observation tap changed archived W8 bytes')
    return registers, raw, sample, frame


def archive_sources(directory, build, sensor, exe, tap):
    cfg, folder, lines = recording.fidelity.envelope(directory/'replay', directory.with_suffix('.log'))
    require(cfg['build'] == build and cfg['binary'] == recording.EXPECTED and cfg['observer'] == 'rec'
            and cfg['schedule'] == 'preroll_early' and cfg['bars'] == '1', 'unexpected Live27 source')
    hpd = [s for s in lines if s.startswith('LAB-HPD ')]
    require(hpd == ['LAB-HPD 1 22000', 'LAB-HPD 0 36000'], 'unexpected HPD schedule')
    jobs, _, _, _ = recording.fidelity.traffic(
        [s for s in lines if not (s.startswith('TP ') and ' sync ' in s or s.startswith('VF ') and ' nal ' in s)],
        False, long_session=True)
    early, stored, e_low, e_high = CASES[build]
    first_narrow = [(dev, j) for dev, j in jobs.items() if j['pitch'] == 2016 and j['time'] > 36000000000]
    require(len(first_narrow) >= 2 and
            [(j['raw'], len(j['stores'])) for _, j in first_narrow[:2]] == [(early, 0), (stored, 2)],
            'changed first post-loss ordinary job or store evidence')
    require(jobs[live.DEV]['raw'] == live.FE and jobs[live.DEV]['pitch'] == 3024 and
            len(jobs[live.DEV]['stores']) == 2, 'missing calibration stores')
    scene = live.marked_scene((directory/'replay/scene.bin').read_bytes(), cfg['initial']['../scene.bin'])
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        size = recording.fidelity.cold.graph.Graph(recording.fidelity.cold.graph.ROOT).nodes[
            'claim.nikon-ddc']['runs'][build]['size']
        master = flash.read(size)
    require(live.digest(master) == cfg['master'], 'wrong embedded master')
    records, profiles, observed_raw, samples, previews = {}, {}, {}, {}, {}
    for key, tone, dev, job, exp in (
        ('FE55-nlog', 'nlog', live.DEV, jobs[live.DEV], e_low),
        ('early-off-without-store', 'off', *first_narrow[0], e_high),
        ('first-off-stored', 'off', *first_narrow[1], e_high),
    ):
        registers, raw, sample, frame = job_binding(directory, job, lines, sensor, scene, exe, tap)
        require(abs(sample['exposure'] - exp) < .000001, 'archived exposure changed')
        rom = live.rom_match(master, build, tone, registers)
        records[key] = {'fe': job['raw'], 'develop': dev, 'time_ns': job['time'], 'pitch': job['pitch'],
                        'stores': len(job['stores']), 'profile_rgb_runtime_va': rom,
                        'registers_sha256': job['registers'], 'exposure': sample['exposure'],
                        'frontend_digital_gain': sample['gains'], 'raw_sha256': job['hashes'][0],
                        'y_sha256': job['hashes'][1], 'c_sha256': job['hashes'][2], 'raw': raw_summary(raw)}
        if key != 'early-off-without-store':
            profiles[tone], observed_raw[tone], samples[tone] = registers, raw, sample
            previews[key] = preview(frame)[::4, ::4]
    return (profiles, observed_raw, samples, scene, previews,
            {'master_sha256': cfg['master'], 'master_load_base': '0x10020000',
             'scene_sha256': cfg['initial']['../scene.bin'], 'log_sha256': live.digest(directory.with_suffix('.log').read_bytes()), 'jobs': records})


def profile_fingerprint(registers):
    g, pre, post, offset = color.site_parameters(registers)
    return {'cfa_q8': g.tolist(), 'site_pre': pre.tolist(), 'site_post': post.tolist(), 'tone_offset': offset,
            'primary_q10': color.matrix(registers, 0xb00, 13).tolist(),
            'rgb_to_ycc_q9': color.matrix(registers, 0xb64, 12).tolist(),
            'rgb_window_sha256': [live.digest(registers[o:o+412]) for o in color.RGB],
            'gain_window_sha256': [live.digest(registers[o:o+514]) for o in color.Y_GAINS]}


def raw_summary(raw):
    sites = mipu.unpack_raw12(raw)[4:4+H, 4:4+W]
    levels = np.bincount(sites.ravel(), minlength=4096)
    return {'sites': sites.size, 'unique_codes': int(np.count_nonzero(levels)),
            'endpoint_zero': int(levels[0]), 'endpoint_4095': int(levels[4095]),
            'weighted_mean': round(float(sites.mean()), 5)}


def same_scene_raws(sensor, scene, observed, samples):
    """Keep the scene, marker, FE gain, geometry and slot terms fixed, varying exposure alone."""
    baseline = live.render_scene(sensor, scene, samples['nlog'], live.FE)
    require(baseline == observed['nlog'], 'fixed scene no longer matches FE55')
    raised = live.render_scene(sensor, scene, {**samples['nlog'], 'exposure': samples['off']['exposure']}, live.FE)
    digital_only = live.render_scene(sensor, scene, {**samples['nlog'], 'gains': samples['off']['gains']}, live.FE)
    return {'before': baseline, 'after': raised, 'digital-only': digital_only}


def tap10(codes8):
    """Diagnostic Ten-bit projection of floating pre-clamp Y/C, not an observed format."""
    return (codes8.astype(np.float64) - [0, 128, 128]) * (1023 / 255) + [0, 512, 512]


def q10(codes):
    return np.floor(np.clip(codes, 0, 1023) + .5).astype(np.int16)


def split8(frame):
    y = np.frombuffer(frame[:color.COLD_Y], dtype=np.uint8).reshape(H, W)
    c = np.frombuffer(frame[color.COLD_Y:], dtype=np.uint8).reshape(QH, W)
    return y, c[:, ::2], c[:, 1::2]


def preview(frame):
    y, u, v = split8(frame)
    cb, cr = [p.repeat(2, 0).repeat(2, 1).astype(np.float32) - 128 for p in (u, v)]
    rgb = np.stack((y + 1.5748 * cr, y - .1873 * cb - .4681 * cr, y + 1.8556 * cb), axis=-1)
    return np.rint(np.clip(rgb, 0, 255)).astype(np.uint8)


def compare_pixels(before, after):
    delta = after.astype(np.float64) - before.astype(np.float64)
    return {'changed_quads_y_cb_cr': np.count_nonzero(delta, axis=(0, 1)).tolist(),
            'mean_delta': np.round(delta.mean(axis=(0, 1)), 4).tolist(),
            'rms_codes': np.round(np.sqrt(np.mean(delta**2, axis=(0, 1))), 4).tolist()}


def contrasts(values):
    n, o = (values['before', key] for key in TONE)
    n_high, o_high = (values['after', key] for key in TONE)
    return {'profile_before': compare_pixels(o, n), 'profile_after': compare_pixels(o_high, n_high),
            'exposure_nlog': compare_pixels(n, n_high), 'exposure_off': compare_pixels(o, o_high),
            'interaction': compare_pixels(o_high-o, n_high-n)}


def cross(raws, profiles, exe, *, save_images=False):
    result, values, previews = {}, {}, {}
    for ename, raw in raws.items():
        for tone, registers in profiles.items():
            frame, taps = mipu.replay(exe, registers, raw, 3024, tapped=True)
            codes = tap10(taps).reshape(QH, QW, 3)
            values[ename, tone] = q10(codes)
            key = f'{ename}-{tone}'
            result[key] = {'raw_sha256': live.digest(raw), 'w8_sha256': live.digest(frame),
                           'y10_mean': round(float(values[ename, tone][..., 0].mean()), 5),
                           'prequant_overrange_low': np.count_nonzero(codes < 0, axis=(0, 1)).tolist(),
                           'prequant_overrange_high': np.count_nonzero(codes > 1023, axis=(0, 1)).tolist()}
            if save_images:
                previews[key] = preview(frame)[::4, ::4]
    return result, values, previews


def synthetic_raw(levels, exposure, *, nominal=False):
    """Declared linear scene mapping, not a sensor reflectance calibration."""
    if nominal:
        codes = levels * 4095  # Deliberately separate legacy RAW12/4095 convention.
    else:
        codes = np.clip(BLACK14 + levels * exposure * (WHITE14 - BLACK14), 0, WHITE14) / 4
    return np.clip(np.rint(codes), 0, 4095).astype(np.uint16)


def patchrow(patches):
    return patches[np.arange(QW) * len(patches) // QW]


def chart():
    target = np.empty((QH, QW, 3), dtype=np.float64)
    bands = {'ramp': (0, 105, np.linspace(0, 1, QW)), 'neutral': (105, 220, LEVELS),
             'colors': (220, 335, COLORS), 'shadows': (335, 450, SHADOWS), 'highlights': (450, QH, HIGHLIGHTS)}
    for start, end, samples in bands.values():
        p = patchrow(samples)
        target[start:end, :, :] = p[:, None] if p.ndim == 1 else p
    return target, bands


def pack_chart(rgb):
    mosaiced = np.empty((H, W), dtype=np.uint16)
    mosaiced[::2, ::2], mosaiced[::2, 1::2] = rgb[..., 0], rgb[..., 1]
    mosaiced[1::2, ::2], mosaiced[1::2, 1::2] = rgb[..., 1], rgb[..., 2]
    return mipu.pack_raw12(np.pad(mosaiced, ((4, 4), (4, 4)), mode='reflect'))


def patch_centers(count):
    return np.minimum(QW-1, ((np.arange(count) + .5) * QW / count).astype(int))


def chart_readings(values, raw12, bands):
    result = {}
    for name, (y0, y1, samples) in bands.items():
        y = (y0 + y1)//2
        x = patch_centers(len(samples))
        raw_inputs, outputs = raw12[y, x], values[y, x]
        if name == 'ramp':
            indices = np.flatnonzero(raw_inputs[:, 0] >= 4095)
            result[name] = {'distinct_y10': int(len(np.unique(outputs[:, 0]))),
                            'first_raw_4095_reflectance': float(samples[indices[0]]) if len(indices) else None,
                            'y10_rails': [int(np.min(outputs[:, 0])), int(np.max(outputs[:, 0]))],
                            'strict_monotonic_drops': int(np.count_nonzero(np.diff(outputs[:, 0]) < 0))}
        else:
            result[name] = {'scene': samples.tolist(), 'raw12_rgb': raw_inputs.tolist(),
                            'y10_cb10_cr10': outputs.tolist(), 'distinct_y10': int(len(np.unique(outputs[:, 0])))}
    return result


def chart_experiment(profiles, samples, tap, *, save_images):
    target, bands = chart()
    parameters = {'before': samples['nlog']['exposure'], 'after': samples['off']['exposure']}
    charts = {k: synthetic_raw(target, value) for k, value in parameters.items()}
    charts['nominal'] = synthetic_raw(target, 1, nominal=True)
    raws = {k: pack_chart(image) for k, image in charts.items()}
    report, values, previews = cross(raws, profiles, tap, save_images=save_images)
    report['contrasts'] = contrasts(values)
    for (arm, tone), read in values.items():
        key = f'{arm}-{tone}'
        report[key]['chart'] = chart_readings(read, charts[arm], bands)
        report[key]['raw_clip_sites_rgb'] = np.count_nonzero(charts[arm] >= 4095, axis=(0, 1)).tolist()
    gray_index = int(np.flatnonzero(LEVELS == .18)[0])
    for arm in ('before', 'after', 'nominal'):
        for tone in TONE:
            gray = report[f'{arm}-{tone}']['chart']['neutral']
            y = gray['y10_cb10_cr10'][gray_index]
            raw_codes = gray['raw12_rgb'][gray_index]
            trace = color.stages(np.asarray(raw_codes), profiles[tone])
            prediction = q10(tap10(trace['full_codes']))
            require(np.max(np.abs(prediction-y)) <= 1, 'gray predictor differs by more than one 10-bit code')
            report[f'{arm}-{tone}']['18_percent'] = {'raw12': raw_codes, 'ycc10': y,
                'delta_y_vs_documentary_oracle': round(y[0] - nlog_code(.18), 4) if tone == 'nlog' else None,
                'tone_indices': trace['tone_index'].tolist(), 'rgb_q15': trace['rgb_q15'].tolist(),
                'y_before_gain': round(float(trace['ycc_before_gain'][0]), 6),
                'y_gain': round(float(trace['y_gain']), 6)}
    return report, previews


def chart_components(profiles, tap):
    """Keep one RAW and N-Log background; borrow one observed Off color domain at a time."""
    target, bands = chart()
    raw12 = synthetic_raw(target, 1, nominal=True)
    raw = pack_chart(raw12)
    domains = {'rgb': [(o, 412) for o in color.RGB], 'primary': [(0xb00, 20)], 'ycc': [(0xb64, 20)],
               'y2x': [(0xbac, 4), *((o, 514) for o in color.Y_GAINS)]}
    controls = {**profiles}
    for key, windows in domains.items():
        data = bytearray(profiles['nlog'])
        for start, n in windows:
            data[start:start+n] = profiles['off'][start:start+n]
        controls[key] = bytes(data)
    _, readouts, _ = cross({'nominal': raw}, controls, tap)
    base = readouts['nominal', 'nlog']
    x = patch_centers(len(LEVELS))[int(np.flatnonzero(LEVELS == .18)[0])]
    y = sum(bands['neutral'][:2])//2
    return {tone: {'gray_ycc10': pixels[y, x].tolist(), 'delta_vs_nlog': compare_pixels(base, pixels)}
            for (_, tone), pixels in readouts.items()}


def comparison(path, images, rows, columns):
    h, w = next(iter(images.values())).shape[:2]
    margin, gap, headline, label_h = 16, 12, 45, 28
    total_h, total_w = headline + len(rows) * (h + label_h + gap), margin*2 + len(columns)*(w+gap)-gap
    canvas = np.zeros((total_h, total_w, 3), dtype=np.uint8)
    canvas[:] = (20, 26, 34)
    labels = [(name, margin + i*(w+gap), 14) for i, name in enumerate(columns)]
    for i, (name, keys) in enumerate(rows):
        y = headline + i*(h+label_h+gap)
        labels.append((name, margin, y))
        for j, key in enumerate(keys):
            x = margin + j*(w+gap)
            canvas[y+label_h:y+label_h+h, x:x+w] = images[key]
    fonts = ('/System/Library/Fonts/Menlo.ttc', '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf')
    font = next((f'fontfile={name}' for name in fonts if Path(name).is_file()), 'font=monospace')
    filters = ','.join(f'drawtext={font}:text={label}:x={x}:y={y}:fontsize=16:fontcolor=white'
                       for label, x, y in labels)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                    '-video_size', f'{total_w}x{total_h}', '-i', 'pipe:0', '-vf', filters,
                    '-frames:v', '1', '-threads', '1', path], input=canvas.tobytes(), check=True)


def audit(directory, build, sensor, plain, tap, output):
    profiles, observed, samples, scene, archive_images, archive = archive_sources(directory, build, sensor, plain, tap)
    details = {tone: profile_fingerprint(regs) for tone, regs in profiles.items()}
    shared = ('cfa_q8', 'site_pre', 'site_post', 'tone_offset')
    require(all(details['nlog'][field] == details['off'][field] for field in shared), 'CFA fields no longer matched')
    require(all(details['nlog'][field] != details['off'][field] for field in details['nlog'] if field not in shared),
            'a color-profile control is no longer distinct')
    raw_arms = same_scene_raws(sensor, scene, observed, samples)
    change = samples['off']['exposure'] / samples['nlog']['exposure']
    require((raw_arms['before'] == raw_arms['after']) == (change == 1), 'exposure-only control inconsistency')
    require((raw_arms['digital-only'] != raw_arms['before']), 'FE-only gain control did not change RAW')
    crossed, values, images = cross({k: raw_arms[k] for k in ('before', 'after')}, profiles, tap, save_images=True)
    # Recorded Off RAW is not the fixed scene arm: it has a different FE marker and gain.
    diag, _, _ = cross({k: observed[k] for k in TONE}, profiles, tap)
    for key, original in (('nlog-nlog', 'FE55-nlog'), ('off-off', 'first-off-stored')):
        y, c = archive['jobs'][original]['y_sha256'], archive['jobs'][original]['c_sha256']
        tone = key.split('-')[0]
        data, _ = mipu.replay(plain, profiles[tone], observed[tone], 3024)
        require(live.digest(data) == diag[key]['w8_sha256'] and
                live.digest(data[:color.COLD_Y]) == y and live.digest(data[color.COLD_Y:]) == c,
                'common pitch does not reproduce original profile diagonal')
    raw_stats = {k: {'sha256': live.digest(raw), **raw_summary(raw)} for k, raw in raw_arms.items()}
    require((raw_stats['after']['endpoint_4095'] > raw_stats['before']['endpoint_4095']) == (change > 1),
            'absence of expected RAW endpoint contrast')
    comp = contrasts(values)
    require(any(comp['profile_before']['changed_quads_y_cb_cr']), 'no profile contrast on fixed RAW')
    require(any(comp['exposure_nlog']['changed_quads_y_cb_cr']) == (change != 1), 'unexpected exposure contrast')
    chart_report, chart_images = chart_experiment(profiles, samples, tap, save_images=True)
    if build == 'C1.70':
        chart_report['single_color_domain_substitutions'] = chart_components(profiles, tap)
        before, after = [chart_report[f'{arm}-nlog']['chart']['highlights']['distinct_y10']
                         for arm in ('before', 'after')]
        require(after < before and chart_report['after-nlog']['prequant_overrange_high'][0] == 0,
                'expected front-end contrast loss with no N-Log output clipping was not observed')
    else:
        for tone in TONE:
            require(chart_report[f'before-{tone}']['w8_sha256'] == chart_report[f'after-{tone}']['w8_sha256'],
                    'unity exposure produced a chart change')
    columns = ('N-Log registers', 'Off registers')
    rows = [(f'FE55 exposure {samples["nlog"]["exposure"]:.3f}', ('before-nlog', 'before-off')),
            (f'Early Off exposure {samples["off"]["exposure"]:.3f}', ('after-nlog', 'after-off'))]
    comparison(output/f'{build}-same-scene-factorial.png', images, rows, columns)
    comparison(output/f'{build}-chart-factorial.png', chart_images,
               rows + [('nominal fixed RAW fraction', ('nominal-nlog', 'nominal-off'))], columns)
    comparison(output/f'{build}-archive-original-diagonal.png', archive_images,
               [('measured archived profile and RAW', ('FE55-nlog', 'first-off-stored'))], columns)
    return {'status': 'PASS', 'archive': archive, 'profiles': details, 'exposure_ratio': change,
            'delta_stops': float(np.log2(change)), 'fixed_scene_raw': raw_stats,
            'fixed_scene_cross': crossed, 'fixed_scene_contrasts': comp, 'archived_cross': diag, 'chart': chart_report}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', type=Path, help='local pinned 663416a2 sensor, FE and MIPU C sources and headers')
    parser.add_argument('output', type=Path, help='private local results directory')
    parser.add_argument('--capture-170', required=True, type=Path, help='original Live27 data/live170')
    parser.add_argument('--capture-162', type=Path, help='original Live27 data/live162')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    output = {'documentary_nlog_10bit': {str(value): round(nlog_code(value), 6) for value in (0, .001, .01, .18, .328, 1)}}
    with TemporaryDirectory() as name:
        scratch = Path(name)
        sensor_path, mipu_path = scratch/'frontend', scratch/'mipu'
        sensor_path.mkdir()
        mipu_path.mkdir()
        sensor = scale.frontend(args.model, sensor_path)
        plain, tap = mipu.compile_replays(args.model, mipu_path)
        output['C1.70'] = audit(args.capture_170, 'C1.70', sensor, plain, tap, args.output)
        if args.capture_162:
            output['C1.62'] = audit(args.capture_162, 'C1.62', sensor, plain, tap, args.output)
        else:
            output['C1.62'] = {'status': 'BLOCKED', 'reason': 'original Live27 C1.62 replay not supplied'}
    (args.output/'measurements.json').write_text(json.dumps(output, indent=2, allow_nan=False) + '\n')


if __name__ == '__main__':
    main()
