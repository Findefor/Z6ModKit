"""Generate a diagnostic chart suite, or measure matching 8-bit stage dumps offline."""
import argparse
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

import numpy as np

import check_y2c_order as order
import color_chart as chart
from color_chart import H, W, SIZE, IDRS, NAMES, digest
from w8_recorded_mov import _nal_parts

TRACE = order.TRACE.with_name('color-bench.json')
OLD, NEW = order.PINS


def ordinary(master):
    data = master.read_bytes()
    if digest(data) != order.bank.BUILDS['C1.70'][0]:
        raise ValueError('unsupported C1.70 master')
    return chart_registers(order.bank.prepare(data, 'C1.70')[0])


def chart_registers(upload, pitch=W):
    registers = bytearray(upload)
    # The 8x4 fixture's allocation is too small: change geometry and synthetic addresses only.
    for offset, word in ((0x48, W << 16 | H), (0x30c, W*3//2), (0x310, 0x1000000),
                         (0x400, H), (0x40c, W << 16), (0x488, 0x2000000),
                         (0x498, 0x3000000), (0x4c8, pitch)):
        struct.pack_into('<I', registers, offset, word)
    return bytes(registers)


def compile_probe(root, pin, scratch):
    folder = scratch/pin
    folder.mkdir()
    for name, value in {**order.HEADERS, 'mipu_model.c': order.PINS[pin]}.items():
        source = (root/name).read_bytes()
        if digest(source) != value:
            raise ValueError(f'{pin}: wrong {name}')
        (folder/name).write_bytes(source)
    exe = folder/'bench'
    subprocess.run(['cc', '-std=c11', '-O2', '-I', folder, '-o', exe,
                    Path(__file__).with_name('color_bench_probe.c'), folder/'mipu_model.c', '-lm'], check=True)
    return exe


def report_frame(frame, fmt, ordinal, inverse, transfer, regs):
    target = chart.reference(chart.chart(ordinal, inverse), transfer, regs)
    return chart.measure(chart.split(frame, fmt), target, ordinal, inverse)


def compact(measured):
    frame = measured['areas']['frame']
    return {name: {k: v for k, v in frame[name].items() if k != 'histogram'} for name in NAMES}


def probe_movie(path):
    """Check IDRs by NAL type in sample order, not a time estimate or a key flag alone."""
    packet = subprocess.check_output([
        'ffprobe', '-v', 'error', '-ignore_editlist', '1', '-f', 'mov', '-select_streams', 'v:0',
        '-show_entries', 'stream=codec_name,width,height,pix_fmt,color_range,has_b_frames,nal_length_size'
        ':packet=pos,size,flags', '-of', 'json', str(path)])
    info = json.loads(packet)
    stream, = info['streams']
    assert [stream[k] for k in ('codec_name', 'width', 'height', 'has_b_frames')] == ['h264', W, H, 0]
    assert stream['pix_fmt'] in ('yuv420p', 'yuvj420p')
    assert int(stream['nal_length_size']) == 4 and len(info['packets']) == 51
    idrs = []
    with path.open('rb') as movie:
        for i, row in enumerate(info['packets'], 1):
            movie.seek(int(row['pos']))
            n = int(row['size'])
            assert 0 < n <= 16*1024**2
            data = movie.read(n)
            assert len(data) == n
            kinds = {b[0] & 31 for b in _nal_parts(data)}
            assert (5 in kinds) == ('K' in row['flags']) and (kinds & {1, 5}) in ({1}, {5})
            if 5 in kinds:
                idrs.append(i)
    assert tuple(idrs) == IDRS, idrs
    return stream


def measure_file(path, fmt, inverse, transfer, regs, expected_hashes=None):
    """Re-open a stage independently. Non-IDR pictures need not contain new inputs."""
    path = path.resolve(strict=True)
    records = []
    if fmt == 'mov':
        stream = probe_movie(path)
        if expected_hashes is not None:
            assert stream.get('color_range') == 'pc', 'missing generated full-range signal'
        # Request the exact native pixel format: yuvj420p -> yuv420p can rescale every plane.
        # Decode from sample one, not a presentation timestamp.
        cmd = ['ffmpeg', '-v', 'error', '-xerror', '-ignore_editlist', '1', '-f', 'mov', '-i', str(path),
               '-map', '0:v:0', '-vsync', '0', '-threads', '1', '-pix_fmt', stream['pix_fmt'], '-f', 'rawvideo', 'pipe:1']
        with subprocess.Popen(cmd, stdout=subprocess.PIPE) as runner:
            try:
                for n in range(1, 52):
                    frame = runner.stdout.read(SIZE)
                    assert len(frame) == SIZE
                    if expected_hashes is not None:
                        assert digest(frame) == expected_hashes[n-1], f'decoded mismatch {n}'
                    if n in IDRS:
                        records.append(report_frame(frame, 'yuv420p', n, inverse, transfer, regs))
                assert not runner.stdout.read(1) and runner.wait() == 0
            finally:
                if runner.poll() is None:
                    runner.kill()
    else:
        size = path.stat().st_size
        if size not in (SIZE*5, SIZE*51):
            raise ValueError('supply exactly the five scheduled frames or all 51')
        with path.open('rb') as data:
            for j, n in enumerate(IDRS):
                data.seek(SIZE*(j if size == SIZE*5 else n-1))
                records.append(report_frame(data.read(SIZE), fmt, n, inverse, transfer, regs))
    return dict(format=fmt, transfer=transfer, inverse=inverse, frames=records)


def create_streams(folder, name, inverse, exe, regs, raw_path):
    """One diagnostic software MOV; the five stage planes are saved separately."""
    suffix = 'inverse' if inverse else 'direct'
    nv12, movie = [folder/f'{name}-{suffix}.{ext}' for ext in ('nv12', 'mov')]
    cmd = ['ffmpeg', '-v', 'error', '-xerror', '-f', 'rawvideo', '-pix_fmt', 'nv12',
           '-video_size', '1920x1080', '-framerate', '25', '-i', 'pipe:0', '-an',
           '-c:v', 'libx264', '-qp', '0', '-preset', 'ultrafast', '-threads', '1', '-g', '12',
           '-bf', '0', '-sc_threshold', '0', '-pix_fmt', 'yuv420p', '-color_range', 'pc', '-use_editlist', '0', str(movie)]
    hashes = []
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder, nv12.open('xb') as planes, raw_path.open('rb') as raw:
        for i in range(1, 52):
            rgb = chart.chart(i, inverse)
            packed = chart.pack(rgb)
            if i in IDRS:
                assert raw.read(SIZE) == packed and np.array_equal(chart.unpack(packed), rgb)
            if exe is None:
                frame = chart.join(chart.quantize(chart.reference(rgb, name)), 'nv12')
            else:
                frame = subprocess.check_output([exe], input=regs+packed)
            split = chart.split(frame, 'nv12')
            assert chart.identify(split[0], inverse) == i
            hashes.append(digest(chart.join(split, 'yuv420p')))
            if i in IDRS:
                planes.write(frame)
            encoder.stdin.write(frame)
        encoder.stdin.close()
        assert encoder.wait() == 0 and not raw.read(1)
    assert len(set(hashes)) == 51
    before = measure_file(nv12, 'nv12', inverse, name, regs)
    after = measure_file(movie, 'mov', inverse, name, regs, hashes)
    assert before['frames'] == after['frames']
    for frame in before['frames']:
        assert all(not frame['areas']['frame'][p]['changed'] for p in NAMES)
    return dict(planes=before, decoded=after), dict(
        ids=[f['id'] for f in before['frames']], matched=len(hashes), sequence=digest(''.join(hashes).encode()),
        first=compact(before['frames'][0]), nv12=digest(nv12.read_bytes()))


def delta(folder, suffix):
    """Compare only matched ordinals of the two test revisions. Never merge pins."""
    a, b = [np.fromfile(folder/f'{p}-{suffix}.nv12', np.uint8).reshape(5, SIZE) for p in order.PINS]
    result = []
    for left, right in zip(a, b):
        row = {}
        for label, x, y in zip(NAMES, chart.split(left, 'nv12'), chart.split(right, 'nv12')):
            difference = y.astype(np.int16)-x
            row[label] = [int(np.count_nonzero(difference)), int(np.abs(difference).max())]
        result.append(row)
    assert result == [result[0]]*5
    return result[0]


def run(folder, probes, regs):
    details = {}
    summary = dict(pins=order.PINS if probes else {}, master=order.bank.BUILDS['C1.70'][0] if probes else None)
    for inverse in (False, True):
        suffix = 'inverse' if inverse else 'direct'
        raw = folder/f'chart-{suffix}.raw12'
        with raw.open('xb') as target:
            for n in IDRS:
                target.write(chart.pack(chart.chart(n, inverse)))
        details[suffix] = {}
        summary[suffix] = dict(raw12=digest(raw.read_bytes()))
        for name, exe in (probes or {'sqrt': None}).items():
            details[suffix][name], summary[suffix][name] = create_streams(folder, name, inverse, exe, regs, raw)
        if probes:
            summary[suffix]['revision_delta'] = delta(folder, suffix)
    (folder/'measurements.json').write_text(json.dumps(details, separators=(',', ':'))+'\n')
    (folder/'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    return summary


def controls():
    """A C-only edit, a different transfer and a substituted image must not pass."""
    rgb = chart.chart(13)
    assert np.array_equal(chart.unpack(chart.pack(rgb)), rgb)
    target = chart.reference(rgb)
    y, u, v = chart.quantize(target)
    assert chart.identify(y, False) == 13
    assert chart.stats(y, target[0])['changed'] == 0
    assert chart.stats(y, chart.reference(rgb, 'linear')[0])['changed'] > 0
    u[:8, :8] += 3
    r = chart.measure((y, u, v), target, 13, False)['areas']['frame']
    assert [r[k]['changed'] for k in NAMES] == [0, 64, 0] and r['Cb']['peak'] == 3
    try:
        chart.measure((y, u, v), target, 25, False)
    except ValueError as exc:
        assert 'wrong frame' in str(exc)
    else:
        raise AssertionError('substitution undetected')


def validate(summary):
    assert summary['pins'] == order.PINS and summary['master'] == order.bank.BUILDS['C1.70'][0]
    for suffix in ('direct', 'inverse'):
        item = summary[suffix]
        for pin in order.PINS:
            row = item[pin]
            assert row['ids'] == list(IDRS) and row['matched'] == 51
            for name in NAMES:
                obs = row['first'][name]
                assert obs['n'] == W*H//(1 if name == 'Y' else 4)
                assert obs['changed'] == obs['peak'] == 0
                assert 0 <= obs['quantization_rms'] == obs['rms'] <= .5
                assert 0 <= obs['min'] < obs['max'] <= 255
        assert item[OLD]['first']['Y'] == item[NEW]['first']['Y']
        assert item[OLD]['sequence'] != item[NEW]['sequence']
        expected = (dict(Y=[0, 0], Cb=[44800, 8], Cr=[32000, 14]) if suffix == 'direct' else
                    dict(Y=[0, 0], Cb=[51200, 8], Cr=[32000, 5]))
        assert item['revision_delta'] == expected
        assert re.fullmatch('[a-f0-9]{64}', item['raw12'])
    assert summary['direct']['raw12'] != summary['inverse']['raw12']
    for pin in order.PINS:
        for key in ('nv12', 'sequence'):
            values = [summary[arm][pin][key] for arm in ('direct', 'inverse')]
            assert values[0] != values[1] and all(re.fullmatch('[a-f0-9]{64}', v) for v in values)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--out', type=Path, help='generate a new private fixture directory')
    mode.add_argument('--measure', type=Path, help='one aligned five-frame dump or 51-sample stage')
    for key in ('old', 'new', 'master-170'):
        parser.add_argument('--'+key, type=Path)
    parser.add_argument('--format', choices=('mov', 'nv12', 'yuv420p'))
    parser.add_argument('--transfer', choices=('linear', 'sqrt', OLD, NEW))
    parser.add_argument('--inverse', action='store_true')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not __debug__ or sys.byteorder != 'little':
        parser.error('enable assertions on a little-endian host')
    if args.measure:
        if not (args.format and args.transfer) or args.old or args.new:
            parser.error('supply --format and --transfer for measurement')
        if (args.transfer in order.PINS) != bool(args.master_170):
            parser.error('supply --master-170 only for a pinned ordinary-model reference')
        regs = ordinary(args.master_170) if args.master_170 else None
        print(json.dumps(measure_file(args.measure, args.format, args.inverse, args.transfer, regs)))
        return
    if args.inverse or args.transfer or args.format:
        parser.error('--inverse/--transfer/--format require --measure')
    private = (args.old, args.new, args.master_170)
    if any(private) and not (all(private) and args.out):
        parser.error('supply --out, --old, --new, --master-170 together')
    controls()
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
            scratch = Path(tmp)
            folder = scratch/'output'
            folder.mkdir()
            probes, regs = {}, None
            if args.master_170:
                regs = ordinary(args.master_170)
                probes = {p: compile_probe(d, p, scratch) for p, d in zip(order.PINS, private)}
            summary = run(folder, probes, regs)
            if probes:
                validate(summary)
                if not args.json:
                    assert summary == json.loads(TRACE.read_text()), 'changed run; inspect --json'
            if args.out.exists():
                for p in folder.iterdir():
                    if not (args.out/p.name).is_file() or p.read_bytes() != (args.out/p.name).read_bytes():
                        parser.error('different existing output; refusing to overwrite')
            else:
                folder.rename(args.out)
    else:
        summary = json.loads(TRACE.read_text())
        validate(summary)
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print('PASS:', args.out if args.out else 'public witness and synthetic controls only')


if __name__ == '__main__':
    main()
