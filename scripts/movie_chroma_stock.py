"""Audit stock IIP window and JPEG format programming on the movie STOP path."""

from contextlib import contextmanager
from hashlib import sha256
from struct import unpack_from
from typing import NamedTuple
from unittest.mock import patch

from unicorn import UC_HOOK_MEM_WRITE

import analyze_frame_producer as producer
from check_movie_iip_deadline import DeadlineWork, run_stop
from movie_iip_model import PIN, contract
from trace_mipu_wait import LR, PC, R0, R1, R2, code_hooks, registers, word

IIP = 0x20100000
JPEG = 0x24072000
JPEG_REGISTERS = (0, 4, 0x18, 0x1C, 0x400, 0x404, 0x410, 0x414, 0x418, 0x41C,
                  0x430, 0x434, 0x440)


class Sites(NamedTuple):
    iip_builder: int
    iip_wrapper: int
    iip_pack: int
    iip_store: int
    y_origin: int
    c_origin: int
    jpeg_job: int
    jpeg_config: int
    jpeg_program: int
    jpeg_format_store: int
    jpeg_go: int
    rgb_wrapper: int
    rgb_convert: int


SITES = {
    'C1.62': Sites(0x102B8294, 0x102BF006, 0x103BF3AE, 0x103BF528, 0x103A493C, 0x103A4960,
                   0x102B4B7C, 0x103C819E, 0x103BFCF4, 0x103BFD10, 0x103C01F8,
                   0x102C32E4, 0x102B49EA),
    'C1.70': Sites(0x102B8648, 0x102BF3BA, 0x103C014A, 0x103C02C4, 0x103A5668, 0x103A568C,
                   0x102B4F30, 0x103C8FCE, 0x103C0A90, 0x103C0AAC, 0x103C0F94,
                   0x102C3698, 0x102B4D9E),
}


def control_word(window):
    """The firmware packer's low control word, independent of the model."""
    return (1 | ((window[0x20] & 7) << 4) | ((window[0x21] & 15) << 8)
            | ((window[0x36] & 1) << 12) | ((window[0x22] & 7) << 16)
            | ((window[0x23] & 7) << 20) | (window[0x37] << 24))


class StockChromaWork(DeadlineWork):
    """Observe the unchanged firmware submissions with the existing Y-only fix."""

    def __init__(self, service, build, timeline):
        super().__init__(service, build, timeline, case='dram_output', phase_y=True)
        self.sites = SITES[build]
        self.window_calls = []
        self.iip_passes = []
        self.jpeg_builders = []
        self.jpeg_configs = {}
        self.jpeg_attempts = []
        self.jpeg_ports = {}

    @contextmanager
    def observe(self):
        trace, sites = self.service.trace, self.sites

        def iip_window(cpu, pc, width, unused):
            self.window_calls.append(registers(cpu, R0, R1, LR))

        def jpeg_job(cpu, pc, width, unused):
            recipe, _, packet, lr = registers(cpu, R0, R1, R2, LR)
            self.jpeg_builders.append((word(trace, recipe), packet, lr))

        def jpeg_config(cpu, pc, width, unused):
            job, cfg = registers(cpu, R0, R1)
            raw = bytes(cpu.mem_read(job, 0x40))
            self.jpeg_configs[cfg] = job, raw

        def jpeg_program(cpu, pc, width, unused):
            cfg = cpu.reg_read(R1)
            job, raw = self.jpeg_configs[cfg]
            self.jpeg_program_state = job, raw, bytes(cpu.mem_read(cfg, 0xb8))

        def jpeg_write(cpu, access, addr, width, value, unused):
            off = addr - JPEG
            if off not in JPEG_REGISTERS:
                return
            assert width == 4
            pc = cpu.reg_read(PC)
            old = self.jpeg_ports.get(off, (0, 0))[1]
            self.jpeg_ports[off] = pc, value
            if off == 0x404 and value & 0x4000 and not old & 0x4000:
                assert self.jpeg_ports[4][1] & 1
                self.jpeg_attempts.append((self.jpeg_program_state, dict(self.jpeg_ports)))

        hooks = {sites.iip_wrapper: iip_window, sites.jpeg_job: jpeg_job,
                 sites.jpeg_config: jpeg_config, sites.jpeg_program: jpeg_program}
        mmio = trace.cpu.hook_add(UC_HOOK_MEM_WRITE, jpeg_write, begin=JPEG, end=JPEG + 0xfff)
        try:
            with super().observe(), code_hooks(trace, hooks):
                yield
        finally:
            trace.cpu.hook_del(mmio)

    def drive_job(self, request, raw, context):
        src, dst, scale = contract(self.service.trace, request)
        assert len(self.window_calls) == 2
        windows = [window_snapshot(self.service.trace, self.sites, request, view, call)
                   for view, call in zip((src, dst), self.window_calls)]
        self.window_calls.clear()
        seq = request['sequence']
        expected = [(2, 0), (1, 0)] if seq == 1 else [(1, 0), (1, 0)]
        assert [(d['tag'], d['format']) for d in windows] == expected
        # Only the horizontal crop is needed here; the previous experiment owns Y phase.
        assert windows[0]['crop'][0] * 65536 + (0, 0x8000, 0x4000, 0x8000)[seq - 1] == scale['phase'][0]
        self.iip_passes.append(dict(sequence=seq, windows=windows, x_phase_q16=scale['phase'][0],
                                    x_step_q16=scale['step'][0], y_step_q16=scale['step'][1]))
        return super().drive_job(request, raw, context)


