"""Separate stock GOP selection, pinned codec output and closed guest MOV evidence."""
import argparse
import json
from pathlib import Path
import re
import struct
import subprocess
from tempfile import TemporaryFile
from types import SimpleNamespace

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM

from analyze_frame_input import NATIVE_ENCODER
from avc_output_source import SITES, START_CODE, _nal_records
from avc_pixel_model import MODEL_SHA256, Model, library
from avc_pixel_planes import C_SIZE, Y_SIZE, addresses, digest
from avc_pixel_request import PixelRequests
from check_avc_output import before_open
from check_avc_pixels import ROM
import check_w8_unshifted as clock
from run_w8_full_movie import MASTERS
from trace_mipu_wait import R1, R2, code_hooks, registers
from w8_recorded_mov import PPS, SPS, _slice, inspect_structure

TRACE = clock.TRACE.with_name('avc-skip-model.json')
CASES = {'C1.70': ('record', 'nlog_requested', 'direct'), 'C1.62': ('confirm', 'record', 'confirm')}
COUNT = 51
SLOTS = (0, 4, 8, 32, 36, 40)
BANK, RING = 0x80000000, 0x90000000
# Expected caller submission ordinals in the six programmed pairs.
ORDER = [3, 1, 2, 6, 4, 5]
IDRS = [1, 13, 25, 37, 49]


def preset(data, build, lib, key):
    """Stop at the stock driver's first wait. No host model MMIO writes or timer fire."""
    model = Model(lib)
    copied = []

    def observe(cpu, pc, width, unused):
        src, length = registers(cpu, R1, R2)
        assert length == 32
        copied.append((src, struct.unpack('<HHIIIHHIII', cpu.mem_read(src, length))))

    with before_open(data, build, 48, model, None) as (service, _):
        with code_hooks(service.trace, {ROM[build][0]: observe}):
            service.open_session(NATIVE_ENCODER[build], (1, key, 0))
        (addr, row), = copied
        config = service.trace.unpack(SITES[build].codec_config, '4BH')
        driver = PixelRequests(service, build)
        submitted = [driver.request(n, *addresses(n)) for n in range(1, 7)]
        assert all(not r['register_writes'] and not r['driver_wait'] for r in submitted[:-1])
        last = submitted[-1]
        assert last['driver_wait'] and not model.frames and not model.armed
        assert not any(e.get('origin') == 'host' or e['kind'] == 'dma' for e in model.events)
        assert [(j, x) for j, x in last['register_writes'] if j == 0xe10] == [(0xe10, model.reg(0xe10))]
        pairs = {addresses(i): i for i in range(1, 7)}
        slots = [pairs[model.inputs[j:j+2]] for j in SLOTS]
        assert last['indexed_planes'] == [(j+k, a) for j, n in zip(SLOTS, slots)
                                           for k, a in enumerate(addresses(n))]
        return dict(rom=hex(addr), preset=list(row[:7]), config=list(config),
                    store=hex(driver.native.register_store), e10=model.reg(0xe10), slots=slots)


def decode(stream):
    out = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-xerror', '-f', 'h264', '-i', 'pipe:0', '-vsync', '0',
        '-threads', '1', '-pix_fmt', 'yuv420p', '-f', 'framehash', '-hash', 'sha256', 'pipe:1'
    ], input=stream)
    return [s.split(',')[-1].strip() for s in out.decode().splitlines() if not s.startswith('#')]


def diagnostic(raw, inputs):
    """Independent host-only lossless H.264 control on the exact RAM snapshots."""
    raw.seek(0)
    stream = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-xerror', '-f', 'rawvideo', '-pix_fmt', 'nv12',
        '-video_size', '1920x1080', '-framerate', '25', '-i', 'pipe:0', '-c:v', 'libx264',
        '-threads', '1', '-preset', 'ultrafast', '-qp', '0', '-bf', '0', '-g', '12',
        '-sc_threshold', '0', '-pix_fmt', 'yuv420p', '-f', 'h264', 'pipe:1'
    ], stdin=raw)
    probe = subprocess.check_output([
        'ffprobe', '-v', 'error', '-f', 'h264', '-show_entries', 'frame=pict_type,key_frame',
        '-of', 'json', 'pipe:0'
    ], input=stream)
    types = [(r['pict_type'], r['key_frame']) for r in json.loads(probe)['frames']]
    assert types == [('I', 1) if i in IDRS else ('P', 0) for i in range(1, COUNT+1)]
    pictures = decode(stream)
    assert pictures == inputs, 'diagnostic encoder changed a surface'
    return dict(pictures=len(set(pictures)), p_frames=types.count(('P', 0)),
                sequence=digest(''.join(pictures).encode()))


