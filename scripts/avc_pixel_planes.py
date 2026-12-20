"""FHD descriptor generations and a bounded observer of actual model DMA."""

from hashlib import sha256
import struct

from avc_output_source import SITES, _nal_records

PITCH, HEIGHT, STORED = 1920, 1080, 1088
Y_SIZE = PITCH * HEIGHT
C_SIZE = Y_SIZE // 2
CHROMA = b'\x80' * C_SIZE
GOP = 60
BANK_WINDOW = 0x400000  # mapped aperture, not a change to the stock buffer sizes
POISON = b'\xed'


def digest(data):
    return sha256(data).hexdigest()


def planar_chroma(nv12):
    if len(nv12) != C_SIZE:
        raise ValueError('expected one 1920x540 interleaved chroma plane')
    if nv12 is CHROMA:
        return CHROMA
    return nv12[::2] + nv12[1::2]


def pcm_chroma(nv12, row, column):
    # I_PCM writes 8x8 Cb then 8x8 Cr; replicate the last active line.
    if nv12 is CHROMA:
        return bytes([128]) * 128
    start = column * 16
    pairs = b''.join(nv12[pos:pos+16] for pos in
                     (min(row*8+i, HEIGHT//2-1)*PITCH+start for i in range(8)))
    return pairs[::2] + pairs[1::2]


def check_slice(nal, index, y, chroma=CHROMA):
    """Parse just the pinned SPS/PPS's slice syntax, not arbitrary AVC."""
    idr_id, frame = divmod(index, GOP)
    assert nal[0] == (0x01 if frame else 0x65)
    rbsp = nal[1:].replace(b'\x00\x00\x03', b'\x00\x00')
    header = ''.join(f'{v:08b}' for v in rbsp[:12])
    pos = 0

    def bits(n):
        nonlocal pos
        pos += n
        assert pos <= len(header)
        return int(header[pos - n:pos], 2) if n else 0

    def ue():
        n = 0
        while not bits(1):
            n += 1
        return (1 << n) - 1 + bits(n)

    assert (ue(), ue(), ue(), bits(4)) == (0, 5 if frame else 7, 0, int(bool(frame)))
    if not frame:
        assert ue() == idr_id  # idr_pic_id
    poc = bits(8)
    assert poc == 2 * frame, 'unexpected picture order count'
    assert (bits(2), ue(), ue()) == (0, 0, 1)
    if frame:
        assert ue() == 120 * 68, 'not an all-skip P slice'
        assert bits(1) == 1
        assert bits(-pos % 8) == 0 and pos == len(rbsp) * 8, 'invalid slice tail'
        return poc

    assert ue() == 25 and bits(-pos % 8) == 0  # first I_PCM macroblock
    cursor = pos // 8
    assert len(chroma) == C_SIZE
    for block in range(120 * 68):
        if block:
            assert rbsp[cursor:cursor + 2] == b'\x0d\x00'  # ue(25) then zero alignment
            cursor += 2
        row, column = divmod(block, 120)
        for line in range(16):
            start = min(row * 16 + line, HEIGHT - 1) * PITCH + column * 16
            assert rbsp[cursor:cursor + 16] == y[start:start + 16]
            cursor += 16
        assert rbsp[cursor:cursor + 128] == pcm_chroma(chroma, row, column)
        cursor += 128
    assert rbsp[cursor:] == b'\x80'
    return poc


def addresses(ordinal):
    assert 1 <= ordinal <= 2 * GOP
    base = 0x60000000 + (ordinal - 1) * 0x400000
    return base, base + PITCH * STORED


def luma(variant):
    """Change only the active 640 x 360 central rectangle of a marked plane."""
    assert variant in ('A', 'B')
    glyph = {'A': (14, 17, 17, 31, 17, 17, 17), 'B': (30, 17, 17, 30, 17, 17, 30)}[variant]
    ramp = bytes(range(32, 224)) * 11
    rows = []
    for y in range(HEIGHT):
        # A sloping ramp, row marks and an asymmetric border expose stride/crop errors.
        start = (y * 5) % 192
        row = bytearray(ramp[start:start + PITCH])
        row[:32] = bytes([16 + (y % 220)]) * 32
        row[-16:] = bytes([235 - (y % 220)]) * 16
        if 360 <= y < 720:
            lo, hi = (24, 224) if variant == 'A' else (224, 24)
            row[640:1280] = bytes([lo]) * 640
            if 400 <= y < 680:
                bits = glyph[(y - 400) // 40]
                for i in range(5):
                    if bits & (16 >> i):
                        row[860 + 40 * i:900 + 40 * i] = bytes([hi]) * 40
        rows.append(row)
    return b''.join(rows)


class Planes:
    expected_c = CHROMA  # constant within a guest, opt-in non-neutral chart
    gop = GOP
    order = (1, 2, 3, 4, 5, 6)

    pair = staticmethod(addresses)

    def __init__(self, trace, model, build, variant):
        assert variant in ('A', 'B', 'AB', 'AA')
        self.t, self.m = trace, model
        self.y = luma(variant[0])
        self.count = len(variant) * self.gop
        self.window = len(variant) * BANK_WINDOW
        self.idr_y = {self.order[0]: self.y}
        if self.count > GOP:
            self.idr_y[GOP + 1] = self.y if variant == 'AA' else luma('B')
        self.stream = SITES[build].result_ring - 0x30
        self.units, self.records, self.inputs = [], [], []
        self.bank = self.ring = None
        model.guard = self.guard

    def deliver(self, p, ordinal):
        from movie_mode2_work import SLOT
        return p.request(ordinal, *self.supply(ordinal), descriptor=SLOT + 0x18 if ordinal == 1 else None)

    def supply(self, ordinal):
        assert ordinal == len(self.inputs) + 1 and ordinal <= self.count
        ya, ca = self.pair(ordinal)
        cpu = self.t.cpu
        # The driver is given a descriptor, never a preprogrammed MMIO index.
        y = self.idr_y.get(ordinal)
        if y is None:
            y = bytes([16 + (3 * ordinal) % 220]) * Y_SIZE  # distinct flat decoys
        cpu.mem_map(ya, 0x300000)
        cpu.mem_write(ya, y + POISON * (ca - ya - Y_SIZE))
        cpu.mem_write(ca, CHROMA + POISON * (PITCH * (STORED - HEIGHT) // 2))
        self.inputs.append(dict(generation=ordinal, y=ya, c=ca, y_sha256=digest(y)))
        return ya, ca

    def configure(self):
        r, t = self.m.reg, self.t
        bank, cap, other, cap2, limit = t.unpack(self.stream, '5I')
        assert (r(0x490), r(0x494), r(0x498), r(0x49c)) == (bank, cap, other, cap2)
        assert bank == 0x80000000 and bank + cap == other and other + cap2 == 0x8c000000
        assert (r(0x470) or bank) == bank and self.window <= min(limit, cap)
        assert r(0x474) == 0  # pin does not fall back to +498 for bank 1
        assert r(0x480) == 0x40000000 | PITCH and r(0xe10) & 0xfff == self.gop
        self.bank, self.ring = bank, r(0x4b0)
        self.limit, self.ring_size = limit, r(0x4c4)
        assert self.ring_size == r(0x4c8) == 0x4000
        assert 0x90000000 <= self.ring and self.ring + self.ring_size == r(0x4b4)
        assert r(0x4b4) + r(0x4c8) <= 0x923a0800
        for start, n in ((bank, self.window), (self.ring, self.ring_size)):
            t.cpu.mem_map(start, n)
            t.cpu.mem_write(start, POISON * n)
        order = self.order
        for index, generation in zip((0, 4, 8, 32, 36, 40), order):
            assert tuple(self.m.inputs[index:index + 2]) == self.pair(generation)
        return dict(bank=bank, capacity=cap, guest_498=other, capacity2=cap2, model_474=r(0x474), raw_limit=limit,
                    ring=self.ring, ring_size=self.ring_size, ring2=r(0x4b4), ring_size2=r(0x4c8),
                    pitch_register=r(0x480), gop_register=r(0xe10), order=order)

    def guard(self, direction, address, size):
        assert size > 0
        if direction == 'read':
            generation = len(self.units) + self.order[0]
            assert generation in self.idr_y
            ya, ca = self.pair(generation)
            assert (address, size) in ((ya, Y_SIZE), (ca, C_SIZE))
        else:
            assert direction == 'write' and self.bank is not None
            assert (self.bank <= address < address + size <= self.bank + self.window or
                    self.ring <= address < address + size <= self.ring + self.ring_size)

    def encode(self):
        m, t = self.m, self.t
        k = len(self.units)
        assert m.armed and not m.irq and m.frames == k < self.count and not m.status
        generation = k + self.order[0]
        y = self.idr_y.get(generation) if k % self.gop == 0 else None
        expected = []
        if y is not None:
            # The pinned core chooses the pair by absolute frame, not GOP-local POC.
            slot = 32 * (m.frames // 3 & 1) + 4 * (m.frames % 3)
            pair = tuple(m.inputs[slot:slot + 2])
            ya, ca = self.pair(generation)
            assert k < len(self.inputs) and pair == (ya, ca), (k, slot, pair, (ya, ca))
            expected = [('read', ya, y), ('read', ca, self.expected_c)]
        start, at, rec = len(m.events), self.bank + m.bank_off, self.ring + m.ring_off
        m.fire()
        status = 0x1080 | ((0x20000 if k // 3 % 2 else 0x10000) if k % 3 == 2 else 0)
        assert m.frames == k + 1 and m.irq and m.status == status
        assert m.bank_b == m.ring_b == 0
        length = self.bank + m.bank_off - at
        assert 0 < length <= self.limit
        data = bytes(t.cpu.mem_read(at, length))
        descriptors = _nal_records(data, at)
        assert [v[0] for v in descriptors] == ([9, 1] if y is None else [9, 7, 8, 5])
        assert len(descriptors) == m.reg(0xea4)
        assert rec + 8 * len(descriptors) == self.ring + m.ring_off
        dma = [v for v in m.events[start:] if v['kind'] == 'dma']
        expected.append(('write', at, data))
        for i, (kind, size, ptr) in enumerate(descriptors):
            raw = struct.pack('<II', ptr, (kind << 27) | size)
            assert bytes(t.cpu.mem_read(rec + 8 * i, 8)) == raw
            expected.append(('write', rec + 8 * i, raw))
        assert [(v['direction'], v['address'], v['size'], v['sha256']) for v in dma] == [
            (op, addr, len(payload), digest(payload)) for op, addr, payload in expected]
        poc = check_slice(data[descriptors[-1][2] - at + 4:], k, y, self.expected_c)
        self.units.append(data)
        self.records.append(descriptors)
        row = dict(index=k, poc=poc, status=status, generation=None if y is None else generation,
                   size=length, bank=at, ring=rec, nals=descriptors, sha256=digest(data),
                   reads=[v for v in dma if v['direction'] == 'read'])
        if self.count > GOP and y is not None:
            row.update(idr_pic_id=k // GOP, input_pair=(slot, slot + 1))
        return row

    def check_tail(self):
        m, cpu = self.m, self.t.cpu
        assert len(self.units) == self.count
        assert m.bank_off == sum(map(len, self.units))
        assert m.ring_off == (2 * self.count + 2 * len(self.idr_y)) * 8
        for addr, used, size in ((self.bank, m.bank_off, self.window),
                                 (self.ring, m.ring_off, self.ring_size)):
            assert bytes(cpu.mem_read(addr + used, size - used)) == POISON * (size - used)
        for generation, y in self.idr_y.items():
            ya, ca = self.pair(generation)
            assert bytes(cpu.mem_read(ya, ca - ya)) == y + POISON * (ca - ya - Y_SIZE)
            assert bytes(cpu.mem_read(ca, C_SIZE)) == self.expected_c
            assert bytes(cpu.mem_read(ca + C_SIZE, 4 * PITCH)) == POISON * (4 * PITCH)
        return dict(bank_bytes=m.bank_off, ring_bytes=m.ring_off, checked_through=self.window)
