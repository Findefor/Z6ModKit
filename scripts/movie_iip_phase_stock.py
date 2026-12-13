"""Audit the stock movie IIP phase producer and a separate native Y reader."""

from contextlib import contextmanager
from hashlib import sha256
from struct import unpack_from
from typing import NamedTuple
from unittest.mock import patch

from unicorn import UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_R5 as R5, UC_ARM_REG_R6 as R6, UC_ARM_REG_R8 as R8,
                               UC_ARM_REG_R9 as R9, UC_ARM_REG_R10 as R10)

import analyze_frame_producer
from analyze_frame_producer import BASE, BUILDS, RAM, STACK, Trace
from check_movie_iip_deadline import DeadlineWork
from check_movie_mode2 import run_case as run_stop
from trace_mipu_wait import LR, PC, R0, R1, R2, R3, R4, SP, code_hooks, registers, word

UNIT = 1 << 16
PHASE_MASK = (1 << 31) - 1
STEP_MASK = (1 << 24) - 1
SCATTER_RECORD = 0x10034020
POINTER_PORT = 0x20100C90
START_PORT = 0x20100960


class Sites(NamedTuple):
    builder: int
    prescale_return: int
    table_store: int
    mmio_store: int
    unit_start: int
    reader: int


SITES = {
    'C1.62': Sites(0x102B8350, 0x102B9230, 0x102B9262, 0x103BF870, 0x103BEA14, 0x102B944A),
    'C1.70': Sites(0x102B8704, 0x102B95E4, 0x102B9616, 0x103C060C, 0x103BF7B0, 0x102B97FE),
}
STOCK_PASS_GEOMETRY = (
    ((3840, 2160), (3984, 2176), (128, 0), (3840, 2160), (3840, 2160), 0),
    ((3840, 2160), (3840, 2160), (0, 0), (1920, 1080), (1920, 1080), 0),
    ((1920, 1080), (1920, 1088), (0, 0), (640, 360), (1280, 720), 0),
    ((640, 360), (640, 360), (0, 0), (160, 120), (320, 240), 1),
)
STOCK_WORDS = ((0x800000, 0), (0x8000, 0x8000), (0x4000, 0x4000), (0x8000, 0x7FC48000))


def signed(value, width):
    sign = 1 << (width - 1)
    return (value & (2 * sign - 1)) - (2 * sign if value & sign else 0)


