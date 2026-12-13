"""Compare stock movie C row controls against two opt-in offline renderers."""

import argparse
from contextlib import contextmanager
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB

import analyze_frame_producer as producer
from check_movie_iip_deadline import DeadlineWork, TRACE, VIEWS, run_stop
from check_movie_iip_phase import decode_yuv
import movie_chroma_stock as stock
import movie_iip_model as model
from movie_mode2_work import SLOT
from movie_worker_resources import METADATA
from trace_mipu_wait import R0, TIMEOUT, code_hooks

# JPEG view order is not the IIP submission order.
VIEW_PASS = (1, 3, 2, 4)
FIRST_OUTPUT = METADATA[0x2d] + 0x38 + 0x18


def labels(trace):
    """Distinguish all 1080 C rows by two disjoint byte ranges. No luma texture."""
    a, b = trace.unpack(SLOT + 0x2c, '2I')
    assert trace.unpack(SLOT + 0x18, 'BB8H') == (2, 0, 3984, 3984, 3984, 2176, 3840, 2160, 128, 0)
    trace.cpu.mem_write(a, bytes([96]) * (2160 * 3984))
    row = np.arange(1080)[:, None]
    c = np.empty((1080, 3984), np.uint8)
    c[:, ::2] = 24 + 5 * (row % 20)
    c[:, 1::2] = 138 + 2 * (row // 20)
    assert len(np.unique(c[:, :2], axis=0)) == 1080
    trace.cpu.mem_write(b, c.tobytes())


def row_check(cpu, io, seq, src, dst, sv, dv):
    """Integer oracle from the active rectangles, not the Q16 parser.

    Keep the scaler on its input grid. Only the final window resample can
    repeat a row. Check every source transaction, pre-JPEG pair and border.
    """
    sw, sh = src['active']
    dw, dh = dst['active']
    factor, remainder = divmod(sw, dw)
    assert not remainder and factor == seq
    pad = factor * dh - sh
    assert pad == (120 if seq == 4 else 0)
    c0, c1 = src['planes'][1], dst['planes'][1]
    sp, dp = src['pitches'][1], dst['pitches'][1]
    source = np.frombuffer(cpu.mem_read(c0, sp * sh // sv), np.uint8).reshape(-1, sp)
    target = np.frombuffer(cpu.mem_read(c1, dp * dh // dv), np.uint8).reshape(-1, dp)
    luma = np.frombuffer(cpu.mem_read(dst['planes'][0], dw * dh), np.uint8).reshape(-1, dw)
    active = np.arange(dh)
    valid = (active >= 15) & (active < 105) if seq == 4 else np.ones(dh, bool)
    assert np.all(luma[valid] == 96) and not luma[~valid].any()
    assert np.all(source.reshape(-1, sp // 2, 2) == source[:, None, :2])
    boxes, reads = [], []
    for j in range(dh // sv):
        # Center and radius expressed in units of 1/(2*sv) input C rows.
        center = (2 * j + 1) * sv * factor - 1 - pad
        radius, den = factor * sv, 2 * sv
        if not 0 <= center < 2 * sh:
            boxes.append((0, 0))
            continue
        lo = max(0, (center - radius) // den)
        hi = min(sh // sv, (center + radius + den - 1) // den)
        boxes.append((lo, hi))
        reads.extend(range(lo, hi))
    expected = [('read', c0 + r * sp, src['extent'][0]) for r in reads]
    assert [r for r in io if r[0] == 'read' and c0 <= r[1] < c0 + sp * sh // sv] == expected
    assert [r for r in io if r[0] == 'write' and r[1] >= c1] == [
        ('write', c1 + j * dp, dw) for j in range(dh // dv)]
    assert sv % dv == 0
    for j, pair in enumerate(target[:, :2]):
        lo, hi = boxes[j * dv // sv]
        want = ([128, 128] if lo == hi else
                (source[lo:hi, :2].sum(axis=0) + (hi - lo) // 2) // (hi - lo))
        assert np.array_equal(pair, want), (seq, j, lo, hi, pair, want)
    assert np.all(target.reshape(-1, dp // 2, 2) == target[:, None, :2])
    indices = ([0, 13, 14, 15, 16, 17, 103, 104, 105, 106, 119] if seq == 4 else
               [0, 1, 2, 3, dh // 2, dh - 2, dh - 1])
    points = []
    for y in indices:
        j = y // dv
        lo, hi = boxes[y // sv]
        points.append([y, j, hex(c1 + j * dp), lo, hi, *map(int, target[j, :2])])
    return dict(c_reads=len(reads), distinct=len(set(reads)), first_last=[reads[0], reads[-1]],
                read_span=[hex(expected[0][1]), hex(expected[-1][1] + expected[-1][2])],
                adjacent_changes=int(np.any(target[1:, :2] != target[:-1, :2], axis=1).sum()),
                rows=points)


def check_jpeg(jpeg, pairs, height, width):
    """Verify decoded component roles independently, without using SOF as a layout oracle."""
    y, c = decode_yuv(jpeg, width, height)
    pixels = c[:, :, width // 4].T.astype(int)
    delta = np.abs(pixels - pairs)
    swapped = np.abs(pixels - pairs[:, ::-1])
    assert delta.mean() < 4 and swapped.mean() > 30
    if height == 120:
        assert np.where(y[:, width // 2] > 48)[0].tolist() == list(range(15, 105))
    return dict(max_abs=list(map(int, delta.max(axis=0))),
                mean_abs=[round(float(x), 3) for x in delta.mean(axis=0)],
                swapped_mean_abs=round(float(swapped.mean()), 3),
                pairs=[[j, *map(int, pixels[j])] for j in (14, 15, 16, 17, 104, 105)] if height == 120 else [])


def isolated_jpeg(registers, planes, *, corrected):
    """Same last GO inputs on private RAM: no guest IRQ, STOP or file writes."""
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    device = model.device(SimpleNamespace(cpu=cpu), phase_y=True, chroma=corrected)
    dst = registers[0x440]
    y, c = registers[0x430], registers[0x434]
    assert c == y + 160 * 120 and dst == VIEWS[3]
    for base, size in ((y, len(planes)), (dst, 0x3600)):
        cpu.mem_map(base & ~4095, ((base & 4095) + size + 4095) & ~4095)
    cpu.mem_write(y, planes)
    device.targets = [(dst, 0x3600)]
    for off, value in registers.items():
        if off != 0x404:
            device.lib.jpeg_write(off, value)
    device.lib.jpeg_write(0x404, registers[0x404])
    assert not device.error
    v = 1 if corrected else 2
    assert device.io[:-1] == [r for j in range(120) for r in
                              [('read', y + 160 * j, 160), ('read', c + 160 * (j // v), 160)]]
    op, base, n = device.io[-1]
    assert (op, base) == ('write', dst)
    encoded = bytes(cpu.mem_read(base, n))
    assert model.baseline_dimensions(encoded) == [160, 120]
    _, pair = decode_yuv(encoded, 160, 120)
    error = np.abs(pair[:, :, 40].T.astype(int) -
                   np.frombuffer(planes[19200:], np.uint8).reshape(120, 160)[:, :2])
    return dict(sha256=sha256(encoded).hexdigest(), distinct_rows=120 // v,
                row_1=hex(c + 160 * (1 // v)), mean_error_vs_full=round(float(error.mean()), 3))


class ChromaWork(DeadlineWork):
    def __init__(self, *args, samples, labelled, alternate, **kwargs):
        self.samples, self.labelled, self.alternate = samples, labelled, alternate
        self.changed = False
        self.targets = {}
        super().__init__(*args, **kwargs)

    def seed_payload(self, trace):
        if self.labelled:
            labels(trace)
        else:
            super().seed_payload(trace)

    @contextmanager
    def observe(self):
        def before_window(cpu, pc, width, unused):
            if cpu.reg_read(R0) == FIRST_OUTPUT and not self.changed:
                # A fixture variation BEFORE stock packing. The same record
                # is subsequently read by pass 2 and JPEG. No port overrides.
                assert bytes(cpu.mem_read(FIRST_OUTPUT, 2)) == b'\x01\x00'
                cpu.mem_write(FIRST_OUTPUT, b'\x02')
                self.changed = True

        probes = {stock.SITES[self.build].iip_builder: before_window} if self.alternate else {}
        with super().observe(), code_hooks(self.service.trace, probes):
            yield
        assert self.changed == self.alternate

    def drive_job(self, request, raw, context):
        t = self.service.trace
        cpu = t.cpu
        seq = request['sequence']
        fixed = self.device.chroma
        src, dst, _ = model.contract(t, request, chroma=fixed)
        st, dt = (2 if seq == 1 or (self.alternate and seq == 2) else 1,
                  2 if self.alternate and seq == 1 else 1)
        assert [src['tag'], dst['tag']] == [st, dt]
        sv, dv = (st, dt) if fixed else (2, 2)
        w, h = dst['active']
        c = dst['planes'][1]
        cut = c + w * h // dv
        # Include active tail, storage padding and the first 32 external bytes.
        guard = w * dst['stored'][1] - (cut - c) + 32
        before = bytes(cpu.mem_read(cut, guard))
        # Record the other in-path unit rather than assuming it implements
        # the grid change. The pin routes through 4A without color arithmetic.
        unit, = [e[3] for e in request['entries'] if e[0] >> 8 & 255 == 0x4a]
        assert t.unpack(unit, '3I') == (0x11020000, 0x49000c, 0x110f0020)
        words = [hex(x) for x in t.unpack(unit + 12, '6I')]
        super().drive_job(request, raw, context)
        assert before == cpu.mem_read(cut, guard)
        result = next(r['result'] for r in reversed(self.timeline) if r['event'] == 'device_model')
        assert result['status'] == 'PASS' and result['due_us'] == seq * 1000
        assert result['planes'][1]['write_bytes'] == cut - c
        assert result['scale']['phase'][1] == (0, 32768, 16384, -3899392)[seq - 1]
        entry = dict(controls=[hex(p['control']) for p in (src, dst)], tags=[st, dt], dividers=[sv, dv],
                     phase_y=result['scale']['phase'][1], active_c=[w // 2, h // dt], unit4a_20=words,
                     read_pitch=src['pitches'][1], read_bytes_per_row=src['extent'][0],
                     written=[hex(c), hex(cut)], guarded_bytes=guard,
                     hashes=[p['verified_sha256'] for p in result['planes']])
        if self.labelled:
            entry.update(row_check(cpu, self.device.io, seq, src, dst, sv, dv))
        self.samples['passes'].append(entry)
        self.targets[seq] = dst, dv, entry

    def log(self, event, **values):
        if event == 'output_device_result':
            seq = VIEW_PASS[VIEWS.index(values['destination'])]
            dst, dv, entry = self.targets[seq]
            r = values['result']
            assert r['source'] == dst['planes'] and r['extent'] == dst['active']
            assert r['pitches'] == dst['pitches'] and r['in_format'] == dst['tag']
            w, h = dst['active']
            c = dst['planes'][1]
            assert r['distinct_rows'] == [h, h // dv]
            io = self.device.io
            # Explicitly compare against the descriptor, including all retries.
            assert io[1:-1:2] == [('read', c + (y // dv) * w, w) for y in range(h)]
            get = self.device.lib.jpeg_read
            packet = dict(mode=hex(get(0)), pitch=w, source=hex(c), rows=h // dv,
                          last=hex(c + (h // dv - 1) * w))
            assert entry.setdefault('jpeg', packet) == packet
            entry.setdefault('shifts', []).append(r['shift'])
            if self.labelled and self.device.chroma and not self.alternate and seq == 4:
                offsets = [0, 4, 12, *range(0x100, 0x200, 4), *range(0x400, 0x45c, 4)]
                self.last_regs = {off: get(off) for off in offsets}
        return super().log(event, **values)

    def verify_output_bytes(self, views):
        records = super().verify_output_bytes(views)
        read = self.service.trace.cpu.mem_read
        for seq, record in zip(VIEW_PASS, records):
            dst, dv, entry = self.targets[seq]
            w, h = dst['active']
            c = bytes(read(dst['planes'][1], w * h // dv))
            assert sha256(c).hexdigest() == entry['hashes'][1]
            entry['jpeg_sha256'] = record['sha256']
            if self.labelled:
                pairs = np.frombuffer(c, np.uint8).reshape(-1, w)[:, :2].repeat(dv, axis=0)
                data = bytes(read(record['base'], record['length']))
                entry['decoded'] = check_jpeg(data, pairs, h, w)
                if seq == 4 and hasattr(self, 'last_regs'):
                    self.samples['replay_input'] = self.last_regs, bytes(read(dst['planes'][0], w * h)) + c
        return records


def run(data, build, *, corrected, labelled=True, alternate=False, late=False):
    samples = dict(passes=[])
    factory = partial(ChromaWork, samples=samples, labelled=labelled, alternate=alternate,
                      phase_y=True, chroma=corrected, case='dram_late' if late else 'dram_output')
    with patch.object(producer, 'PIXELS', 0x90000000):
        report = run_stop(data, build, work_factory=factory)
    events = report['timeline']

    def rows(name):
        return [r for r in events if r['event'] == name]

    jobs = [r['request'] for r in rows('iip_wait')]
    callbacks = [r['now'] for r in rows('iip_completed')]
    deadlines = [j['deadline'] for j in jobs]
    assert deadlines == ([6203] if late else [6203, 6206, 6209, 6212])
    assert callbacks == ([6205] if late else [3205, 3208, 3211, 3214])
    assert all(j['deadline'] - j['now'] == 3001 and j['wait']['mask'] == 4 for j in jobs)
    assert all(r['worker']['result'] == (TIMEOUT if late else 0) for r in rows('iip_completed'))
    assert [r['now'] for r in rows('worker_deadline')] == ([6203] if late else [])
    end, = rows('before_free')
    result, = rows('work_callback')
    returned, = rows('pool_slot_insert_return')
    assert returned['pool'] == (1, 0, 1) and events.index(returned) < events.index(end) < events.index(result)
    assert end['sha256']['A'] == rows('payload_start')[0]['sha256']['A']
    assert len(end['view_jpeg']) == (0 if late else 4)
    assert result['message'] == 0x041b0060 and result['result'] == int(not late)
    masks = [r['bits'] for r in rows('higher handles')]
    assert masks == ([32, 128] if late else [32, 64, 128])
    writer = report['following_movie_phases']['phase4']
    assert writer['writer_latch'] == 1 and writer['close_returns'] == [1]
    samples.update(callbacks=callbacks, deadlines=deadlines, source=end['sha256']['A'],
                   free_tick=end['now'], work=result['result'], upper=list(map(hex, masks)),
                   jpeg_starts=len(rows('output_device_result')))
    if 'replay_input' in samples:
        config, planes = samples.pop('replay_input')
        # Both replay devices run only after the actual STOP. Their outputs
        # stay in private memory and cannot affect a guest completion.
        pair = samples['same_surface'] = {}
        cut = 160 * (120 + 60)
        neutral = planes[:cut] + bytes([128]) * (160 * 60)
        assert len(neutral) == len(planes) and neutral != planes
        for key, flag in [('old', False), ('new', True)]:
            original = pair[key] = isolated_jpeg(config, planes, corrected=flag)
            changed = isolated_jpeg(config, neutral, corrected=flag)
            assert (changed['sha256'] != original['sha256']) == flag
            original['neutral_lower_c_sha256'] = changed['sha256']
        assert pair['new']['sha256'] == samples['passes'][3]['jpeg_sha256']
        assert pair['old']['mean_error_vs_full'] > pair['new']['mean_error_vs_full']
    return samples


def replay_cases(data, build):
    native = stock.audit(data, build)
    # "Old" here always includes the Y fix. No signed-32 comparisons.
    before = run(data, build, corrected=False)
    after = run(data, build, corrected=True)
    alternate = run(data, build, corrected=True, alternate=True)
    assert before['source'] == after['source'] == alternate['source']
    for i, (old, new, alt) in enumerate(zip(before['passes'], after['passes'], alternate['passes'])):
        assert old['hashes'][0] == new['hashes'][0] == alt['hashes'][0]
        assert old['unit4a_20'] == new['unit4a_20'] == alt['unit4a_20']
        assert old['controls'] == new['controls']
        assert old['hashes'][1] != new['hashes'][1]
        assert (old['jpeg_sha256'] == new['jpeg_sha256']) == (i == 0)
    # A tag-2 first output now takes half the writes, and the next input
    # and view 0 both follow it. Their sizes and pitches have not changed.
    p, q = after['passes'], alternate['passes']
    assert [r['jpeg']['rows'] for r in p] == [2160, 1080, 360, 120]
    assert [r['jpeg']['rows'] for r in q] == [1080, 1080, 360, 120]
    assert [r['distinct'] for r in p] == [1080, 2160, 1080, 360]
    assert [r['distinct'] for r in q] == [1080, 1080, 1080, 360]
    assert q[0]['hashes'] == before['passes'][0]['hashes']
    assert q[0]['jpeg_sha256'] == p[0]['jpeg_sha256']
    assert [r['jpeg']['mode'] for r in q] == ['0x32', '0x31', '0x31', '0x31']
    assert [r['jpeg']['mode'] for r in p] == ['0x31'] * 4

    pattern = run(data, build, corrected=True, labelled=False)
    late = run(data, build, corrected=True, labelled=False, late=True)
    assert pattern['source'] == late['source'] != after['source']
    assert late['passes'][0]['hashes'] == pattern['passes'][0]['hashes']
    previous = json.loads(TRACE.read_text(encoding='utf-8'))['vertical_phase'][build]['corrected']
    assert pattern['source'] == previous['source_sha256']
    assert pattern['callbacks'] == previous['callbacks'] and pattern['deadlines'] == previous['deadlines']
    for old, new in zip(previous['passes'], pattern['passes']):
        assert old['sha256'][0] == new['hashes'][0] and old['sha256'][1] != new['hashes'][1]
    result = dict(stock=native, y_patch_sha256=sha256(model.PHASE_PATCH.read_bytes()).hexdigest(),
                  chroma_patch_sha256=sha256(model.CHROMA_PATCH.read_bytes()).hexdigest(),
                  row_fields=['y', 'c_row', 'c_address', 'input_begin', 'input_end_exclusive', 'even', 'odd'],
                  labelled_y_only=before, labelled_corrected=after, first_output_tag2=alternate,
                  corrected_pattern=pattern, corrected_late=late)
    return json.loads(json.dumps(result))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=stock.SITES)
    parser.add_argument('master', type=Path)
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--trace', action='store_true', help='emit the per-build vertical_chroma record')
    output.add_argument('--check-trace', action='store_true', help='compare with the tracked chroma audit')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with trace assertions enabled')
    actual = replay_cases(producer.load_master(args.master, args.build), args.build)
    if args.trace:
        print(json.dumps(actual, indent=2))
        return
    if args.check_trace and actual != json.loads(TRACE.read_text(encoding='utf-8'))['vertical_chroma'][args.build]:
        raise SystemExit(f'{args.build}: inspect --trace before changing the reference')
    print(f'{args.build} PASS: native controls, paired IIP and JPEG row grids, bounds, retries and deadlines')
    print(f'{args.build} BLOCKED: physical filter and lane mapping, AVC sample and MOV close')


if __name__ == '__main__':
    main()