def tick(model, cpu, y, c, ya, ca):
    """Observe all DMA, including descriptors, before inspecting any slice syntax."""
    start = len(model.events)
    at, rec = BANK + model.bank_off, RING + model.ring_off
    model.fire()
    data = bytes(cpu.mem_read(at, BANK + model.bank_off - at))
    descriptors = _nal_records(data, at)
    assert len(descriptors) == model.reg(0xea4) and rec + 8*len(descriptors) == RING + model.ring_off
    dma = [e for e in model.events[start:] if e['kind'] == 'dma']
    reads = [e for e in dma if e['direction'] == 'read']
    expected = [('read', ya, y), ('read', ca, c)] if reads else []
    expected.append(('write', at, data))
    for j, (kind, size, ptr) in enumerate(descriptors):
        item = struct.pack('<II', ptr, (kind << 27) | size)
        assert bytes(cpu.mem_read(rec + 8*j, 8)) == item
        expected.append(('write', rec + 8*j, item))
    assert [(e['direction'], e['address'], e['size'], e['sha256']) for e in dma] == [
        (op, addr, len(payload), digest(payload)) for op, addr, payload in expected]
    return data, len(reads)


def bench(lib, register, changed=(), raw=None):
    """One new surface per callback, independent of any stock ordering or writer."""
    model = Model(lib, frame_ns=40_000_000)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    inputs, reads, units, skips, idrs, expected = [], [], [], {}, [], []
    with model.attach(SimpleNamespace(cpu=cpu)):
        cpu.mem_map(BANK, 0x2000000)
        cpu.mem_map(RING, 0x1000)
        for j, slot in enumerate(SLOTS, 1):
            ya, ca = addresses(j)
            cpu.mem_map(ya, 0x300000)
            for k, addr in enumerate((ya, ca)):
                model.write(0x438, slot+k)
                model.write(0x43c, addr)
        for offset, value in ((0x470, BANK), (0x494, 0x2000000), (0x4b0, RING),
                              (0x4c4, 0x1000), (0xe10, register), (0x440, 1)):
            model.write(offset, value)
        for i in range(1, COUNT+1):
            n = i + (COUNT if i in changed else 0)
            ya, ca = addresses(1 + (i-1) % 6)
            cpu.mem_write(ya, bytes([16+n])*Y_SIZE)
            cpu.mem_write(ca, bytes([72+n, 190-n])*(C_SIZE//2))
            y, c = bytes(cpu.mem_read(ya, Y_SIZE)), bytes(cpu.mem_read(ca, C_SIZE))
            inputs.append(digest(y + c[::2] + c[1::2]))
            if raw is not None:
                raw.write(y)
                raw.write(c)
            au, count = tick(model, cpu, y, c, ya, ca)
            units.append(au)
            assert model.frames == i and count in (0, 2)
            if count:
                reads.append(i)
            _, aud, *params, vcl = au.split(START_CODE)
            assert aud == b'\x09\xf0'
            props, planes = _slice(vcl, 1920, 1080)
            if planes is None:
                assert idrs and not params and props['skipped_macroblocks'] == 8160
                skips[i] = b''.join(struct.pack('>I', len(s)) + s for s in (aud, vcl))
            else:
                assert params == [SPS, PPS] and props['idr_pic_id'] == len(idrs)
                assert digest(b''.join(planes)) == inputs[-1]
                idrs.append(i)
            assert props['poc'] == 2*(i-idrs[-1])
            expected.append(inputs[idrs[-1]-1])
    stream = b''.join(units)
    assert len(set(inputs)) == COUNT and decode(stream) == expected
    return dict(register=register, reads=reads, idrs=idrs, p_skip=len(skips),
                input_pictures=len(set(inputs)), output_pictures=len(set(expected)),
                sequence=digest(''.join(inputs).encode()), annex_b=digest(stream)), units, skips, inputs


def differences(a, b):
    assert len(a) == len(b) == COUNT
    return [i for i, (x, y) in enumerate(zip(a, b), 1) if x != y]


def synthetic(lib):
    with TemporaryFile() as raw:
        base, units, skips, inputs = bench(lib, 0x200c, raw=raw)
        software = diagnostic(raw, inputs)
    cases = dict(base=base, libx264=software)
    for name, changes in (('p_only', set(skips)), ('idr_only', {13})):
        row, other, _, images = bench(lib, 0x200c, changes)
        assert differences(inputs, images) == sorted(changes)
        row.update(changed_inputs=len(changes), changed_units=differences(units, other))
        cases[name] = row
    for name, value in (('other_gop', 0x200f), ('fallback', 0x2000)):
        cases[name] = bench(lib, value)[0]
    cases['ordered_p'] = digest(b''.join(skips.values()))
    return cases, skips


def guest(lib, master, build, pair, skips):
    data = master.read_bytes()
    if digest(data) != MASTERS[build]:
        raise ValueError(f'{build}: unsupported master')
    presets = [preset(data, build, lib, key) for key in (3, 2)]
    case, folder, name = CASES[build]
    observed = clock.capture(pair, case)
    assert observed == json.loads(clock.TRACE.read_text())[name]
    movie = (pair/case/folder/'DSC_0001.MOV').read_bytes()
    video = inspect_structure(movie)['video']
    assert video['sync'] == IDRS and video['samples'][1]['reference_idr'] == 1
    assert (video['edit_start_ticks'], video['timescale']) == ('1000', 25000)
    samples = {s['index']: movie[s['pos']:s['pos']+s['size']]
               for s in video['samples'] if s['kind'] == 'P_SKIP'}
    assert samples == skips, 'a published P sample differs from the synthetic output'
    return dict(master=digest(data), presets=presets, movie=digest(movie),
                matched_p=len(samples), ordered_p=digest(b''.join(samples.values())),
                decoded=observed['movie']['decoded'], presented=observed['movie']['played'],
                unique=video['distinct_idr_pixels'], edited_out=video['edited_out_indices'],
                ctts=video['ctts_counted'], overhang=video['edit_overhang_ticks'])


def validate(result, builds=tuple(CASES)):
    assert set(result) == {'model', 'synthetic', *builds} and result['model'] == MODEL_SHA256
    runs = result['synthetic']
    base = runs['base']
    assert re.fullmatch('[0-9a-f]{64}', runs['ordered_p'])
    for name, gop, register in (('base', 12, 0x200c), ('p_only', 12, 0x200c), ('idr_only', 12, 0x200c),
                                ('other_gop', 15, 0x200f), ('fallback', 30, 0x2000)):
        row = runs[name]
        assert all(re.fullmatch('[0-9a-f]{64}', row[k]) for k in ('sequence', 'annex_b'))
        assert row['register'] == register and row['input_pictures'] == COUNT
        assert row['idrs'] == row['reads'] == list(range(1, COUNT+1, gop))
        assert row['output_pictures'] == len(row['idrs']) == COUNT-row['p_skip']
        assert (row['sequence'] == base['sequence']) == (name not in ('p_only', 'idr_only'))
        assert (row['annex_b'] == base['annex_b']) == (name in ('base', 'p_only'))
    assert runs['p_only']['changed_inputs'] == 46 and runs['p_only']['changed_units'] == []
    assert runs['idr_only']['changed_inputs'] == 1 and runs['idr_only']['changed_units'] == [13]
    assert runs['libx264'] == dict(pictures=COUNT, p_frames=46, sequence=base['sequence'])
    refs = json.loads(clock.TRACE.read_text())
    for build in builds:
        check = result[build]
        assert check['master'] == MASTERS[build]
        assert len(check['presets']) == 2
        for obs, key, rate, delta, group in zip(check['presets'], (3, 2), (25000, 30000), (1000, 1001), (12, 15)):
            assert obs == dict(rom=hex(ROM[build][1] - (5-key)*64), slots=ORDER,
                               preset=[1920, 1080, rate, delta, 0, 3, group], config=[1, key, 3, 0, group],
                               store=hex(NATIVE_ENCODER[build].register_store), e10=0x2000+group)
        assert check['movie'] == refs[CASES[build][2]]['movie']['sha256']
        assert check['ordered_p'] == runs['ordered_p'] and check['matched_p'] == 46
        assert check['decoded'] == COUNT and check['presented'] == 50 and check['edited_out'] == [1]
        assert check['unique'] == (5 if build == 'C1.70' else 2)
        assert check['ctts'] == 17 and check['overhang'] == '1000'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, help='local pinned expeed6_h264.c; no download')
    parser.add_argument('--pair', type=Path, help='private #50 predicate capture root')
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    masters = {k: v for k, v in zip(CASES, (args.master_170, args.master_162)) if v}
    if not __debug__ or bool(masters) != bool(args.pair) or (masters and not args.model):
        parser.error('enable assertions; supply --model and --pair for any selected master')
    if args.model:
        with library(args.model) as lib:
            rows, skips = synthetic(lib)
            result = dict(model=MODEL_SHA256, synthetic=rows)
            for build, path in masters.items():
                result[build] = guest(lib, path, build, args.pair, skips)
        validate(result, masters)
        if not args.json:
            reference = json.loads(TRACE.read_text())
            assert all(v == reference[k] for k, v in result.items()), 'changed observation: inspect --json'
    else:
        result = json.loads(TRACE.read_text())
        validate(result)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print('PASS:', 'synthetic replay' if args.model else 'public witness only', *masters)


if __name__ == '__main__':
    main()