def phase_prediction(source, origin, canvas, fit):
    """Integer reference for the non-upscale geometries in the probes."""
    sw, sh = source
    cw, ch = canvas
    assert 0 < cw <= sw and 0 < ch <= sh
    fw, fh = cw, ch
    if fit:
        fit_height = sh * cw // sw
        if fit_height < ch:
            fh = fit_height
        else:
            fw = sw * ch // sh
    fitted = fw, fh
    margin = (cw - fw) // 2, (ch - fh) // 2
    step = sw * UNIT // fw, sh * UNIT // fh
    half = tuple((length - 1) * stride // 2 for length, stride in zip(fitted, step))
    phase = tuple((length - 1) * (UNIT // 2) - mid + offset * UNIT - pad * stride
                  for length, mid, offset, pad, stride in zip(source, half, origin, margin, step))
    return dict(fitted=fitted, margin=margin, step=step, half=half, phase_q16=phase)


class Arithmetic:
    """Observe registers before packing, not phase inferred from the model."""
    def __init__(self, trace, sites):
        self.trace, self.sites = trace, sites
        self.rows = []
        self.pending_canvas = None

    def prescale(self, cpu, pc, width, unused):
        self.pending_canvas = registers(cpu, R1, R2)
        self.requested = tuple(word(self.trace, addr) for addr in self.pending_canvas)

    def prescale_ratio(self, cpu, pc, width, unused):
        self.ratio = cpu.reg_read(R6)

    def prescale_factor(self, cpu, pc, width, unused):
        self.factor = cpu.reg_read(R6)

    def after_prescale(self, cpu, pc, width, unused):
        self.canvas = tuple(word(self.trace, addr) for addr in self.pending_canvas)

    def entry(self, cpu, pc, width, unused):
        sw, sh, width, height, sp = registers(cpu, R0, R1, R2, R3, SP)
        x, y, cw, ch, dw, dh, fit, addr = self.trace.unpack(sp, '8I')
        assert (cw, ch) == (dw, dh)
        self.rows.append(dict(source=(sw, sh), storage=(width, height), origin=(x, y),
                              canvas=(cw, ch), fit=fit, address=addr,
                              before=self.trace.unpack(addr, '8I'), half=[]))

    def fitted(self, cpu, pc, width, unused):
        self.rows[-1]['native_fitted'] = registers(cpu, R1, R4)

    def x_margin(self, cpu, pc, width, unused):
        self.rows[-1]['x_margin'] = cpu.reg_read(R8)

    def y_margin(self, cpu, pc, width, unused):
        self.rows[-1]['y_margin'] = cpu.reg_read(R2)

    def half(self, cpu, pc, width, unused):
        self.rows[-1]['half'].append(signed(cpu.reg_read(R0), 32))

    def record(self, cpu, pc, width, unused):
        x, y, dx, dy = registers(cpu, R10, LR, R9, R6)
        self.rows[-1].update(phase_q16=(signed(x, 32), signed(y, 32)), step=(dx, dy))

    def hooks(self, *, prescale=False):
        b = self.sites.builder
        callbacks = {
            b: self.entry,
            b + 0x80: self.half,       # plain X: after signed 64-bit divide by 2
            b + 0x98: self.half,       # plain Y
            b + 0xAA: self.fitted,     # fitted size chosen by aspect-ratio comparison
            b + 0xBC: self.x_margin,   # X margin after truncation
            b + 0xCA: self.y_margin,   # Y margin after truncation
            b + 0xD6: self.half,       # aspect-fit X
            b + 0xFA: self.half,       # aspect-fit Y
            b + 0x118: self.record,   # immediately before BFI of Y
        }
        if prescale:
            callbacks[b + 0x2CE] = self.prescale
            callbacks[b + 0x2E4] = self.prescale_ratio
            callbacks[b + 0x30A] = self.prescale_factor
            callbacks[self.sites.prescale_return] = self.after_prescale
        return code_hooks(self.trace, callbacks)


def check_packing(row, words):
    predicted = phase_prediction(row['source'], row['origin'], row['canvas'], row['fit'])
    assert row['phase_q16'] == predicted['phase_q16'], (row, predicted)
    assert row['step'] == predicted['step'] and tuple(row['half']) == predicted['half']
    if row['fit']:
        assert row['native_fitted'] == predicted['fitted']
        assert (row['x_margin'], row['y_margin']) == predicted['margin']
    before = row['before']
    for index, value in zip((0, 1, 2, 5), row['phase_q16'] + row['step']):
        mask = PHASE_MASK if index < 2 else STEP_MASK
        assert words[index] == (before[index] & ~mask) | (value & mask)
    assert words[3:5] == tuple(x & ~STEP_MASK for x in before[3:5])
    assert words[6] == (before[6] & ~0x3FFF3FFF) | row['canvas'][0] | (row['canvas'][1] << 16)
    assert words[7] == before[7]
    row.update(words=words, prediction=predicted)


class StockWork(DeadlineWork):
    """Observe a complete stock STOP run, reusing the existing IIP scheduler."""
    @contextmanager
    def observe(self):
        trace, sites = self.service.trace, SITES[self.build]
        self.arithmetic = Arithmetic(trace, sites)
        address = self.p.plane_pair + 0x30
        writes = []
        reader_calls = []

        def write(cpu, action, addr, width, value, unused):
            writes.append((cpu.reg_read(PC), addr, width, value))

        def reader_entry(cpu, pc, width, unused):
            reader_calls.append(pc)

        hooks = [trace.cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=address + lo, end=address + hi)
                 for lo, hi in ((0, 31), (0x78, 0x7B))]
        self.phase_writes = writes
        self.reader_calls = reader_calls
        try:
            with super().observe(), self.arithmetic.hooks(prescale=True), code_hooks(trace, {sites.reader: reader_entry}):
                yield
        finally:
            for hook in hooks:
                trace.cpu.hook_del(hook)

    def drive_job(self, request, raw, context):
        trace, sites = self.service.trace, SITES[self.build]
        arithmetic = self.arithmetic
        index = request['sequence'] - 1
        assert len(arithmetic.rows) == index + 1
        row = arithmetic.rows[-1]
        assert row['canvas'] == arithmetic.canvas
        row['requested'] = arithmetic.requested
        row['prescale'] = dict(width_quotient=arithmetic.ratio, factor=arithmetic.factor)
        assert arithmetic.ratio == row['source'][0] // row['requested'][0]
        assert row['canvas'] == tuple(length * arithmetic.factor for length in row['requested'])
        geometry = tuple(row[key] for key in ('source', 'storage', 'origin', 'requested', 'canvas', 'fit'))
        assert geometry == STOCK_PASS_GEOMETRY[index]
        ports = {entry['address']: entry for entry in request['mmio']}
        pointer, start = ports[POINTER_PORT], ports[START_PORT]
        table = pointer['value']
        assert pointer['pc'] == sites.mmio_store and start['pc'] == sites.unit_start and start['value'] == 1
        assert request['mmio'].index(pointer) < request['mmio'].index(start)
        scaler = row['address']
        assert word(trace, table) == 0x111C0000 and word(trace, table + 0x58) == scaler
        words = trace.unpack(scaler, '8I')
        assert words[:2] == STOCK_WORDS[index]
        check_packing(row, words)
        writes = list(self.phase_writes)
        self.phase_writes.clear()
        assert writes == [
            (sites.builder + 0x12C, scaler, 4, words[0]),
            (sites.builder + 0x132, scaler + 4, 4, words[1]),
            (sites.builder + 0x132, scaler + 8, 4, words[2]),
            (sites.builder + 0x142, scaler + 0x14, 4, words[5]),
            (sites.builder + 0x142, scaler + 0x18, 4, words[6]),
            (sites.builder + 0x14C, scaler + 0x0C, 4, words[3]),
            (sites.builder + 0x14C, scaler + 0x10, 4, words[4]),
            (sites.table_store, table + 0x58, 4, scaler),
        ]
        row.update(writes=writes, mmio=(pointer, start))
        return super().drive_job(request, raw, context)


def read_y(trace, sites, words, source_rows):
    """Execute the native Y size helper through its descriptor store, before cache maintenance."""
    address = RAM + 0x8100
    trace.put(address, '8I', *words)
    result = {}

    def after_unpack(cpu, pc, width, unused):
        result['phase_q16'] = signed(cpu.reg_read(R1), 32)

    def divide(cpu, pc, width, unused):
        result['numerator'], result['step_q16'] = registers(cpu, R1, R0)

    def after_divide(cpu, pc, width, unused):
        result['quotient'] = cpu.reg_read(R0)

    reader = sites.reader
    callbacks = {reader + 0x0E: after_unpack, reader + 0x1C: divide, reader + 0x20: after_divide}
    with code_hooks(trace, callbacks):
        trace.run(reader, source_rows, 0, address, 0, stop=reader + 0x3C)

    phase, step = signed(words[1], 31), signed(words[5], 24)
    numerator = source_rows * UNIT - phase + step - 1
    assert numerator >= 0 and step > 0
    assert result == dict(phase_q16=phase, step_q16=step, numerator=numerator, quotient=numerator // step)
    result['height'] = (word(trace, address + 0x18) >> 16) & 0x3FFF
    assert result['height'] == ((result['quotient'] + 1) & ~1)
    return result


def control_vectors(data, build, sites):
    trace = Trace(data, BUILDS[build][1])
    addr = RAM + 0x8000
    vectors = []
    # The producer sees geometry, not an already computed phase. Start the
    # two sentinel calls with opposite old bit-31 values in the output only.
    inputs = (
        ('unity', (640, 360), (640, 360), 0, 0),
        ('positive_half', (640, 360), (320, 180), 1, 0),
        ('negative_near_zero', (640, 360), (320, 182), 1, 0),
        ('height_limited', (640, 360), (328, 180), 1, 0),
        ('fractional_divisions', (640, 360), (426, 240), 1, 0),
        ('negative_beyond_signed24', (640, 360), (320, 360), 1, 0),
        ('odd_y_product', (640, 352), (336, 240), 1, 0),
        ('sentinel_clear', (640, 360), (320, 240), 1, 0),
        ('sentinel_set', (640, 360), (320, 240), 1, 0x80000000),
    )
    for name, source, canvas, fit, sentinel in inputs:
        trace.put(addr, '8I', sentinel, sentinel, 0, 0, 0, 0, 0, 0)
        trace.put(STACK, '8I', 0, 0, *canvas, *canvas, fit, addr)
        arithmetic = Arithmetic(trace, sites)
        with arithmetic.hooks():
            trace.run(sites.builder, *source, *source, stop=sites.builder + 0x154)
        row, = arithmetic.rows
        words = trace.unpack(addr, '8I')
        check_packing(row, words)
        vectors.append(dict(name=name, reader=read_y(trace, sites, words, source[1]), **row))

    assert vectors[0]['phase_q16'] == (0, 0)
    assert vectors[1]['phase_q16'] == (0x8000, 0x8000)
    assert vectors[2]['phase_q16'] == (0x8000, -0x18000)
    assert vectors[3]['phase_q16'] == (-0x78000, 0x8000)
    assert any(step % UNIT for step in vectors[4]['step'])
    below = vectors[5]
    assert below['reader']['phase_q16'] != signed(below['words'][1], 24)
    assert vectors[6]['step'][1] == 125373 and vectors[6]['half'][1] == 11471629
    assert vectors[6]['phase_q16'][1] == -3480505
    clear, set_bit = vectors[-2:]
    assert clear['phase_q16'] == set_bit['phase_q16'] == (0x8000, -0x3B8000)
    assert clear['reader'] == set_bit['reader']
    assert all(a ^ b == 0x80000000 for a, b in zip(clear['words'][:2], set_bit['words'][:2]))
    assert clear['words'][2:] == set_bit['words'][2:]
    return trace, vectors


def paired_caller(data, build, sites):
    """Another native caller passes the same scaler to both functions."""
    entry, cache = {'C1.62': (0x102BD5B2, 0x1034AE88),
                    'C1.70': (0x102BD966, 0x1034BDAC)}[build]
    trace = Trace(data, BUILDS[build][1])
    src, dst = RAM + 0x1000, RAM + 0x2000
    trace.put(src + 6, '6H', 640, 180, 640, 180, 0, 0)
    trace.put(dst + 6, '6H', 320, 240, 320, 240, 0, 0)
    descriptor = word(trace, entry + 0x35A)
    seen = []

    def observe(cpu, pc, width, unused):
        if pc == sites.builder:
            assert word(trace, cpu.reg_read(SP) + 28) == descriptor
        elif pc == cache:
            assert registers(cpu, R0, R1) == (descriptor, 32)
            cpu.reg_write(PC, cpu.reg_read(LR))
        else:
            assert cpu.reg_read(R2) == descriptor
        seen.append(pc)

    with code_hooks(trace, {pc: observe for pc in (sites.builder, cache, sites.reader)}):
        trace.run(entry, stop=sites.reader + 14, regs=((R5, src), (R6, dst), (R10, 180)))
    assert seen == [sites.builder, cache, sites.reader]
    raw, decoded = word(trace, descriptor + 4), signed(trace.cpu.reg_read(R1), 32)
    assert (raw, decoded) == (0x7FFFE000, -8192)
    return dict(entry=entry, skipped_cache=cache, descriptor=descriptor, source=[640, 180],
                canvas=[320, 240], fit=0, raw_y=raw, phase_q16=decoded)


def startup_template(data, runtime_address):
    source, dest, length, routine = unpack_from('<4I', data, SCATTER_RECORD - BASE)
    assert routine == 0x1002006C and dest <= runtime_address <= dest + length - 32
    rom = source + runtime_address - dest
    words = unpack_from('<8I', data, rom - BASE)
    assert words[:2] == (0, 0)
    return dict(scatter_record=SCATTER_RECORD, copy_routine=routine, rom_address=rom,
                file_offset=rom - BASE, ram_address=runtime_address, words=words)


def audit(data, build):
    """Return JSON-compatible observations for one hash-checked master."""
    digest = sha256(data).hexdigest()
    if digest != BUILDS[build][0]:
        raise ValueError(f'{build}: unsupported master image')

    sites = SITES[build]
    # Thumb encodings identify the decisive BFI and SBFX ops independently of
    # the model. Running the guest still checks the effect of those operations.
    instructions = dict(phase_y_bfi=sites.builder + 0x118, phase_x_bfi=sites.builder + 0x128,
                        step_x_bfi=sites.builder + 0x124, step_y_bfi=sites.builder + 0x136,
                        phase_y_sbfx=sites.reader + 0x0A, step_y_sbfx=sites.reader + 0x12)
    encodings = ('6EF31E03', '6AF31E02', '69F31701', '66F31704', '41F31E01', '43F31700')
    for address, encoding in zip(instructions.values(), encodings):
        assert data[address - BASE:address - BASE + 4] == bytes.fromhex(encoding)

    observed = []

    def make_work(service, version, timeline):
        work = StockWork(service, version, timeline, case='dram_early')
        observed.append(work)
        return work

    with patch.object(analyze_frame_producer, 'PIXELS', 0x90000000):
        run_stop(data, build, work_factory=make_work)
    work, = observed
    passes = work.arithmetic.rows
    assert len(passes) == 4 and not work.reader_calls
    assert passes[-1]['phase_q16'][1] == -0x3B8000
    template = startup_template(data, passes[0]['address'])
    assert passes[0]['before'] == template['words']
    assert all(current['before'] == preceding['words'] for preceding, current in zip(passes, passes[1:]))

    trace, vectors = control_vectors(data, build, sites)
    for row in passes:
        row['separate_y_reader'] = read_y(trace, sites, row['words'], row['source'][1])
        assert row['separate_y_reader']['phase_q16'] == row['phase_q16'][1]
    last_phase = passes[-1]['words'][1]
    assert signed(last_phase, 32) == 0x7FC48000 and signed(last_phase, 24) == -0x3B8000

    addresses = dict(sites._asdict(), **instructions)
    alternatives = {str(width): signed(last_phase, width) for width in (24, 31, 32)}
    return dict(status='PASS', build=build, master_sha256=digest, load_base=BASE,
                addresses=addresses, offsets={key: addr - BASE for key, addr in addresses.items()},
                format=dict(phase_mask=PHASE_MASK, sign_bit=30, preserved_bit=31,
                            fractional_bits=16, step_mask=STEP_MASK),
                startup_template=template, stock_passes=passes, control_vectors=vectors,
                separate_caller=paired_caller(data, build, sites),
                pass4_y_q16_by_signed_width=alternatives,
                reader_calls_on_movie_path=len(work.reader_calls),
                scope='Stock descriptor producer and separate firmware Y reader; no physical IIP reads.')
