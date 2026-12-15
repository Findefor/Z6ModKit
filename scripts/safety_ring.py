"""Observe the eight-row LV model and W3 reuse without changing guest state."""

from hashlib import sha256
import json
from types import SimpleNamespace

import numpy as np

from avc_producer_config import REFILL, descriptor
from avc_producer_stream import C_OFFSET, frame_addresses
from avc_w8_graph import WORK_BASE
from avc_w8_lane import BIT, surface
from avc_w8_mipu import FILL, H, PITCH, RH, RW, STRIDE, W, pack12, packed
from check_safety_frame_chain import TRACE as PREFIX, encode
from check_w8_admission import Boundary, NODES
from movie_iip_model import IIP
from safety_frame_chain import Image
from trace_mipu_wait import R0, R1, R4, R5, code_hooks, registers, word

# Last LV tick, counting the unchanged T1/T2 of the admission reference.
ZERO = ('zero_late', 'zero_new', 'zero_early')
ENDS = {'C1.70': dict(late=16, late_new=16, defer=12, fixed=64, early=64, twin=33, freeze=52,
                      **dict.fromkeys(ZERO, 9)),
        'C1.62': dict(late=16, fixed=36, early=36, freeze=52)}
COMPARE = {'C1.70': 0x10264d22, 'C1.62': 0x10264be6}
CHANNELS = (3, 4, 5, 6)


def digest(data):
    return sha256(data).hexdigest()