def window_snapshot(trace, sites, request, view, call):
    descriptor, window, lr = call
    assert descriptor == view['descriptor']
    entry, = [e for e in request['entries'] if e[3] == window]
    assert ((entry[0] >> 8) & 255) == view['channel']
    raw = bytes(trace.cpu.mem_read(window, 0x40))
    assert tuple(raw[i] for i in (0x20, 0x21, 0x22, 0x23, 0x36, 0x37)) == (
        0, (0, 2)[view['tag'] - 1], 0, 0, 0, 9)
    begin = IIP + 0x400 + 0x40 * view['channel']
    stores = [row for row in request['mmio'] if begin <= row['address'] < begin + 13 * 4]
    assert [(r['pc'], r['address'], r['width']) for r in stores] == [
        (sites.iip_store, begin + 4 * i, 4) for i in range(13)]
    words = [r['value'] for r in stores]
    assert words[0] == control_word(raw) == view['control']
    assert unpack_from('<2I', raw) == tuple(view['pitches']) == tuple(words[4:6])
    assert unpack_from('<2I', raw, 0x10) == tuple(view['planes']) == tuple(words[9:11])
    assert unpack_from('<2H', raw, 0x32) == tuple(view['extent'])
    return dict(descriptor=descriptor, builder_call=(lr & ~1) - 4, window=window, bytes=raw.hex(),
                tag=view['tag'], format=view['format'], crop=view['origin'], active=view['active'],
                stored=view['stored'], active_c_rows=view['active'][1] // view['tag'],
                c_pairs_per_row=view['active'][0] // 2, stored_c_rows=view['stored'][1] // view['tag'],
                pitches=view['pitches'], planes=view['planes'], extent=view['extent'],
                channel=view['channel'], control=words[0], window_register=begin, words=words)


