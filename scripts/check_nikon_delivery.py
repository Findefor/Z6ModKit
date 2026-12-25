"""One lower FHD30 session. No upper START, camera or firmware write."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from unicorn import UC_HOOK_MEM_WRITE

from analyze_frame_producer import BASE, CTX, CFG, load_master
from avc_pixel_model import Model, library
from avc_producer_stream import IIP, SIZE
from avc_pixel_planes import C_SIZE, Y_SIZE, digest, planar_chroma
from avc_w8_owner import W8Owner
from avc_w8_mipu import PITCH, RH, pack12
from check_avc_output import before_open, counts, session
from check_avc_pixels import execute, LIMIT
from check_nikon_bank_index import OUTPUT_OFFSETS
from check_nikon_mipu import JoinedMipu
from check_nikon_ramp import sensor, target
from check_nikon_rgb_route import HLG, RouteTrace, serialize, SITES_RGB
from check_nikon_route_scope import prepare
from check_nikon_tone import register_image, RGB, ToneMipu
from check_nlog_tables import nlog_code
from check_tone_bank_pixels import SITES, Y_GAINS
from check_nikon_wide import Marked, WidePlanes
from movie_iip_model import MODEL
from trace_card_avc import AVC_ACTIVE
from trace_mipu_wait import LR, R0, R1, R2, R3, R4, code_hooks, ensure_page, registers, word

# Independent cold FE55 headers only. Never copy a window into the guest.
HEADERS = {
    'C1.70': {
        'off': '2ebbdc7f15df8dcd8f89a8c6b497710af40e8e3ee672095ab3745aa0630e90d4',
        'log': 'de7bfb37480ca82afc4ea6dc1ce07645e15778bcd7b800858b433da1b88d6801',
        'hlg': 'dcc3b119b73bf3a7c0313e7e482a4f60fb667c728ec8c51e8421cb1b9b938cf6'},
    'C1.62': {
        'off': '17bc9a4cab21f56b48441dfc0fa29eeced9afc99d161ae4e8c71e2ba4ee6b553',
        'log': '91a0c83ed84d7f33ba450db9a2561e98876a9aba6a9ef3eb6d591af18769cdb7',
        'hlg': 'b8f7e571704217a1689e4114a11ad00f1ba5ae801e0ac10ac37bc038f38c5625'},
}
WINDOWS = ((0x708, 24), (0x724, 4), (0xb00, 20), (0xb64, 20), (0xbac, 4),
           *((k, 412) for k in RGB), *((k, 516) for k in Y_GAINS))
CAPACITY = 40  # event pool must end before the serializer at CFG+1500


def require(ok, why):
    if not ok:
        raise ValueError(why)


def command_order(inputs, slots):
    """Invert actual indexed writes; reject aliases instead of picking an ordinal."""
    lookup = {(row['y'], row['c']): row['generation'] for row in inputs}
    require(len(lookup) == len(inputs) and len(slots) == 2*len(inputs), 'ambiguous or missing pair')
    ordered = []
    for i, ((a, y), (b, c)) in enumerate(zip(slots[::2], slots[1::2])):
        require(a == (i//3 % 2)*32 + 4*(i % 3) and b == a+1, 'wrong bank')
        require((y, c) in lookup, 'unknown pair')
        ordered.append(lookup[y, c])
    require(sorted(ordered) == list(range(1, len(inputs)+1)), 'duplicate assignment')
    return ordered


def verify_reads(row, reads, seen, writes):
    """Match the actual model bus event, not an observer read of guest memory."""
    n = row['generation']
    require(row['fresh'] and row['transactions'] == 3240 and row['writes'] == 1620,
            'no complete transfer')
    require(len(reads) == len(seen) == 2, 'missing DMA')
    for key, size, read, stamp in zip(('y', 'c'), (Y_SIZE, C_SIZE), reads, seen):
        address = row[key]
        require(tuple(stamp) == (n, address, size) and read['kind'] == 'dma' and
                read['frame'] == 0 and read['direction'] == 'read' and read['address'] == address and
                read['size'] == size and read['sha256'] == row[key+'_sha256'], 'wrong episode or bytes')
        require(not any(a < address+size and a+length > address for a, length in writes), 'overwrite')


def stats(steps):
    y = np.asarray(steps, dtype=int)
    require(y.shape == (4096,), 'incomplete grey sweep')
    return dict(levels=len(np.unique(y)), low=int(y.min()), high=int(y.max()),
                first_change=int(np.flatnonzero(y != y[0])[0]),
                last_change=int(np.flatnonzero(y != y[-1])[-1]+1),
                decreases=int(np.count_nonzero(np.diff(y) < 0)),
                stops=y[[252+k for k in (0, 8, 16, 32, 64, 128, 256, 512, 1024, 2048)]].tolist())


def sweep(y):
    return stats(np.frombuffer(y, np.uint8).reshape(1080, 1920)[1000:1016:2, :1024:2].flatten())


def setup(t, b, image, tone):
    settings = {}

    def rgb(t, output):
        snap = bytes(t.cpu.mem_read(CFG, 0x2ce6))
        settings.update(serialize(t, b, output, snap))

    card = prepare(t, b, image, tone, before_pool=rgb)
    owner = W8Owner(t, b, mode=card['mode'], rate=4)
    owner.prepare(CTX)
    owned = owner.slots[0]['descriptor']
    assert all(v == card['source_descriptor'][k] for k, v in owned.items() if k != 'planes')
    card.update(settings=settings, owner=owner, source=None, source_descriptor=owned,
                image=image, arm=tone, profile_bytes=card['profile'],
                live_cells=dict(zip(card['cells'], card['values'])),
                joined={'output': {'snapshot': card['snapshot']}})
    return card


class W8(JoinedMipu):
    def isp_inputs(self, isp):
        # Shared input calibration stimulus, not the RGB or matrix output.
        for i, k in enumerate([884, 512, 512, 684]):
            self.t.put(isp+0x184+6*i, 'HhH', k, -1008, 300)
        self.t.put(isp+0x1a0, 'H', 270)

    active_y = None
    neutral = False
    surfaces = ToneMipu.surfaces

    def configure(self, frame, arg):
        t, build = self.t, self.r.build
        delta = 0 if build == 'C1.70' else 0x13c
        last = 0x1038dda4 if build == 'C1.70' else 0x1038d090
        for literal, pages in [(0x10275ae0-delta, 1), (0x10275aec-delta, 5),
                               (0x10275af0-delta, 2), (last, 1)]:
            base = word(t, literal)
            for j in range(pages):
                ensure_page(t, base + j*4096)
        t.run(0x1026464a - delta)
        assert t.unpack(self.reg.handler_context + 7, '3B') == (1, 0, 0)
        # Stop just after the real RGB producer returns. Later auxiliary
        # calibration is unavailable; this is not a full callback return.
        RouteTrace.call(t, 0x102686b6 - delta, arg, SITES_RGB[build][-1] + 0xf4)
        self.tables = arg + 0x21c
        self.choosers = []

        def observe(cpu, pc, width, unused):
            self.choosers.append(registers(cpu, R1, R2, R3))

        with code_hooks(t, {SITES[build][0]: observe}):
            super().configure(frame, arg)
        assert t.unpack(self.reg.configuration + 0x35c, '2I') == (CFG + 0x93c, self.tables)

    def check_isp(self, read):
        build, card = self.r.build, self.r.src
        arm = card['arm']
        regs = register_image(read)
        self.windows = {k: regs[k:k+length] for k, length in WINDOWS}
        mismatch = [k for k, data in self.windows.items() if data != self.reference[k:k+len(data)]]
        assert mismatch == (list(RGB[1::2]) if arm == 'off' else []), mismatch
        _, store, ordinary, log, _ = SITES[build]
        base = {'off': ordinary, 'log': log, 'hlg': HLG[build]}[arm]
        self.sources = []
        for i, (k, offset) in enumerate(zip(RGB, OUTPUT_OFFSETS)):
            # Off serialized +52=1: bank 1 uses source index 2, not cold index 1.
            addr = base + 410*(2*(i % 2) if arm == 'off' else i)
            rom = card['image'][addr-BASE:addr-BASE+410] + bytes(2)
            assert self.windows[k] == self.t.cpu.mem_read(self.tables+offset, 412) == rom
            self.sources.append(addr)
        assert self.choosers == [(i%2, i//2, self.tables+off) for i, off in enumerate(OUTPUT_OFFSETS)]
        offsets = {a+i for a in RGB for i in range(0, 412, 4)}
        stores = [(pc, off) for pc, off, _ in self.writes if off in offsets]
        assert stores == [(store, off) for off in sorted(offsets)]
        self.config = dict(rom=self.sources, rgb_store=store, stores=len(stores),
                           cold_header=digest(self.reference), different_windows=mismatch,
                           hashes={hex(k): digest(v) for k, v in self.windows.items()})

    def check_bus(self, stage):
        # Exposure grid is exactly the model's hundredths; FE uses float32
        # and nearest-even rounding. Require all four actual full RAW buffers.
        scaled = (1008 + (self.raw.astype(np.float64) - 1008)*np.float32(self.exposure)).astype(np.float32) / 4
        raw = pack12(np.rint(scaled).clip(0, 4095).astype('<u2') * 4)
        traffic = super().check_bus(stage, expected_raw=raw)
        measured = self.t.cpu.mem_read(self.raw_addresses[0], PITCH*RH)
        assert measured == raw
        self.raw_digest = digest(measured)
        return traffic

    exposure = 1.0

    def tick(self, n):
        regs = register_image(self.lib.w8_read)
        assert all(regs[k:k+len(v)] == v for k, v in self.windows.items())
        self.io.clear()
        self.exposure = 1 - (n-1)/100
        assert self.lib.w8_fire(0, self.exposure) == 1
        assert self.lib.w8_generation() == n and not self.error and not self.lib.w8_hits()
        traffic = self.check_bus('first' if n == 1 else 'change')
        if n != 1:
            self.active_y = None
        status, sets = self.notify(n)
        self.generations.append(dict(n=n, raw=self.raw_digest, exposure=self.exposure,
                                     traffic=traffic, status=status, sets=sets, surfaces=self.surfaces('A')))


class ControlStop(Exception):
    """Reached a predeclared negative boundary; never skip a live frame."""


class Worker(Marked):
    def dispatch(self, n, first, wake):
        # Continue from the actual parked task. No explicit invocation of node 77.
        if self.case == 'held':
            t, cpu = self.t, self.t.cpu
            t.advance(self.wait.restore_wait, t.s.event_a8)
            assert cpu.reg_read(R0) == self.frames[n-1][2]
            end = cpu.reg_read(LR) & ~1
            seen = []
            with code_hooks(t, {t.s.submit: lambda *_: seen.append(True)}):
                t.advance(t.s.event_a8, end, thumb=True)
            assert not seen and not cpu.reg_read(R0)
            raise ControlStop('no submit')
        return super().dispatch(n, first, wake)


class Delivery(WidePlanes):
    producer_type = Worker


    def bind_source(self, stack):
        self.up = self.r.upstream = W8(self.r, shape=(2014, 1130, 3024))
        self.up.raw[:] = sensor(target())
        self.up.reference = self.reference
        self.saved, self.copies, self.callbacks = {}, [], []
        self.read_stamps, self.cpu_writes = [], []
        self.idr_y = {}
        cpu = self.t.cpu

        def observe(cpu, pc, width, unused):
            if pc == self.t.s.event_a8:
                self.callbacks.append(cpu.reg_read(R0))
            elif pc == fallback:
                raise ValueError('static W8 path')
            elif cpu.reg_read(R4) == self.up.owner.pool:
                self.copies.append(registers(cpu, R1, R0, R2))

        fallback = self.up.owner.s.iip_copy[0] + 0x7a
        copy, self.callback = {'C1.70': (0x102ce544, 0x102cd759),
                               'C1.62': (0x102ce190, 0x102cd3a5)}[self.r.build]
        stack.enter_context(code_hooks(self.t, {copy: observe, fallback: observe, self.t.s.event_a8: observe}))
        base = self.r.src['backing']

        def store(cpu, op, address, width, value, unused):
            self.cpu_writes.append((address, width))

        hook = cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=base, end=base + 120*SIZE - 1)
        stack.callback(cpu.hook_del, hook)
        stack.callback(self.r.dev.lib.probe_peer, None)

    def start_source(self):
        self.up.start()
        self.r.dev.lib.probe_peer(None)

    def source(self, n, base):
        u, t = self.up, self.t
        event = u.owner.issued[n-1]
        assert event['frame'] == self.r.frames[n-1][0]
        assert word(t, event['frame'] + 0x94) == event['object']
        assert event['planes'][0] == base
        copy = self.r.request['input'] + 0x18 + (n-1)%4 * 0x68
        assert self.copies[n-1] == (copy, event['object'], self.callback), self.copies
        assert t.cpu.mem_read(copy, 0x68) == t.cpu.mem_read(event['object'], 0x68)
        assert not u.owner.members(0x90)
        assert u.owner.members(0x70) == [e['object'] for e in u.owner.issued[4:]]
        assert word(t, self.r.request['input'] + 0x738 + 4*((n-1)%4)) == self.r.frames[n-1][3]
        u.tick(n)
        self.expected_c = u.card_c
        if n <= 6:
            self.saved[n] = (u.card_y, u.card_c)
        return u.card_y, digest(u.active_y)

    def deliver(self, p, n):
        result = super().deliver(p, n)
        assert self.callbacks == [frame[2] for frame in self.r.frames[:n]]
        assert self.inputs[-1]['submit']['result'] == 1
        assert result['descriptor'] == self.inputs[-1]['slot'] + 0x18
        if n > 6:
            self.expected_c = self.saved[self.order[0]][1]
        return result

    def guard(self, direction, address, size):
        if direction == 'read':
            # Only completed assignments, not a reconstruction after STOP.
            rows = [r for r in self.inputs if address in (r['y'], r['c'])]
            assert len(rows) == 1
            self.read_stamps.append((rows[0]['generation'], address, size))
        return super().guard(direction, address, size)

    def configure(self):
        # Expectations only, after the firmware has already programmed both banks.
        observed = [tuple(self.m.inputs[i:i+2]) for i in (0, 4, 8, 32, 36, 40)]
        ids = {self.pair(n): n for n in range(1, 7)}
        self.order = tuple(ids[pair] for pair in observed)
        assert sorted(self.order) == list(range(1, 7))
        y, self.expected_c = self.saved[self.order[0]]
        self.idr_y = {self.order[0]: y}
        return super().configure()


class Session:
    def __init__(self, image, tone, ref):
        self.image, self.tone, self.ref = image, tone, ref

    def prepare(self, t, b):
        return setup(t, b, self.image, self.tone)

    def connect(self, s, m, b, v):
        self.planes = Delivery(s, m, b, v, 'good')
        self.planes.reference = self.ref
        return self.planes

    def expected(self, variant):
        return self.planes.idr_y[self.planes.order[0]]


def control(build, stream, lib, case):
    model = Model(lib, frame_ns=33_366_667, boundary_sync=True, gate_command=True)
    with ExitStack() as stack:
        if case == 'closed':
            s, alarm = stack.enter_context(before_open(stream.image, build, CAPACITY, model, stream.prepare))
        else:
            s, alarm, _, _ = stack.enter_context(session(
                stream.image, build, [], LIMIT, preset=(1, 2, 0), model=model,
                prepare_card=stream.prepare, event_capacity=CAPACITY))
        s.alarm = alarm
        p = Delivery(s, model, build, 'A', case)
        p.reference = stream.ref
        r = stack.enter_context(p.r.attached())
        p.bind_source(stack)
        t = r.t
        assert t.unpack(AVC_ACTIVE, 'B') == (int(case != 'closed'),)
        with p.locks():
            for n in range(1, 5):
                r.acquire(n)
            r.batch()
            r.start()
            p.start_source()
            y, _ = p.source(1, r.dev.read(IIP + 0x2220))
            pair = p.pair(1)
            r.dev.targets = list(zip(pair, (Y_SIZE, C_SIZE)))

            def trigger():
                if case == 'missing':
                    # submit() has checked the real pending state after START IRQ.
                    assert r.initial_sets is not None and not any(r.dev.status())
                    raise ControlStop('parked')
                r.tick()

            try:
                _, payload = r.submit(1, trigger)
                assert case == 'closed' and payload is None and r.events[-1]['result'] == 0
                result = 'submit rejected'
            except ControlStop as stop:
                result = str(stop)
                assert result == {'missing': 'parked', 'held': 'no submit'}[case]
            assert counts(t, s.encoder.queue) == ([0, 0], []) and not model.frames
            if case == 'missing':
                assert not p.callbacks and not r.dev.io
            else:
                assert p.callbacks == [r.frames[0][2]]
                assert t.cpu.mem_read(pair[0], Y_SIZE) == y
                assert t.cpu.mem_read(pair[1], C_SIZE) == p.expected_c
            return result


def summarize(case, run):
    p, samples, coded = case.planes, run['file']['samples'], run['results']
    u, r, inputs = p.up, p.r, p.inputs
    assert not r.dev.denied and not u.lib.w8_hits() and not p.cpu_writes
    assert len(inputs) == len(u.generations) == len(r.observed) == len(coded) == 15
    assert len(set(row['raw'] for row in u.generations)) == 15
    assert len({row['y_sha256'] for row in inputs}) == 15
    assert len(u.owner.issued) == len(p.copies) == 16 and u.refill_checks == 3
    assert [row['object'] for row in u.owner.issued[:4]] == [a['object'] for a in u.copies]
    assert len({e['object'] for e in u.owner.issued}) == 16
    assert not any(row['previous'] or not row['fresh'] for row in inputs)
    spans = sorted((row[k], row[k]+size) for row in inputs for k, size in (('y', Y_SIZE), ('c', C_SIZE)))
    assert all(end <= start for (_, end), (start, _) in zip(spans, spans[1:]))
    assert all(not row['indexed_planes'] and not row['driver_wait'] for row in run['requests'][:5])
    assert [len(row['register_writes']) for row in run['requests'][:6]] == [0]*5 + [178]
    assert run['requests'][5]['indexed_planes'] == run['slots'][:12]
    assert [i for i, row in enumerate(coded) if row['refill']] == [3, 6, 9]
    assert [v for row in coded for v in row['refill']] == [v for _, v in run['slots'][12:]]
    assert [row['after_bank'] for row in p.refills] == [1, 0, 1]
    order = command_order(inputs, run['slots'])
    # Only now test the prediction. It was never used to supply any pixels.
    assert order[:12] == [3, 1, 2, 6, 4, 5, 9, 7, 8, 12, 10, 11]
    assert [i for i, row in enumerate(coded) if row['reads']] == [0]
    assert [e['status'] for e in run['interrupts'] if e['status'] & 0x30000] == [
        0x11080, 0x21080, 0x11080, 0x21080, 0x11080]
    assert [row['poc'] for row in coded] == list(range(0, 30, 2))
    presentation = sorted(range(15), key=lambda i: samples[i]['pts'])
    assert [order[i] for i in presentation] == list(range(1, 16))
    first = order[0]
    verify_reads(inputs[first-1], coded[0]['reads'], p.read_stamps, p.cpu_writes)
    y, c = p.saved[first]
    assert run['file']['decoded_sha256'] == digest(y + planar_chroma(c))
    for pos, n in enumerate(order):
        submit, arm = inputs[n-1], run['requests'][n-1]
        assert arm['planes'] == (submit['y'], submit['c']) and arm['ordinal'] == n
        assert arm['descriptor'] == submit['submit']['args'][0]
        submit.update(raw_w8=u.generations[n-1], acquire=u.owner.issued[n-1],
                      copy=p.copies[n-1], node77=p.callbacks[n-1], descriptor=arm['descriptor'],
                      coded=pos+1, poc=coded[pos]['poc'], reads=coded[pos]['reads'],
                      pts=samples[pos]['pts'], dts=samples[pos]['dts'])
    return dict(settings=r.src['settings'], profile=r.src['tone'], calibration=u.config,
                mipu=u.copies, mipu_job=u.job, iip=r.request, ports=r.ports,
                refills=p.refills, pending70=u.owner.members(0x70), assignments=inputs,
                stamps=p.read_stamps, cpu_writes=p.cpu_writes, order=order, mmio=run['slots'],
                submission_stores=[len(a['register_writes']) for a in run['requests']],
                first_program=run['requests'][5]['register_writes'],
                samples=coded, interrupts=run['interrupts'], movie=run['file'],
                grey=sweep(p.saved[1][0]), idr_grey=sweep(y))


def compare(arms):
    require(set(arms) == {'off', 'log', 'hlg'}, 'incomplete triplet')
    for key in ('order', 'mmio', 'first_program'):
        require(arms['off'][key] == arms['log'][key] == arms['hlg'][key], 'different commands')
    hashes = [arms[name]['calibration']['hashes'] for name in ('off', 'log', 'hlg')]
    # HLG also changes both Y2C gains; they scale Cb/Cr, not luma.
    require(all(set(h) == {hex(k) for k, _ in WINDOWS} for h in hashes), 'incomplete window set')
    changed = {hex(k) for k in (*RGB, *Y_GAINS[2:])}
    require({k for k in hashes[0] if hashes[1][k] != hashes[2][k]} == changed,
            'unexpected profile delta outside RGB + Y2C or missing delta')
    require(len({h[hex(RGB[0])] for h in hashes}) == 3, 'missing profile difference')
    require(all(len(a['assignments']) == 15 for a in arms.values()), 'short run')
    for n, rows in enumerate(zip(*(a['assignments'] for a in arms.values())), 1):
        require(all(r['generation'] == r['raw_w8']['n'] == n for r in rows), 'episode mismatch')
        require(len({r['raw_w8']['raw'] for r in rows}) == 1, 'different FE input')
        require(len({r['raw_w8']['surfaces'][0]['c'] for r in rows}) == 3, 'missing W8 C contrast')
        for key in ('source_sha256', 'y_sha256', 'c_sha256'):
            require(len({r[key] for r in rows}) == 3, 'missing pixel contrast')
        require(len({(r['y'], r['c']) for r in rows}) == 1, 'different destination')
    require(len({a['movie']['decoded_sha256'] for a in arms.values()}) == 3, 'decoded collision')


def experiment(build, image, prefix, out):
    arms, controls = {}, {}
    with library(MODEL/'expeed6_h264.c') as lib:
        for tone in ('off', 'log', 'hlg'):
            name = 'nlog' if tone == 'log' else tone
            with (Path(str(prefix) + name) / 'develop-55.bin').open('rb') as f:
                ref = f.read(0x6000)
            require(digest(ref) == HEADERS[build][tone], 'wrong FE55 header')
            case = Session(image, tone, ref)
            if tone == 'log':
                for negative in ('missing', 'held', 'closed'):
                    controls[negative] = control(build, case, lib, negative)
                    print(negative, controls[negative], flush=True)
            run = execute(image, build, lib, 'A', out / f'{build}-{name}-conditional-IDR.MOV',
                          producer=case, fhd30=True, target=case.expected, event_capacity=CAPACITY)
            report = arms[tone] = summarize(case, run)
            print(build, name, report['grey'], report['movie']['sha256'], flush=True)
    compare(arms)
    reference = [round(nlog_code(0.18 * 2**k)/4) for k in range(-5, 5)]
    report = dict(build=build, master=digest(image), arms=arms, controls=controls,
                  reference_ev_minus5_to_plus4=reference)
    with (out / 'delivery.json').open('x') as f:
        json.dump(report, f, indent=2)
    print(build, 'PASS conditional delivery only; 1 DMA pair, 14 skips per arm; Nikon reference', reference)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=HEADERS)
    parser.add_argument('master', type=Path)
    parser.add_argument('live_prefix', type=Path, help='prefix before off/nlog/hlg directories')
    parser.add_argument('--out', type=Path, help='new private directory for reports and diagnostic MOVs')
    args = parser.parse_args()
    require(__debug__, 'do not disable assertions')
    image = load_master(args.master, args.build)
    if args.out:
        args.out.mkdir(mode=0o700)
        experiment(args.build, image, args.live_prefix, args.out)
    else:
        with TemporaryDirectory() as folder:
            experiment(args.build, image, args.live_prefix, Path(folder))
