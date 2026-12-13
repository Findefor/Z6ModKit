"""Audit vertical phase packing and row selection in the continuous movie STOP."""

import argparse
import ctypes as ct
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from unittest.mock import patch

import numpy as np
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4

import analyze_frame_producer as producer
from check_movie_iip_deadline import DeadlineWork, TRACE, run_stop
import movie_iip_model as model
import movie_iip_phase_stock as stock
from movie_mode2_work import SLOT
from trace_mipu_wait import TIMEOUT

# Stock descriptor helpers for the same 28-byte record. Separate invocations,
# not calls by the movie worker. Y/C origin functions take R0 = descriptor.
ORIGINS = {'C1.62': (0x103a493c, 0x103a4960), 'C1.70': (0x103a5668, 0x103a568c)}
PRIVATE = 0x88000000


def decoder_checks(trace, reader, words):
    """Test the compiled C parser, not just the independent Python sign rule."""
    trace.cpu.mem_map(PRIVATE, 4096)
    native = []
    for word in words:
        trace.put(PRIVATE, '8I', 0x8000, word, 0x20000, 0, 0, 0x20000, 0xf00140, 0)
        # Stop just after SBFX; edge patterns are not submitted as geometry.
        trace.run(reader, 360, 0, PRIVATE, 0, stop=reader + 14)
        native.append(ct.c_int32(trace.cpu.reg_read(UC_ARM_REG_R1)).value)
    results = {}
    for fixed in (False, True):
        device = model.device(trace, phase_y=fixed)
        observed = []
        for word in words:
            trace.put(PRIVATE, '8I', 0x8000, word, 0x20000, 0, 0, 0x20000, 0xf00140, 0)
            result = ct.c_int32()
            assert device.lib.probe_phase_y(PRIVATE, ct.byref(result)) == 0
            assert not device.error
            observed.append(result.value)
        assert device.io == [('read', PRIVATE, 32)] * len(words)
        results['corrected' if fixed else 'pinned'] = observed
    assert results['pinned'] == [stock.signed(w, 32) for w in words]
    assert results['corrected'] == native == [stock.signed(w, 31) for w in words]
    return dict(raw=list(map(hex, words)), native=native, **results)


