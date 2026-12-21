"""Offline #74 RAW12/W8 precision check; no guest launch or physical format inference."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from analyze_frame_producer import BASE, BUILDS
from check_nikon_color_fidelity import COLD_C, COLD_FRAME, COLD_Y, HEADERS, OLD, PINS, cold_fixture
from check_nikon_consumer import Consumers, DEST, FORMAT_BIT, SOURCE, packed_row
from check_nikon_fidelity import digest, envelope
from check_nikon_late_rec import capture, lane
from check_nikon_w8_transition import pitch_witness
import movie_iip_model
from nikon_codec import Geometry, encode_movie, inspect_geometry

W, H, RAW_WIDTH, RAW_HEIGHT, RAW_PITCH = 2014, 1130, 2022, 1138, 3040
PITCHES = (2016, 3024)
PROFILES = {'C1.70': ('prof8', 'profile170', 'dev170'),
            'C1.62': ('sim8reg162', 'profile162', 'dev162')}
# Original log and sorted develop-file digest list, not regenerated captures.
CAPTURES = {
    'profile170': ('d14d6d09be1031ae16a2e8783cfc05375a87374e193cd9e3f24f2e2110af504e',
                   '282df17defef81332eb6a210169896dfee604a7eee78b506b2e964ba4d4c6e62'),
    'profile162': ('85c4b8c66fb36eb4fa311412bef2169f873d560b22eda921471e28d184b61fdb',
                   '41894f60bdb3a8d77da4ee53fa5ff917bfb6e44d77aeedbe2ab12d804722ac8e'),
    'prof8': ('7d728446782e04683ea3597b319564b27c0e5080e470f8d0b07a36962d36b425',
              '7764a1f31ba9150ad0ced11370038b7a8a4b004d6c0ac7b4f2c2bc4432df6f16'),
    'sim8reg162': ('7588a0d56f0b6a0480dd4ca5ce2ec78dfb43e4c40f4617768ada9470cdbbdaec',
                  '3412e7e14e1f7903438aceafd9813f2fb43f09abbd18e04ea298dffb8790f40a'),
    'dev170': ('9e807ca49bed43176b52745b6450d5b62a2c3f8580896d342924b91076aa6375',
               'b916584300a55cc5d5b2a73385083eb9ef9c8062d66fe1c7a7a10dbc9371e9de'),
    'dev162': ('9fb03d0ad0e4b5995e754168ddbd06092e4f014815d0a854b8dd5277da82a2ad',
               '8884f14a425a81dce4ccf93c5504d2d3f9b109e4494a24464de49be29bac6996'),
}
PRESENT = (4, 11, 26, 48)
DUMPS = (55, 115, 130, 145, 160, 175, 190)
CLAMP_SITE = '            yrow[2 * qx] = yrow[2 * qx + 1] = clamp8(255.0f * y);'
OBSERVER = '''#ifdef PRECISION_TAP
void precision_tap(float y, float cb, float cr)
{
    const float codes[3] = { y, cb, cr };
    require(fwrite(codes, sizeof(float), 3, stdout) == 3);
}
#endif
'''


def pack_raw12(codes):
    """Little-endian consecutive 12-bit samples, with independent pitch padding."""
    if codes.ndim != 2 or codes.shape[1] % 2 or not np.all((codes >= 0) & (codes <= 4095)):
        raise ValueError('invalid RAW12 sample pairs')
    a, b = codes[:, ::2].astype(np.uint16), codes[:, 1::2].astype(np.uint16)
    out = np.full((len(codes), RAW_PITCH), 0xA6, dtype=np.uint8)
    packed = out[:, :codes.shape[1] * 3 // 2]
    packed[:, ::3] = a & 255
    packed[:, 1::3] = (a >> 8) | ((b & 15) << 4)
    packed[:, 2::3] = b >> 4
    return out.tobytes()


def unpack_raw12(raw, width=RAW_WIDTH):
    rows = np.frombuffer(raw, np.uint8).reshape(-1, RAW_PITCH)
    a, middle, b = (rows[:, offset:width * 3 // 2:3].astype(np.uint16) for offset in range(3))
    out = np.empty((len(rows), width), dtype=np.uint16)
    out[:, ::2] = a | ((middle & 15) << 8)
    out[:, 1::2] = (middle >> 4) | (b << 4)
    return out


def chart():
    # A range of levels across 2x2 Bayer blocks and non-neutral, fixed site differences.
    y, x = np.indices((RAW_HEIGHT, RAW_WIDTH), dtype=np.int32)
    return ((16 + (3 * (x // 2) + 7 * (y // 2) + 11 * (x % 2) + 23 * (y % 2)) % 224)
            << 4).astype(np.uint16)


def checked_replace(source, original, replacement):
    if source.count(original) != 1:
        raise ValueError(f'precision source anchor changed: {original}')
    return source.replace(original, replacement)


def compile_replays(model, scratch):
    """The #54 driver keeps tight buffers; match bus addresses at each tested pitch."""
    for name, expected in {**HEADERS, 'mipu_model.c': PINS[OLD]}.items():
        data = (model / name).read_bytes()
        if digest(data) != expected:
            raise ValueError(f'unexpected MIPU source {name}')
        (scratch / name).write_bytes(data)
    driver = COLD_C
    for original, replacement in (
        ('int main(void)', OBSERVER + '\nint main(int argc, char **argv)'),
        ('job.out_pitch = W;', 'require(argc == 2);\n    job.out_pitch = (unsigned)atoi(argv[1]);\n'
         '    require(job.out_pitch == 2016 || job.out_pitch == 3024);'),
        ('C_ADDR + nc * W', 'C_ADDR + nc * job.out_pitch'),
        ('Y_ADDR + ny * W', 'Y_ADDR + ny * job.out_pitch'),
    ):
        driver = checked_replace(driver, original, replacement)
    (scratch / 'driver.c').write_text(driver)
    original = (scratch / 'mipu_model.c').read_text()
    tapped = checked_replace(
        original, CLAMP_SITE,
        '            extern void precision_tap(float, float, float);\n'
        '            precision_tap(255.0f * y, 128 + 255.0f * cb, 128 + 255.0f * cr);\n' + CLAMP_SITE)
    (scratch / 'tapped.c').write_text(tapped)
    plain, tap = scratch / 'plain', scratch / 'tap'
    for executable, model_name, flags in ((plain, 'mipu_model.c', ()),
                                          (tap, 'tapped.c', ('-DPRECISION_TAP',))):
        subprocess.run(['cc', '-std=c11', '-O2', *flags, '-I', scratch, '-o', executable,
                        scratch / 'driver.c', scratch / model_name, '-lm'], check=True)
    return plain, tap


