"""FHD descriptor generations and a bounded observer of actual model DMA."""

from hashlib import sha256
import struct

from avc_output_source import SITES, _nal_records

PITCH, HEIGHT, STORED = 1920, 1080, 1088
Y_SIZE = PITCH * HEIGHT
C_SIZE = Y_SIZE // 2
CHROMA = b'\x80' * C_SIZE
BANK_WINDOW = 0x400000  # mapped aperture, not a change to the stock buffer sizes
POISON = b'\xed'


def digest(data):
    return sha256(data).hexdigest()


def check_slice(nal, index, y):
    """Parse just the pinned SPS/PPS's slice syntax, not arbitrary AVC."""
    assert nal[0] == (0x01 if index else 0x65)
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

    assert (ue(), ue(), ue(), bits(4)) == (0, 5 if index else 7, 0, int(bool(index)))
    if not index:
        assert ue() == 0  # idr_pic_id
    poc = bits(8)
    assert poc == 2 * index
    assert (bits(2), ue(), ue()) == (0, 0, 1)
    if index:
        assert ue() == 120 * 68 and bits(1) == 1
        assert bits(-pos % 8) == 0 and pos == len(rbsp) * 8
        return poc

    assert ue() == 25 and bits(-pos % 8) == 0  # first I_PCM macroblock
    cursor = pos // 8
    neutral = bytes([128]) * 128
    for block in range(120 * 68):
        if block:
            assert rbsp[cursor:cursor + 2] == b'\x0d\x00'  # ue(25) then zero alignment
            cursor += 2
        row, column = divmod(block, 120)
        for line in range(16):
            start = min(row * 16 + line, HEIGHT - 1) * PITCH + column * 16
            assert rbsp[cursor:cursor + 16] == y[start:start + 16]
            cursor += 16
        assert rbsp[cursor:cursor + 128] == neutral
        cursor += 128
    assert rbsp[cursor:] == b'\x80'
    return poc


def addresses(ordinal):
    assert 1 <= ordinal <= 64
    base = 0x60000000 + (ordinal - 1) * 0x400000
    return base, base + PITCH * STORED


def luma(variant):
    """Change only the active 640 x 360 central rectangle, on generation 1."""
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
    def __init__(self, trace, model, build, variant):
        self.t, self.m = trace, model
        self.y = luma(variant)
        self.stream = SITES[build].result_ring - 0x30
        self.units, self.records, self.inputs = [], [], []
        self.bank = self.ring = None
        model.guard = self.guard

    def supply(self, ordinal):
        ya, ca = addresses(ordinal)
        cpu = self.t.cpu
        # The driver is given a descriptor, never a preprogrammed MMIO index.
        y = self.y if ordinal == 1 else bytes([16 + 3 * ordinal]) * Y_SIZE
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
        assert (r(0x470) or bank) == bank and BANK_WINDOW <= min(limit, cap)
        assert r(0x474) == 0  # pin does not fall back to +498 for bank 1
        assert r(0x480) == 0x40000000 | PITCH and r(0xe10) & 0xfff == 60
        self.bank, self.ring = bank, r(0x4b0)
        self.limit, self.ring_size = limit, r(0x4c4)
        assert self.ring_size == r(0x4c8) == 0x4000
        assert 0x90000000 <= self.ring and self.ring + self.ring_size == r(0x4b4)
        assert r(0x4b4) + r(0x4c8) <= 0x923a0800
        for start, n in ((bank, BANK_WINDOW), (self.ring, self.ring_size)):
            t.cpu.mem_map(start, n)
            t.cpu.mem_write(start, POISON * n)
        order = (1, 2, 3, 4, 5, 6)
        for index, generation in zip((0, 4, 8, 32, 36, 40), order):
            assert tuple(self.m.inputs[index:index + 2]) == addresses(generation)
        return dict(bank=bank, capacity=cap, guest_498=other, capacity2=cap2, model_474=r(0x474), raw_limit=limit,
                    ring=self.ring, ring_size=self.ring_size, ring2=r(0x4b4), ring_size2=r(0x4c8),
                    pitch_register=r(0x480), gop_register=r(0xe10), order=order)

    def guard(self, direction, address, size):
        assert size > 0
        if direction == 'read':
            ya, ca = addresses(1)
            assert not self.units and (address, size) in ((ya, Y_SIZE), (ca, C_SIZE))
        else:
            assert direction == 'write' and self.bank is not None
            assert (self.bank <= address < address + size <= self.bank + BANK_WINDOW or
                    self.ring <= address < address + size <= self.ring + self.ring_size)

    def encode(self):
        m, t = self.m, self.t
        k = len(self.units)
        assert m.armed and not m.irq and m.frames == k < 60 and not m.status
        start, at, rec = len(m.events), self.bank + m.bank_off, self.ring + m.ring_off
        m.fire()
        status = 0x1080 | ((0x20000 if k // 3 % 2 else 0x10000) if k % 3 == 2 else 0)
        assert m.frames == k + 1 and m.irq and m.status == status
        assert m.bank_b == m.ring_b == 0
        length = self.bank + m.bank_off - at
        assert 0 < length <= self.limit
        data = bytes(t.cpu.mem_read(at, length))
        descriptors = _nal_records(data, at)
        assert [v[0] for v in descriptors] == ([9, 1] if k else [9, 7, 8, 5])
        assert len(descriptors) == m.reg(0xea4)
        assert rec + 8 * len(descriptors) == self.ring + m.ring_off
        dma = [v for v in m.events[start:] if v['kind'] == 'dma']
        ya, ca = addresses(1)
        expected = [] if k else [('read', ya, self.y), ('read', ca, CHROMA)]
        expected.append(('write', at, data))
        for i, (kind, size, ptr) in enumerate(descriptors):
            raw = struct.pack('<II', ptr, (kind << 27) | size)
            assert bytes(t.cpu.mem_read(rec + 8 * i, 8)) == raw
            expected.append(('write', rec + 8 * i, raw))
        assert [(v['direction'], v['address'], v['size'], v['sha256']) for v in dma] == [
            (op, addr, len(payload), digest(payload)) for op, addr, payload in expected]
        poc = check_slice(data[descriptors[-1][2] - at + 4:], k, self.y)
        self.units.append(data)
        self.records.append(descriptors)
        return dict(index=k, poc=poc, status=status, generation=None if k else 1, size=length,
                    bank=at, ring=rec, nals=descriptors, sha256=digest(data),
                    reads=[v for v in dma if v['direction'] == 'read'])

    def check_tail(self):
        m, cpu = self.m, self.t.cpu
        assert m.bank_off == sum(map(len, self.units)) and m.ring_off == 122 * 8
        for addr, used, size in ((self.bank, m.bank_off, BANK_WINDOW),
                                 (self.ring, m.ring_off, self.ring_size)):
            assert bytes(cpu.mem_read(addr + used, size - used)) == POISON * (size - used)
        ya, ca = addresses(1)
        assert bytes(cpu.mem_read(ya, ca - ya)) == self.y + POISON * (ca - ya - Y_SIZE)
        assert bytes(cpu.mem_read(ca, C_SIZE)) == CHROMA
        assert bytes(cpu.mem_read(ca + C_SIZE, 4 * PITCH)) == POISON * (4 * PITCH)
        return dict(bank_bytes=m.bank_off, ring_bytes=m.ring_off, checked_through=BANK_WINDOW)