def surface_checks(trace, build, snapshots):
    """Resolve C row addressing and span from stock code, not allocation size."""
    out = []
    for address, record in snapshots.items():
        desc = producer.OBJ
        trace.cpu.mem_write(desc, record)
        tag, fmt, yp, cp, _, stored_h, w, h, x, y, a, b = trace.unpack(desc, 'BB8H2x2I')
        assert tag in (1, 2) and fmt == y == 0 and yp == cp
        trace.run(trace.s.span, stop=trace.s.span + 0x2c, regs=((UC_ARM_REG_R4, desc),))
        span = trace.cpu.reg_read(UC_ARM_REG_R1)
        assert span == b - a + yp * stored_h // tag
        setup = stock.SITES[build].builder - 0xbc
        trace.run(setup, desc, producer.ARG)
        code, = trace.unpack(producer.ARG + 0x21, 'B')
        assert code == (0 if tag == 1 else 2)
        # Keep the captured format, pitches and bases. Test valid 2x2 crops
        # at top, next even line and last pair; don't issue any pixel job.
        points = []
        for col, row in ((x, 0), (x, 2), (x + w - 2, h - 2)):
            trace.put(desc + 0xa, '4H', 2, 2, col, row)
            pointers = []
            for pc in ORIGINS[build]:
                trace.run(pc, desc)
                pointers.append(trace.cpu.reg_read(UC_ARM_REG_R0))
            assert pointers == [a + yp * row + col, b + cp * (row // tag) + col]
            points.append(dict(x=col, y=row, addresses=pointers))
        out.append(dict(descriptor=hex(address), tag=tag, data_format=fmt, port_code=code, pitch=cp,
                        active_c_pairs=[w // 2, h // tag], stored_c_rows=stored_h // tag,
                        c_base=hex(b), span=span, origin_checks=points))
    assert len(out) == 5
    return dict(origin_sites=list(map(hex, ORIGINS[build])), span_site=hex(trace.s.span),
                setup_site=hex(setup), surfaces=out)


def labelled_input(trace):
    """Plateaus six source lines high: different left/right codes for 360 rows."""
    y, c = trace.unpack(SLOT + 0x2c, '2I')
    for addr, rows, levels in ((y, 2160, 18), (c, 1080, 15)):
        group = np.arange(rows) // 6
        pixels = np.full((rows, 3984), 0xf0, np.uint8)
        if addr == y:
            pixels[:, 128:2048] = (28 + 10 * (group // levels))[:, None]
            pixels[:, 2048:3968] = (36 + 10 * (group % levels))[:, None]
        else:
            pixels[:, 128:3968:2] = (64 + 9 * (group % levels))[:, None]
            pixels[:, 129:3968:2] = (72 + 10 * (group // levels))[:, None]
        trace.cpu.mem_write(addr, pixels.tobytes())


def row_boxes(width, height, output_w, output_h, lanes):
    """Geometric oracle for passes 3 and 4, independent of phase and descriptor.

    Fit by width and center vertically. Coordinates below are in half units
    of source luma. In C, transform the center of the pair of output rows,
    then divide by two; do not integer-round the top bar first.
    """
    factor, rem = divmod(width, output_w)
    assert not rem and factor in (3, 4)
    pad2 = output_h * factor - height
    assert pad2 in (0, 120)
    den = 2 * lanes
    boxes = []
    for j in range(output_h // lanes):
        center = (2 * j + 1) * lanes * factor - 1 - pad2
        radius = factor * lanes
        if not 0 <= center < 2 * height:
            boxes.append((0, 0))
        else:
            boxes.append((max(0, (center - radius) // den),
                          min(height // lanes, (center + radius + den - 1) // den)))
    return boxes


def compare_rows(cpu, io, src, dst, lanes, rejected):
    """Match the exact source transactions and each target row against geometry."""
    sw, sh = src['extent']
    dw, dh = dst['extent']
    start, target = src['planes'][lanes - 1], dst['planes'][lanes - 1]
    sp, dp = src['pitches'][lanes - 1], dst['pitches'][lanes - 1]
    assert sp == sw and dp == dw
    ideal = row_boxes(sw, sh, dw, dh, lanes)
    boxes = [(0, 0)] * len(ideal) if rejected else ideal
    rows = [r for lo, hi in boxes for r in range(lo, hi)]
    reads = [(addr, n) for op, addr, n in io if op == 'read' and start <= addr < start + sh * sp]
    # The next plane may begin before this upper bound only for packed inputs;
    # pass 3 and pass 4 both have separate full-height allocations.
    assert reads == [(start + r * sp, sw) for r in rows]
    writes = [(addr, n) for op, addr, n in io if op == 'write' and target <= addr < target + dh * dp]
    assert writes == [(target + j * dp, dw) for j in range(len(boxes))]
    source = np.frombuffer(cpu.mem_read(start, sp * sh // lanes), np.uint8).reshape(-1, sw)
    actual = np.frombuffer(cpu.mem_read(target, dp * dh // lanes), np.uint8).reshape(-1, dw)
    # Independent row labels on the two flat halves, far from the horizontal seam.
    for j, (lo, hi) in enumerate(boxes):
        if lo == hi:
            assert np.all(actual[j] == (0 if lanes == 1 else 128))
            continue
        for frac in (1, 3):
            strip = source[lo:hi, sw * frac // 4 - 8:sw * frac // 4 + 8].reshape(hi - lo, -1, lanes)
            assert np.all(strip == strip[:, :1, :])
            expected = (strip[:, 0].sum(axis=0) + (hi - lo) // 2) // (hi - lo)
            assert np.array_equal(actual[j, dw * frac // 4:dw * frac // 4 + lanes], expected)
    active = [j for j, (a, b) in enumerate(ideal) if a < b]
    edge = sorted({0, max(0, active[0] - 1), active[0], active[0] + 1, active[-1],
                   min(len(ideal) - 1, active[-1] + 1), len(ideal) - 1})
    return dict(geometric_lines=[active[0], active[-1]],
                observed_boxes_exclusive=[[j, *boxes[j]] for j in edge],
                reads=len(rows), distinct=len(set(rows)), first_last=[rows[0], rows[-1]] if rows else [],
                read_interval=[hex(reads[0][0]), hex(reads[-1][0] + sw)] if rows else None,
                written=[hex(target), hex(target + len(boxes) * dp)],
                distinct_output_rows=int(np.unique(actual, axis=0).shape[0]))


def decode_yuv(jpeg, width, height):
    process = subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-err_detect', 'explode',
                              '-threads', '1', '-f', 'mjpeg', '-i', 'pipe:0', '-frames:v', '1',
                              '-pix_fmt', 'yuvj422p', '-f', 'rawvideo', 'pipe:1'],
                             input=jpeg, stdout=subprocess.PIPE, check=True)
    pixels = np.frombuffer(process.stdout, np.uint8)
    n = width * height
    assert pixels.size == n * 2
    return (pixels[:n].reshape(height, width), pixels[n:].reshape(2, height, width // 2))


def decoded_labels(trace, record, dst, rejected):
    w, h = dst['extent']
    a, b = dst['planes']
    source_y = np.frombuffer(trace.cpu.mem_read(a, w * h), np.uint8).reshape(h, w)
    source_c = np.frombuffer(trace.cpu.mem_read(b, w * h // 2), np.uint8).reshape(h // 2, w // 2, 2)
    jpeg = bytes(trace.cpu.mem_read(record['base'], record['length']))
    y, c = decode_yuv(jpeg, w, h)
    # Compare independent flat-strip medians, not exact equality to lossy JPEG.
    centers = [w // 4, 3 * w // 4]
    def medians(plane):
        return np.stack([np.median(plane[:, x - 8:x + 8], axis=1) for x in centers], 1)

    raw, decoded = medians(source_y), medians(y)
    active = np.where(decoded.max(axis=1) > 16)[0].tolist()
    assert active == ([] if rejected else list(range(15, 105)) if h == 120 else list(range(h)))
    err_y = np.abs(raw - decoded)
    raw_c = np.repeat(source_c[:, w // 4, :], 2, axis=0)
    err_c = np.abs(raw_c - np.median(c[:, :, w // 4 - 8:w // 4 + 8], axis=2).T)
    # Less than half the smallest input code spacing (9). For the rejected
    # path check the entire JPEG, not only the medians.
    assert max(err_y.max(), err_c.max()) < 4.5
    if rejected:
        assert not y.any() and np.all(c == 128)
    return dict(active=[active[0], active[-1]] if active else [],
                max_error_y=float(err_y.max()), max_error_c=float(err_c.max()),
                mean_error_y=round(float(err_y.mean()), 3), mean_error_c=round(float(err_c.mean()), 3),
                y_labels=[[j, *map(int, decoded[j])] for j in (0, 14, 15, 16, 104, 105, h - 1)])


class PhaseWork(DeadlineWork):
    def __init__(self, *args, samples, labels, poison, **kwargs):
        self.samples, self.labels, self.poison = samples, labels, poison
        self.descriptors = {}
        self.targets = {}
        super().__init__(*args, **kwargs)

    def seed_payload(self, trace):
        if self.labels:
            labelled_input(trace)
        else:
            super().seed_payload(trace)

    def drive_job(self, request, raw, context):
        trace = self.service.trace
        cpu = trace.cpu
        src, dst, scale = model.contract(trace, request)
        seq = request['sequence']
        for view in (src, dst):
            ptr = view['descriptor']
            record = bytes(cpu.mem_read(ptr, 28))
            assert self.descriptors.setdefault(ptr, record) == record
        self.targets[seq] = dst
        w, h = dst['extent']
        c = dst['planes'][1]
        cut = w * h // 2
        if self.poison:
            marker = bytes([0xab]) * cut
            assert cpu.mem_read(c + cut, cut) != marker
            cpu.mem_write(c + cut, marker)
        lower = bytes(cpu.mem_read(c + cut, cut))
        super().drive_job(request, raw, context)
        assert lower == cpu.mem_read(c + cut, cut)
        result = next(r['result'] for r in reversed(self.timeline) if r['event'] == 'device_model')
        assert result['status'] == 'PASS'
        assert src['control'] == (0x09000201 if seq == 1 else 0x09000001)
        assert dst['control'] == 0x09000001
        start = src['planes'][1]
        limit = start + src['pitches'][1] * src['extent'][1] // 2
        c_reads = [(a, n) for op, a, n in self.device.io if op == 'read' and start <= a < limit]
        assert len(c_reads) == result['planes'][1]['read_rows']
        span = [hex(c_reads[0][0]), hex(c_reads[-1][0] + c_reads[-1][1])] if c_reads else None
        entry = dict(phase_word=hex(scale['phase'][1]), phase_q16=result['scale']['phase'][1],
                     read_rows=[p['read_rows'] for p in result['planes']],
                     c_read=span, c_read_width=src['extent'][0], c_read_pitch=src['pitches'][1],
                     sha256=[p['verified_sha256'] for p in result['planes']],
                     c_pitch=w, c_written=[hex(c), hex(c + cut)], c_unchanged=[hex(c + cut), hex(c + cut * 2)])
        if self.labels and seq >= 3:
            rejected = seq == 4 and not self.device.phase_y
            for key, lanes in [('Y', 1), ('C', 2)]:
                entry[key] = compare_rows(cpu, self.device.io, src, dst, lanes, rejected)
        self.samples['passes'].append(entry)

    def verify_output_bytes(self, views):
        records = super().verify_output_bytes(views)
        self.samples['inputs'] = self.descriptors
        if self.labels:
            for index, seq in [(1, 3), (3, 4)]:
                self.samples[f'decoded_view_{index}'] = decoded_labels(
                    self.service.trace, records[index], self.targets[seq], seq == 4 and not self.device.phase_y)
        return records


def run(data, build, *, fixed, labels=False, poison=False, late=False, inverted=False):
    samples = dict(passes=[])
    factory = partial(PhaseWork, case='dram_late' if late else 'dram_output', phase_y=fixed,
                      labels=labels, poison=poison, samples=samples, inverted=inverted)
    with patch.object(producer, 'PIXELS', 0x90000000):
        report = run_stop(data, build, work_factory=factory)
    events = report['timeline']

    def rows(name):
        return [r for r in events if r['event'] == name]

    jobs = [r['request'] for r in rows('iip_wait')]
    callbacks = [r['now'] for r in rows('iip_completed')]
    deadlines = [job['deadline'] for job in jobs]
    assert deadlines == ([6203] if late else [6203, 6206, 6209, 6212])
    assert all(j['deadline'] == j['now'] + 3001 and j['wait']['mask'] == 4 for j in jobs)
    assert all(r['worker']['result'] == (TIMEOUT if late else 0) for r in rows('iip_completed'))
    assert callbacks == ([6205] if late else [3205, 3208, 3211, 3214])
    assert [r['now'] for r in rows('worker_deadline')] == ([6203] if late else [])
    end, = rows('before_free')
    result, = rows('work_callback')
    assert result['message'] == 0x041b0060 and result['result'] == int(not late)
    masks = [r['bits'] for r in rows('higher handles')]
    assert masks == ([32, 128] if late else [32, 64, 128])
    phases = report['following_movie_phases']
    assert phases['movie_posts'] == ([2, 4, 16] if late else [2, 4, 8, 4, 16])
    assert phases['phase4']['close_returns'] == [1] and phases['phase4']['writer_latch'] == 1
    returned, = rows('pool_slot_insert_return')
    assert returned['pool'] == (1, 0, 1) and events.index(returned) < events.index(end) < events.index(result)
    assert end['sha256']['A'] == rows('payload_start')[0]['sha256']['A']
    assert len(end['view_jpeg']) == (0 if late else 4)
    sources = {}
    for event in rows('output_device_result'):
        # jpeg_complete checks each actual read against the address sequence.
        j = event['result']
        c, pitch = j['source'][1], j['pitches'][1]
        n = j['distinct_rows'][1]
        assert j['read_rows'][1] == 2 * n
        region = [hex(c), hex(c + pitch * n), pitch, n]
        assert sources.setdefault(hex(event['destination']), region) == region
    samples.update(source_sha256=end['sha256']['A'], deadlines=deadlines, callbacks=callbacks,
                   free_tick=end['now'], work=result['result'],
                   upper=list(map(hex, masks)), jpeg_c_region_pitch_rows=sources,
                   views=end['view_jpeg'], jpeg_starts=len(rows('output_device_result')))
    return samples


def replay_cases(data, build):
    audit = stock.audit(data, build)
    trace = producer.Trace(data, producer.BUILDS[build][1])
    words = [r['words'][1] for r in audit['stock_passes'] + audit['control_vectors']]
    words.extend([audit['separate_caller']['raw_y'], 0x3fc48000, 0x3fffffff, 0x40000000,
                  0x7fffffff, 0x80000000, 0xc0000000, 0xffffffff])
    decoder = decoder_checks(trace, stock.SITES[build].reader, list(dict.fromkeys(words)))
    normal = run(data, build, fixed=True)
    descriptors = normal.pop('inputs')
    surfaces = surface_checks(trace, build, descriptors)

    def case(**kwargs):
        result = run(data, build, **kwargs)
        captures = result.pop('inputs')
        assert captures == dict(list(descriptors.items())[:len(result['passes']) + 1])
        return result

    # Compare against both pinned references rather than replacing either one.
    reference = json.loads(TRACE.read_text(encoding='utf-8'))[build]
    assert reference['master_sha256'] == audit['master_sha256'] and reference['model_pin'] == model.PIN
    baseline = reference['cases']['dram_output']['timeline']
    original = next(row['view_jpeg'] for row in baseline if row['event'] == 'before_free')
    inverted = case(fixed=True, inverted=True)
    assert normal['source_sha256'] != inverted['source_sha256']

    def changed(before, after):
        assert len(before) == len(after) == 4
        return [i for i, (a, b) in enumerate(zip(before, after)) if a['sha256'] != b['sha256']]

    assert changed(original, normal['views']) == [3]
    assert changed(reference['inverted_active']['dram_output']['view_jpeg'], inverted['views']) == [3]
    assert changed(normal['views'], inverted['views']) == [0, 1, 2, 3]
    prior = [row['result'] for row in baseline if row['event'] == 'device_model']
    assert len(prior) == len(normal['passes']) == 4
    for i, (old, new, native) in enumerate(zip(prior, normal['passes'], audit['stock_passes'])):
        assert int(new['phase_word'], 16) == native['words'][1]
        assert new['phase_q16'] == native['phase_q16'][1]
        assert len(old['planes']) == len(new['sha256']) == 2
        for plane, digest in zip(old['planes'], new['sha256']):
            assert (plane['verified_sha256'] == digest) == (i != 3)
    assert normal['free_tick'] == 3237 and normal['jpeg_starts'] == 23
    assert normal['passes'][3]['read_rows'] == [449, 223]
    before = case(fixed=False, labels=True)
    after = case(fixed=True, labels=True)
    assert before['source_sha256'] == after['source_sha256'] != normal['source_sha256']
    assert before['passes'][:3] == after['passes'][:3]
    assert before['passes'][2]['Y']['distinct_output_rows'] == 360
    assert before['passes'][2]['C']['distinct_output_rows'] == 180
    assert before['passes'][3]['read_rows'] == [0, 0]
    assert changed(before['views'], after['views']) == [3]
    assert before['views'][3]['sha256'] == original[3]['sha256']
    # Poison just the lower half of each active tag-1 C region before the
    # device runs. Reads, writes, decodes, hashes and schedule must all match.
    assert case(fixed=True, labels=True, poison=True) == after
    late = case(fixed=True, late=True)
    assert late['passes'] == normal['passes'][:1]
    result = dict(stock=audit, model_pin=model.PIN, patch_sha256=sha256(model.PHASE_PATCH.read_bytes()).hexdigest(),
                  parser_q16=decoder, surface_contract=surfaces, corrected=normal,
                  inverted_active=inverted, labelled_pinned=before, labelled_corrected=after,
                  lower_c_poison_0xab_identical=True, corrected_late=late)
    return json.loads(json.dumps(result))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=stock.SITES)
    parser.add_argument('master', type=Path)
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--trace', action='store_true', help='emit the vertical_phase entry for one build')
    output.add_argument('--check-trace', action='store_true', help='compare with the tracked phase audit')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with trace assertions enabled')
    actual = replay_cases(producer.load_master(args.master, args.build), args.build)
    if args.trace:
        print(json.dumps(actual, indent=2))
        return
    if args.check_trace and actual != json.loads(TRACE.read_text(encoding='utf-8'))['vertical_phase'][args.build]:
        raise SystemExit(f'{args.build}: inspect --trace before changing the phase reference')
    print(f'{args.build} PASS: native signed Y field, row boxes, JPEG labels, C extent and timing controls')
    print(f'{args.build} BLOCKED: full tag-1 C in the model, physical sampling, AVC sample and MOV')


if __name__ == '__main__':
    main()