def source(tick, twin=False):
    """Equal Bayer sites, a seven-bit slate and a spatially varying body."""
    tag = 3 if twin else tick
    y, x = np.ogrid[:RH//2, :RW//2]
    cells = (x*5 + y*3 + tag*17) % 161 + 40
    for bit in range(7):
        pair = (220, 32) if tag & (1 << bit) else (32, 220)
        start = 2+bit*32
        cells[2:18, start:start+16], cells[2:18, start+16:start+32] = pair
    # Keep even the duplicate-payload control distinct outside the active crop.
    cells[0, 0] = tick
    return (cells * 64).astype('<u2').repeat(2, 0).repeat(2, 1)


def decode(y_plane):
    """Read the actual slate without using the FE metadata or generated hash."""
    pairs = [(y_plane[64*i+16], y_plane[64*i+48]) for i in range(7)]
    if any(abs(a-b) <= 12 for a, b in pairs):
        return None
    return sum((a > b) << i for i, (a, b) in enumerate(pairs))


def check_sensor(s, tick, fresh, stamp, pending):
    """Offer one host image. Predict RAW, measure W8 and predict W3."""
    offer = source(tick, stamp == 3 and tick != 3)
    s.raw[:] = offer
    half = fresh and tick % 2 == 1
    assert s.crop == (4, 4)
    s.io.clear()
    prior = s.lib.w8_read(0x24)
    assert prior == (0x1000 if pending else 0)
    assert s.lib.w8_fire(0, 0.5 if half else 1) == 1
    if s.error:
        raise s.error
    assert s.lib.w8_read(0x24) == 0x1000
    traffic = []
    if fresh:
        raw = (offer+1008)//2 if half else offer
        expected = pack12(raw)
        traffic.extend(('W', addr, RH*PITCH) for addr in s.raw_addresses)
        traffic.extend(('R', s.raw_addresses[0]+(i+4)*PITCH, PITCH) for i in range(H))
        for luma, chroma in s.pairs:
            for i in range(H):
                traffic.append(('W', luma+i*STRIDE, W))
                if i < H//2:
                    traffic.append(('W', chroma+i*STRIDE, W))
    else:
        expected = pack12(source(stamp)) if stamp else packed('A')
    assert s.io == traffic, (tick, len(s.io), len(traffic))
    assert all(s.t.cpu.mem_read(a, len(expected)) == expected for a in s.raw_addresses)
    pictures = []
    for pair in s.pairs:
        active = []
        for base, nr in zip(pair, (H, H//2)):
            plane = np.frombuffer(s.t.cpu.mem_read(base, STRIDE*nr), np.uint8).reshape(nr, STRIDE)
            assert plane[:, W:].tobytes() == FILL*((STRIDE-W)*nr)
            active.append(plane[:1080 if nr == H else 540, :1920].tobytes())
        pictures.append(tuple(active))
    assert pictures[0] == pictures[1]
    if stamp:
        assert decode(pictures[0][0]) == stamp
    return digest(offer.tobytes()), pictures[0]


def hashes(planes):
    return [digest(data) for data in planes]


def card_y(t, card):
    d = descriptor(t, card)
    base = d['planes'][0]
    assert d == dict(tag=2, format=0, pitch=(1920, 1920), storage=(1920, 1088),
                     active=(1920, 1080), crop=(0, 0), planes=(base, base+C_OFFSET)), d
    return base


def read_card(t, base):
    return tuple(surface(t, a, 1920, 1920, n)
                 for a, n in ((base, 1080), (base+C_OFFSET, 540)))


def check_transfers(r, bank, activity):
    """Account for each channel by actual addresses, not probe status or IRQ."""
    writes = [(a, n) for op, a, n in activity if op == 'write']
    reads = [(a, n) for op, a, n in activity if op == 'read' and
             not 0xc2bb0000 <= a < a+n <= 0xc2bc0000]
    expected_w, expected_r, counts = [], [], []
    destinations = {a for a, _ in writes}
    for ch in CHANNELS:
        width, h = r.win[ch]['extent']
        if bank[ch] not in destinations:
            counts.append(0)
            continue
        assert bank[8] in [p[0] for p in r.sensor.pairs]
        for offset, rows in zip(r.win[ch]['planes'], (h, h//2)):
            expected_w.extend((bank[ch]+offset+y*width, width) for y in range(rows))
        # W5/W6 scale the full input down; W3/W4 use the narrower crop.
        sw, sh = (W, H) if ch in (5, 6) else (1920, 1080)
        for src, nr in ((0, sh), (STRIDE*H, sh//2)):
            expected_r.extend((bank[8]+src+y*STRIDE, sw) for y in range(nr))
        counts.append(h+h//2)
    assert sorted(writes) == sorted(expected_w)
    assert sorted(reads) == sorted(expected_r)
    return counts


def replay_writes(base, before, writes):
    """Replay exact byte spans in bus order, without touching the guest."""
    result = []
    for address, prior in zip((base, base+C_OFFSET), before):
        data = bytearray(prior)
        for start, payload in writes:
            lo, hi = max(start, address), min(start+len(payload), address+len(data))
            if lo < hi:
                data[lo-address:hi-address] = payload[lo-start:hi-start]
        result.append(bytes(data))
    return tuple(result)


def spans(win, bank, channels):
    for ch in channels:
        w, h = win[ch]['extent']
        if bank[ch]:
            for delta, rows in zip(win[ch]['planes'], (h, h//2)):
                start = bank[ch]+delta
                yield start, start+w*rows, w


def differences(actual, intended):
    return [int(np.count_nonzero(np.frombuffer(x, np.uint8) != np.frombuffer(y, np.uint8)))
            for x, y in zip(actual, intended)]


class Ring(Image):
    last_factory = 79

    def inspect(self, variant):
        self.schedule4 = variant
        self.shadow = {}
        self.readback = {}
        self.bodies = set()
        self.offered = set()
        self.lv_log = []
        self.proofs = sha256()
        self.w3_cards = []
        self.zero_arm = variant in ZERO
        return super().inspect('current' if self.zero_arm else 'shift')

    def make(self, m):
        size = len(NODES)*0x100
        tcbs = bytes(self.t.cpu.mem_read(WORK_BASE+0x200, size))
        self.extra_factory = True
        self.more(m, m)
        self.extra_factory = False
        assert bytes(self.t.cpu.mem_read(WORK_BASE+0x200, size)) == tcbs

    def map_outputs(self, programmed):
        # Called by Image.turn before the model runs. Mapping never seeds pixels.
        super().map_outputs(programmed)
        self.bank_row = programmed
        nearby = {programmed[3]} if programmed[3] else set()
        for start, end, _ in spans(self.win, programmed, CHANNELS[1:]):
            nearby.update(base for base in self.shadow
                          if start < base+C_OFFSET+1920*540 and end > base)
        self.previous = {a: read_card(self.t, a) for a in nearby}
        for addr, picture in self.previous.items():
            if addr in self.readback:
                assert hashes(picture) == self.readback[addr]

    def observe_writes(self, slot, row):
        # Device._write already validates bounds and IRQ level. Tee just its
        # outgoing bytes, preserving every transaction in the real address space.
        d, cpu = self.dev, self.t.cpu
        original = d.trace
        writes = []

        def capture(addr, payload):
            writes.append((addr, payload))
            cpu.mem_write(addr, payload)

        d.trace = SimpleNamespace(cpu=SimpleNamespace(mem_read=cpu.mem_read, mem_write=capture))
        try:
            super().turn(slot, row)
        finally:
            d.trace = original
        return writes

    def audit(self, writes, counts, crop, stamp):
        bank = self.bank_row
        dest = bank[3]
        own = {(a, w) for lo, hi, w in spans(self.win, bank, (3,)) for a in range(lo, hi, w)}
        isolated = [(a, v) for a, v in writes if (a, len(v)) in own]
        assert len(isolated) == counts[0]
        if isolated:
            # An independent, disjoint W3-only view must match both W8 planes.
            assert len(own) == len(isolated)
            assert replay_writes(dest, self.previous[dest], isolated) == crop
            if stamp:
                assert decode(crop[0]) == stamp
            self.shadow[dest] = (stamp, crop)
        elif dest:
            assert self.shadow[dest] == (stamp, crop)
        effects = []
        changed = None
        for base, before in sorted(self.previous.items()):
            actual = read_card(self.t, base)
            assert actual == replay_writes(base, before, writes)
            self.readback[base] = hashes(actual)
            intended = self.shadow[base][1]
            if base == dest:
                changed = before != actual
            no_foreign = intended if base == dest and isolated else before
            if actual != no_foreign:
                # Check that W6 alone accounts for the complete deviation.
                w6 = [(a, v) for a, v in writes if any(
                    lo <= a < hi and len(v) == w for lo, hi, w in spans(self.win, bank, (6,)))]
                assert replay_writes(base, no_foreign, w6) == actual
                effects.append([base, bank[6], *differences(actual, intended)])
        return changed, effects

    def turn(self, slot, row):
        t, d, s = self.t, self.dev, self.sensor
        tick = self.lv+1
        assert slot == ('waiting' if self.zero_arm else 'after_store')
        assert row['n'] == tick+10+int(self.zero_arm)
        new = self.schedule4 not in ('late', 'fixed', 'zero_late')
        stamp = tick if new else 0
        if self.schedule4 == 'twin' and tick == 33:
            stamp = 3
        if self.schedule4 == 'freeze' and tick > 10:
            new, stamp = False, 10
        if tick == 3:
            for base, live in zip((r[3] for r in self.rows[:2]), self.live):
                picture = read_card(t, base)
                assert hashes(picture) == live['crop']
                self.shadow[base] = (0, picture)
                self.readback[base] = hashes(picture)
            self.last_crop = picture
        for record in self.ledger[4+len(self.w3_cards):]:
            assert record['n'] == 12+len(self.w3_cards)
            self.w3_cards.append([record['card'], card_y(t, record['card'])])
        offered, crop = check_sensor(s, tick, new, stamp, tick == 3 and not self.zero_arm)
        if not new:
            assert crop == self.last_crop
        self.last_crop = crop
        offset = len(d.io)
        assert offered not in self.offered
        self.offered.add(offered)
        if new and stamp == tick:
            body = digest(crop[0][32*1920:])
            assert body not in self.bodies
            self.bodies.add(body)
        writes = self.observe_writes(slot, row)
        assert [(a, len(v)) for a, v in writes] == [(a, n) for op, a, n in d.io[offset:] if op == 'write']
        bank = self.bank_row
        counts = check_transfers(self, bank, d.io[offset:])
        lv, = row['lv']
        assert lv[6] == sum(counts)
        assert lv[7] == sum(counts[:2])+1695*sum(bool(c) for c in counts[2:])
        assert not any(self.avc.inputs)
        # Last traced path is diagnostic only. Transactions and full bytes decide.
        code = d.lib.probe_output_result(5)
        dest = bank[3]
        old = self.shadow[dest][0] if dest in self.shadow else None
        changed, effects = self.audit(writes, counts, crop, stamp)
        alias = tag = None
        if dest:
            tag = self.shadow[dest][0]
            if not counts[0]:
                assert old is not None and tag == old
            matches = [12+i for i, (_, addr) in enumerate(self.w3_cards) if addr == dest]
            if len(matches) > 1:
                old_n, new_n = matches[-2:]
                prior = self.sample(old_n)
                alias = [old_n, prior['owner'], prior['card'] == self.w3_cards[new_n-12][0]]
        else:
            assert not any(bank[ch] for ch in (*CHANNELS, 8))
        self.proofs.update(bytes.fromhex(offered))
        self.proofs.update(bytes.fromhex(''.join(hashes(crop))))
        self.proofs.update(bytes.fromhex(''.join(self.readback[dest])) if dest else bytes(64))
        self.lv_log.append([tick, bank[8], dest, lv[8], len(s.io), lv[4], lv[5], code, counts,
                            old, tag, changed, alias, effects])
        del d.io[offset:]

    def watch_ring(self, cpu, pc, width, unused):
        t, n = self.t, self.subject
        start, _, reform, publish = REFILL[self.build]
        if pc == start:
            assert cpu.reg_read(R5) == self.cell0+0x64
            self.refill.append(word(t, self.cell0+0x74))
        elif pc == COMPARE[self.build]:
            self.refill.extend(registers(cpu, R0, R4))
        elif pc == start+16:
            self.refill.append(cpu.reg_read(R0))
        elif pc in (reform, publish):
            if cpu.reg_read(R0) == 9:
                self.job9_calls.append([pc, cpu.reg_read(R1)])
        elif pc == t.s.event_a8+18:
            f = frame_addresses(n)[0]
            assert self.stage == 'node5.2' and registers(cpu, R4, R1) == (f, 0)
            card = word(t, f+0xa8)
            base = card_y(t, card)
            assert [card, base] == self.w3_cards[n-12]
            # Non-invasive host sample at the guest gate, not a guest pixel read.
            tag = None
            if base in self.shadow:
                stamp, expected = self.shadow[base]
                actual = read_card(t, base)
                assert hashes(actual) == self.readback[base]
                tag = [stamp, actual == expected, decode(actual[0]) if stamp else 0]
            self.gate_sample.append(tag)
        else:
            raise AssertionError(('unexpected AVC submit', n, pc))

    def walk(self, n, turns):
        t = self.t
        start, _, reform, publish = REFILL[self.build]
        points = (start, COMPARE[self.build], start+16, reform, publish, t.s.event_a8+18, t.s.submit)
        prefix = json.loads(PREFIX.read_text())[self.build]['cases'][self.scenario]['turns']
        assert n == 14
        first = 13
        if self.zero_arm:
            # F13 consumes T2, with no post-store turn.
            row, = turns
            with code_hooks(t, {self.wait.parked: self.guard}):
                self.terminal(13, row)
            self.snapshot_row(row)
            assert encode(row) == prefix[0]
            first = 14
        with code_hooks(t, {self.wait.parked: self.guard, **dict.fromkeys(points, self.watch_ring)}):
            last = first + ENDS[self.build][self.schedule4] - 3  # first is T3
            for n in range(first, last+1):
                self.refill, self.job9_calls, self.gate_sample = [], [], []
                off = len(self.mmio)
                if n == 13:
                    row, = turns
                else:
                    if self.schedule4 in ('late', 'late_new', 'zero_late', 'zero_new'):
                        if n >= 18:
                            self.supply(n)
                    elif self.schedule4 != 'defer' or n != 14:
                        if self.schedule4 == 'defer' and n == 15:
                            self.make(19)
                        self.make(n+5)
                    self.before[n] = self.sample(n)
                    result = self.exchange(n, self.send_frame(n))
                    assert result['builder'] == 1 and not result['incoming'] and not result['outgoing']
                    row = dict(n=n)
                    self.image_wait(n, row)
                self.terminal(n, row)
                self.snapshot_row(row)
                assert row['returned'] == 1 and row['output'] & BIT and not row['terminal_skip']
                assert row['parked'] is (self.zero_arm or n == 13) and len(self.lv_log) == n-first+1
                assert not row['lane_skip'] and bool(row['bits'] & BIT) != self.zero_arm
                assert row['final_count'] == int(not self.zero_arm) and row['lane4'][-1] == 0
                assert row['mipu'] == self.lv_log[-1][3] and len(self.gate_sample) == 1
                if self.schedule4 in ('late', 'zero_late') and n <= 22:
                    assert encode(row) == prefix[n-13]
                # Job 8 independently fills W1/W2. Count only the W3..W8 region.
                stores = [(o, v) for _, o, v in self.mmio[off:]
                          if 0x2200 <= o < 0x2400 and o%64 >= 12]
                published = []
                if self.job9_calls:
                    bank = self.job9_calls[0][1]
                    assert self.job9_calls == [[reform, bank], [publish, bank]]
                    for i in range(4):
                        lo = 0x2200+64*(bank*4+i)
                        for ch in (*CHANNELS, 8):
                            a = lo+4*ch
                            assert (a, self.dev.read(IIP+a)) in stores
                        published.append(self.dev.read(IIP+lo+12))
                assert len(stores) == 5*len(published), stores
                self.lv_log[-1].extend([self.refill, published, row['owners'], self.gate_sample[0],
                                        [row['lane4'][-1], row['final_count']]])
        assert not self.data and not any(self.avc.inputs) and not any(self.dev.status())
        raise Boundary(dict(turns=self.lv_log, cards=self.w3_cards, proof=self.proofs.hexdigest()))