def jpeg_attempts(work):
    outputs = {row['windows'][1]['descriptor']: row['windows'][1] for row in work.iip_passes}
    descriptors = {packet: (addr, (lr & ~1) - 4) for addr, packet, lr in work.jpeg_builders}
    attempts = []
    for (job, raw, config), writes in work.jpeg_attempts:
        addr, call = descriptors[job]
        surface = outputs[addr]
        tag, initial_shift, w, h = unpack_from('<BBHH', raw)
        assert (tag, [w, h], surface['crop']) == (surface['tag'], surface['active'], [0, 0])
        assert config[0x18] == tag and initial_shift == 0
        shift = config[0x56]
        regs = {off: writes[off][1] for off in JPEG_REGISTERS}
        assert writes[0][0] == work.sites.jpeg_format_store and writes[0x404][0] == work.sites.jpeg_go + 14
        assert regs[0] == 0x30 | tag
        assert (regs[0x400] >> 2) & 3 == config[0x54]
        assert (regs[0x400] >> 4) & 3 == shift
        assert [regs[0x1C], regs[0x18]] == [w >> shift, h >> shift]
        assert [regs[0x418], regs[0x41C]] == [w, h]
        assert [regs[0x410], regs[0x414]] == list(unpack_from('<2I', raw, 0x0C)) == surface['pitches']
        assert [regs[0x430], regs[0x434]] == list(unpack_from('<2I', raw, 0x14)) == surface['planes']
        assert regs[0x440] == unpack_from('<I', raw, 0x1C)[0]
        attempts.append(dict(job=job, descriptor=addr, builder_call=call, tag=tag,
                             initial_shift=initial_shift, shift=shift,
                             config_format=config[0x18], config_mode=config[0x54],
                             mode_word=regs[0x400], destination=regs[0x440],
                             registers={hex(k): v for k, v in regs.items()}))
    assert len(attempts) == 23 and len(descriptors) == 4
    assert [r['descriptor'] for r in work.iip_passes[0]['windows']] == [0x20006418, 0x200B0450]
    assert list(dict.fromkeys(r['descriptor'] for r in attempts)) == [
        work.iip_passes[i]['windows'][1]['descriptor'] for i in (2, 1, 3, 0)]
    return attempts


class ProbeTrace(producer.Trace):
    def memory_helper(self, cpu, address, size, unused):
        if address == self.s.clear and cpu.reg_read(R1) == 0xa0:
            # The packet builder uses a size not in Trace's usual whitelist.
            # Let the original clear routine run; no synthetic packet contents.
            return
        return super().memory_helper(cpu, address, size, unused)