def source_hash(path):
    hasher = sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            hasher.update(chunk)
    return hasher.hexdigest()


def read_capture(root, name, build, master, model, pitch):
    directory = root / name
    log = directory.with_suffix('.log')
    expected_log, expected_dumps = CAPTURES[name]
    if source_hash(log) != expected_log:
        raise ValueError(f'{name}: wrong #74 log')
    config, folder, lines = envelope(directory / 'replay', log)
    generations = DUMPS if name.startswith('dev') else PRESENT
    files = sorted(directory / f'develop-{g}.bin' for g in generations)
    manifest = ''.join(f'{path.name} {source_hash(path)}\n' for path in files)
    if digest(manifest.encode()) != expected_dumps:
        raise ValueError(f'{name}: wrong #74 develop inputs')
    for key, expected in config['initial'].items():
        # The guest writes its card; the initial image is not the final card.
        if key != 'card.img' and source_hash(folder / key) != expected:
            raise ValueError(f'{name}: changed preserved input {key}')
    state = capture(directory, master, developer=model if generations == DUMPS else None)
    if (state['build'], state['host'], state['stage'], state['record_stores']) != (
            build, 'PASS', 'closed', {pitch: 160}):
        raise ValueError(f'{name}: different guest result')
    commit = state['channels'][0]
    buses = [event.args for event in lane.events(lines)
             if event.tag == 'bus' and event.low == commit['bus_ns']]
    if len(buses) != 1 or buses[0][4:6] != (pitch, pitch):
        raise ValueError(f'{name}: no unique channel-8 commit')
    jobs, stores, _, _ = pitch_witness(lines, False)
    fixtures = {}
    for path in files:
        registers, raw, frame, witness = cold_fixture(path, lines)
        dev = witness['develop_generation']
        job = next(item for item in jobs if item['develop'] == dev)
        same = [store for store in stores if store['develop'] == dev]
        if (job['pitch'] != pitch or job['registers'] != witness['registers_sha256']
                or len(same) != 2 or any(s['rows'] != [H, H // 2] for s in same)):
            raise ValueError(f'{path.name}: wrong W8 job or store')
        fixtures[witness['generation']] = (registers, raw, frame)
    movie, = folder.glob('*.MOV')
    sps = inspect_geometry(movie)
    if (sps['width'], sps['height']) != (1920, 1080):
        raise ValueError(f'{name}: wrong recorded raster')
    report = dict(name=name, log_sha256=expected_log, fixture_manifest_sha256=expected_dumps,
                  observer_sha256=state['binary'], schedule=state['schedule'], depth=state['depth'],
                  flags=commit['flags'], mode=commit['mode'], channel8_control=hex(buses[0][0]),
                  pitch=pitch, active_stores=160, row_bytes=W, rows=[H, H // 2],
                  movie=dict(state['movie'], sps=sps, bit_depth=8))
    if generations == DUMPS:
        report['published_idrs'] = state['developer_coverage']['confirmed']
    return fixtures, buses[0], report


def replay(executable, registers, raw, pitch, *, tapped=False):
    data = subprocess.check_output([executable, str(pitch)], input=registers + raw)
    float_count = W * H // 4 * 3 if tapped else 0
    if len(data) != COLD_FRAME + float_count * 4:
        raise ValueError('wrong developer output length')
    return data[-COLD_FRAME:], np.frombuffer(data[:float_count * 4], '<f4').reshape(-1, 3)


def compare_fixtures(narrow, wide, active, plain):
    controls = []
    for generation in PRESENT:
        n, w = narrow[generation], wide[generation]
        if n[1:] != w[1:]:
            raise ValueError(f'FE {generation}: RAW or tight Y/C differs across guest pair')
        for registers, raw, expected in (n, w):
            for pitch in PITCHES:
                if replay(plain, registers, raw, pitch)[0] != expected:
                    raise ValueError(f'FE {generation}: pitch/register crossover changes the frame')
        controls.append(dict(generation=generation, raw=digest(n[1]),
                             y=digest(n[2][:COLD_Y]), c=digest(n[2][COLD_Y:])))
    for generation, (registers, raw, expected) in active.items():
        for pitch in PITCHES:
            if replay(plain, registers, raw, pitch)[0] != expected:
                raise ValueError(f'active FE {generation}: pitch-only crossover changes the frame')
    return controls


def changed(left, right):
    delta = np.frombuffer(left, 'u1') != np.frombuffer(right, 'u1')
    return [int(np.count_nonzero(part)) for part in (delta[:COLD_Y], delta[COLD_Y:])]


def to_rows(frame, pitch):
    planes = (frame[:COLD_Y], frame[COLD_Y:])
    rows = [np.full((len(plane) // W, pitch), 0xA6, np.uint8) for plane in planes]
    for row, plane in zip(rows, planes):
        row[:, :W] = np.frombuffer(plane, np.uint8).reshape(-1, W)
    return rows


def consume(device, rows, *, toggle=False, jpeg=False):
    for address, plane in zip((SOURCE, device.source_c), rows):
        device.cpu.mem_write(address, plane.tobytes())
    projection = device.iip(device.words[0] ^ (FORMAT_BIT if toggle else 0), rows)
    # #54's IIP shim checks reads, writes and every byte of the tight sink.
    frame = bytes(device.cpu.mem_read(DEST, COLD_FRAME))
    return frame, projection, device.jpeg(2 if toggle else 1) if jpeg else None


def bit_replay(registers, words, plain, tap, scratch, exploratory):
    devices = [Consumers(vector) for vector in words]
    base = chart()
    # Bits 0-3 never change a RAW code's upper eight. Bit 8 is a visible positive control.
    frames, cases = [], {}
    for name, bit in (('base', None), *((f'bit{bit}', bit) for bit in (0, 1, 2, 3, 8))):
        codes = base if bit is None else base ^ (1 << bit)
        raw = pack_raw12(codes)
        if not np.array_equal(unpack_raw12(raw), codes):
            raise ValueError('RAW12 fixture round trip differs')
        results = [replay(plain, registers, raw, pitch)[0] for pitch in PITCHES]
        measured = [replay(tap, registers, raw, pitch, tapped=True) for pitch in PITCHES]
        if results[0] != results[1] or [a for a, _ in measured] != results:
            raise ValueError('pitch or diagnostic tap changed developed bytes')
        pre = measured[0][1]
        if not np.array_equal(pre, measured[1][1]) or not np.all(np.isfinite(pre)):
            raise ValueError('pitch changed the pre-clamp diagnostic or non-finite result')
        ycc = results[0]
        consumers = [consume(device, to_rows(frame, pitch), jpeg=exploratory)
                     for device, frame, pitch in zip(devices, results, PITCHES)]
        if any(frame != ycc for frame, _, _ in consumers):
            raise ValueError('IIP byte projection differed')
        if exploratory and consumers[0][2] != consumers[1][2]:
            raise ValueError('JPEG byte projection changed with pitch')
        sink = consumers[0][0]
        frames.append((sink[:COLD_Y], sink[COLD_Y:]))
        if bit is None:
            base_pre, base_frame = pre, ycc
            base_consumer = consumers[0]
        cases[name] = dict(raw_sha256=digest(raw),
                           changed_raw_in_crop=int(np.count_nonzero(codes[4:4+H, 4:4+W] != base[4:4+H, 4:4+W])),
                           changed_pre_clamp=np.count_nonzero(pre != base_pre, axis=0).tolist(),
                           changed_store_y_c=changed(ycc, base_frame),
                           changed_iip_y_c=changed(consumers[0][0], base_consumer[0]),
                           iip_sha256=consumers[0][1],
                           jpeg_differs=consumers[0][2] != base_consumer[2] if exploratory else None)
    for bit in range(4):
        case = cases[f'bit{bit}']
        if (not all(case['changed_pre_clamp'])
                or not all(0 < count < size for count, size in
                           zip(case['changed_store_y_c'], (COLD_Y, COLD_Y // 2)))):
            raise ValueError(f'bit {bit}: missing pre-clamp response or byte-scale collisions')
    if not all(cases['bit8']['changed_store_y_c']):
        raise ValueError('coarse RAW positive control did not reach both written planes')
    geometry = Geometry(W, H, (0, 0, W, H), 'nv12', (W, W))
    avc = encode_movie(frames, geometry, scratch / 'precision.mov', frame_count=len(frames))
    codec = {key: avc[key] for key in ('profile', 'samples', 'distinct', 'key_packets')}
    # Exact decoded hashes are checked by encode_movie, including collapsed pairs.
    return cases, codec, devices[1], base_frame


def packing_controls(wide, frame, exploratory):
    high = [np.frombuffer(part, 'u1').reshape(-1, W)
            for part in (frame[:COLD_Y], frame[COLD_Y:])]
    reference_rows = to_rows(frame, PITCHES[1])
    reference = consume(wide, reference_rows, jpeg=True)
    result = {}
    layouts = ('split12-aligned', 'paired12-le') if exploratory else ('split12-aligned',)
    for layout in layouts:
        low0, low1 = ([packed_row(plane, PITCHES[1], layout, bit) for plane in high] for bit in (0, 1))
        if not all(np.any(left != right) for left, right in zip(low0, low1)):
            raise ValueError('packed low-bit mutation did not change the supplied bytes')
        observed = [consume(wide, rows, jpeg=True) for rows in (low0, low1)]
        with_toggle = consume(wide, low1, toggle=True, jpeg=True)
        if with_toggle != observed[1]:
            raise ValueError('format alone changed a pinned consumer')
        visible = layout == 'paired12-le'
        iip_delta = changed(observed[0][0], observed[1][0])
        jpeg_delta = observed[0][2] != observed[1][2]
        if ((observed[0] != reference) != visible
                or list(map(bool, iip_delta)) != [visible, visible] or jpeg_delta != visible):
            raise ValueError('synthetic packed control did not match the byte-prefix prediction')
        result[layout] = dict(changed_input_y_c=[int(np.count_nonzero(a != b)) for a, b in zip(low0, low1)],
                              changed_iip_y_c=iip_delta, jpeg_differs=jpeg_delta)
    visible_rows = [row.copy() for row in reference_rows]
    for row in visible_rows:
        row[:, :W] ^= 0x40
    positive = consume(wide, visible_rows, jpeg=True)
    if not all(changed(positive[0], reference[0])) or positive[2] == reference[2]:
        raise ValueError('visible byte positive control did not reach consumers')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=PROFILES)
    parser.add_argument('--master', required=True, type=Path)
    parser.add_argument('--captures', required=True, type=Path)
    parser.add_argument('--model', required=True, type=Path, help='local pinned qemu/ source directory')
    parser.add_argument('--iip-model', required=True, type=Path, help='local #54 model and libjpeg folder')
    args = parser.parse_args()
    expected = BUILDS[args.build][0]
    if not __debug__ or source_hash(args.master) != expected:
        parser.error('unrecognized build master or Python assertions disabled')
    movie_iip_model.MODEL = args.iip_model
    with TemporaryDirectory(prefix='nikon-precision-') as tmp:
        scratch = Path(tmp)
        plain, tap = compile_replays(args.model, scratch)
        arms = [read_capture(args.captures, name, args.build, args.master, args.model, pitch)
                for name, pitch in zip(PROFILES[args.build], (*PITCHES, PITCHES[1]))]
        narrow, wide, active = (fixtures for fixtures, _, _ in arms)
        if arms[1][2]['movie']['sha256'] != arms[2][2]['movie']['sha256']:
            raise ValueError('active dump MOV differs from its profile guest')
        paired = compare_fixtures(narrow, wide, active, plain)
        cases, codec, consumer, base_frame = bit_replay(
            active[115][0], [arm[1] for arm in arms[:2]], plain, tap, scratch, args.build == 'C1.70')
        candidate_packing = packing_controls(consumer, base_frame, args.build == 'C1.70')
    print(json.dumps(dict(build=args.build, status='PASS', master_sha256=expected, load_base=hex(BASE),
                          model_commit=movie_iip_model.PIN, mipu_sha256=PINS[OLD],
                          mipu_headers_sha256=HEADERS, consumer_sources_sha256=movie_iip_model.HASHES,
                          captures=[report for _, _, report in arms], paired=paired,
                          low_bits=cases, independent_host_avc=codec, synthetic_packing=candidate_packing,
                          hardware_packing='OPEN'), indent=2))


if __name__ == '__main__':
    main()