def native_probes(data, build, surface, destination):
    sites = SITES[build]
    trace = ProbeTrace(data, producer.BUILDS[build][1])
    desc, window, node, recipe, view, job, cfg, obj = (
        producer.RAM + offset for offset in range(0x7000, 0x8000, 0x200))
    trace.cpu.mem_map(JPEG, 4096)
    trace.put(recipe, '3I', desc, view, 0x3600)
    trace.put(view + 8, 'I', destination)
    trace.put(node, '2I', 5 << 8, 0)
    trace.put(node + 0x0c, 'I', window)
    planes, pitches, active, stored = (surface[k] for k in ('planes', 'pitches', 'active', 'stored'))

    def iip(tag, fmt, chroma):
        trace.put(desc, 'BB8H2x2I', tag, fmt, *pitches, *stored, *active, 0, 0, planes[0], chroma)
        trace.cpu.mem_write(window, bytes(0x40))
        trace.run(sites.iip_wrapper, desc, window)
        trace.run(sites.iip_pack, node, stop=sites.iip_store + 0x0c)
        raw = bytes(trace.cpu.mem_read(window, 0x40))
        regs = trace.unpack(IIP + 0x540, '13I')
        assert control_word(raw) == regs[0]
        return raw, regs

    def jpeg(shift):
        trace.cpu.mem_write(JPEG, bytes(4096))
        trace.cpu.mem_write(cfg, bytes(0xb8))
        trace.run(sites.jpeg_job, recipe, 0, job, stop=sites.jpeg_job + 0x72)
        trace.put(job + 1, 'B', shift)
        trace.run(sites.jpeg_config, job, cfg)
        trace.run(sites.jpeg_program, obj, cfg)
        trace.run(sites.jpeg_go)
        regs = {hex(4 * i): value for i, value in enumerate(trace.unpack(JPEG, '1024I')) if value}
        return bytes(trace.cpu.mem_read(job, 0x38)), bytes(trace.cpu.mem_read(cfg, 0xb8)), regs

    def origin(tag):
        # A 2x2 subrectangle stays in bounds. Odd rows exercise address
        # arithmetic only; none of these crops is submitted as a device job.
        trace.put(desc + 0x0a, '2H', 2, 2)
        points = []
        for x, y in ((0, 0), (14, 1), (14, 2), (14, 17), (active[0] - 2, active[1] - 2)):
            trace.put(desc + 0x0e, '2H', x, y)
            pointers = []
            for pc in (sites.y_origin, sites.c_origin):
                trace.run(pc, desc)
                pointers.append(trace.cpu.reg_read(R0))
            assert pointers == [planes[0] + x + pitches[0] * y,
                                planes[1] + x + pitches[1] * (y // tag)]
            points.append(dict(crop=[x, y], planes=pointers))
        return points

    vectors = []
    paired = []
    for tag in (1, 2):
        iw, ir = iip(tag, 0, planes[1])
        jj, jc, jr = jpeg(0)
        assert (iw[0x21], ir[0], jj[0], jc[0x18], jr['0x0']) == (
            2 * (tag - 1), 0x09000001 | ((tag - 1) << 9), tag, tag, 0x30 | tag)
        assert [jr[k] for k in ('0x410', '0x414', '0x418', '0x41c', '0x430', '0x434')] == (
            pitches + active + planes)
        paired.append((iw, ir, jj, jc, jr))
        vectors.append(dict(tag=tag, format=0, iip_window=iw.hex(), iip_words=ir, jpeg_job=jj.hex(),
                            jpeg_config=jc.hex(), jpeg_registers=jr,
                            origin_arithmetic_only=dict(active=[2, 2], points=origin(tag)),
                            active_c_rows=active[1] // tag))
    a, b = paired
    differences = [[i for i, (x, y) in enumerate(zip(left, right)) if x != y]
                   for left, right in zip(a[:4], b[:4])]
    assert differences == [[0x21], [0], [0], [0x18]]
    assert a[4].keys() == b[4].keys()
    assert [key for key, value in a[4].items() if b[4][key] != value] == ['0x0']

    independent_fmt = []
    for fmt, expected in ((2, 1), (5, 2)):
        iw, ir = iip(1, fmt, planes[1])
        assert iw[:0x22] + iw[0x23:] == a[0][:0x22] + a[0][0x23:]
        assert iw[0x22] == expected and ir[0] == a[1][0] | (expected << 16) and ir[1:] == a[1][1:]
        _, _, jr = jpeg(0)
        assert jr == a[4]
        independent_fmt.append(dict(descriptor_format=fmt, window_22=iw[0x22], control=ir[0],
                                    jpeg_format=jr['0x0']))
    for tag in (1, 2):
        iw, ir = iip(tag, 0, 0)
        assert iw[0x21] == 6 and ir[0] == 0x09000601 and ir[10] == 0
    iip(1, 0, planes[1])
    jj, jc, jr = jpeg(1)
    assert jj[1] == jc[0x56] == 1 and jr['0x400'] == a[4]['0x400'] | 0x10
    assert jr['0x0'] == a[4]['0x0'] and jr['0x18'] == active[1] // 2 and jr['0x1c'] == active[0] // 2
    assert [key for key, value in jr.items() if a[4].get(key) != value] == ['0x18', '0x1c', '0x400']
    return dict(tag_vectors=vectors, independent_iip_formats=independent_fmt, no_c_control=0x09000601,
                jpeg_shift_control=dict(shift=1, config_mode=jc[0x54], registers=jr),
                rgb_pair_order=rgb_pair_order(trace, sites))


def rgb_pair_order(trace, sites):
    """Run a separate stock RGB caller; compare named color axes and byte guards."""
    src, dst, rgb, y, c = (producer.RAM + offset for offset in range(0x8000, 0x8a00, 0x200))
    red, green, blue = (255, 0, 0), (0, 255, 0), (0, 0, 255)
    colors = (red, red, blue, blue, green, green, red, blue)
    trace.put(src, '7H2xI', 12, 4, 2, 4, 2, 0, 0, rgb)
    trace.cpu.mem_write(rgb, bytes(channel for pixel in colors for channel in pixel))
    canary = 0xa5
    untouched = bytes([canary]) * 10
    rows = []
    for tag in (1, 2):
        trace.put(dst, 'BB8H2x2I', tag, 0, 4, 4, 4, 2, 4, 2, 0, 0, y, c)
        for plane in (y, c):
            trace.cpu.mem_write(plane - 1, untouched)
        # The wrapper's argument 2 = 1 selects its original CPU branch.
        if tag == 1:
            trace.run(sites.rgb_wrapper, src, dst, 1, stop=sites.rgb_convert + 0x18a)
        else:
            trace.run(sites.rgb_wrapper, src, dst, 1)
            assert trace.cpu.reg_read(R0) == 0
        yp, cp = [bytes(trace.cpu.mem_read(plane - 1, 10)) for plane in (y, c)]
        if tag == 1:
            # Y positive weights identify input order. For blue, Cr=108
            # distinguishes the observed -20*B from the nearby -21*B variant.
            assert yp[1:-1] == bytes((76, 76, 28, 28, 149, 149, 76, 28))
            assert cp[1:-1] == bytes((85, 255, 255, 108, 43, 21, 170, 182))
            assert yp[0] == yp[-1] == cp[0] == cp[-1] == canary
        else:
            assert yp == cp == untouched
        rows.append(dict(tag=tag, format=0, y=list(yp[1:-1]), c=list(cp[1:-1]), guards=canary))
    return dict(rgb=colors, rows=rows, cpu_branch_parameter=1,
                native_call=sites.rgb_wrapper + 0x4e,
                cb_store=sites.rgb_convert + 0x158, cr_store=sites.rgb_convert + 0x15e,
                before_cache_maintenance=sites.rgb_convert + 0x18a,
                y_coefficients=[77, 150, 29], cb_coefficients=[-43, -85, 128], cr_coefficients=[128, -107, -20],
                scope='CPU producer, tag 1 format 0; tag 2 rejected, hardware lane mapping not tested.')


def audit(data, build):
    """Return JSON-compatible observations for a hash-checked stock build."""
    digest = sha256(data).hexdigest()
    if digest != producer.BUILDS[build][0]:
        raise ValueError(f'{build}: unsupported master image')

    observed = []

    def make_work(service, version, timeline):
        work = StockChromaWork(service, version, timeline)
        observed.append(work)
        return work

    with patch.object(producer, 'PIXELS', 0x90000000):
        report = run_stop(data, build, work_factory=make_work)
    work, = observed
    passes = work.iip_passes
    assert len(passes) == 4
    attempts = jpeg_attempts(work)
    result = report['following_movie_phases']['work']['result']
    assert result == 1
    control_surface = passes[-1]['windows'][1]
    control_destination, = {r['destination'] for r in attempts if r['descriptor'] == control_surface['descriptor']}
    probes = native_probes(data, build, control_surface, control_destination)
    addresses = SITES[build]._asdict()
    return dict(status='PASS', build=build, master_sha256=digest, model_pin=PIN, load_base=producer.BASE,
                addresses=addresses, offsets={k: v - producer.BASE for k, v in addresses.items()},
                stock_passes=passes, stock_jpeg_attempts=attempts, work_result=result, probes=probes,
                scope='Stock descriptor address and format controls; model-backed STOP, no physical DMA.',
                first_model_gaps=['IIP ev_window does not propagate the native window control to the image layout.',
                                  'JPEG jpegco_run does not pass its already read format bits to the encoder.'],
                bounds='The native controls distinguish full and half C source rows. '
                       'The separate tag-1 CPU producer writes CbCr. Physical filter, physical lane '
                       'mapping, tag-2 lane order and physical JPEG output sampling are not established.')
