"""Bridge pinned IIP/JPEG units to guest RAM and check payloads independently of IRQs."""

import ctypes as ct
from contextlib import contextmanager
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ

from check_frontend_model_writer import MODEL, MODEL_HASHES, PIN
from check_movie_worker_pixels import VIEWS
from movie_mode2_work import BACKING, SIZE, SLOT
from movie_worker_resources import GEOMETRY, METADATA
from trace_mipu_wait import PC, word


IIP = 0x20100000
PHASE_PATCH = Path(__file__).resolve().parents[1] / 'patches/iip-663416a2-phase-y.patch'
CHROMA_PATCH = PHASE_PATCH.with_name('iip-663416a2-chroma.patch')
LIVE_PATCH = PHASE_PATCH.with_name('iip-663416a2-live-row.patch')
JPEG62_SHA256 = '3738d4c83621823e877e389de5c311e3923cef2ed6faf8af613b9c1ab1908ac9'


def seed(trace, *, inverted=False):
    """Distinct active rows, columns, Y/C bytes and guards in the pooled A slot."""
    tag, fmt, pitch, chroma_pitch, stored_w, stored_h, width, height, x, y = trace.unpack(
        SLOT + 0x18, 'BB8H')
    assert (tag, fmt, pitch, chroma_pitch, stored_w, stored_h) == (2, 0, 3984, 3984, 3984, 2176)
    assert (width, height, x, y) == (3840, 2160, 128, 0)
    planes = trace.unpack(SLOT + 0x2c, '2I')
    assert planes[1] - planes[0] == ((pitch * (stored_h + 4) + 255) & ~255)
    assert planes[1] + chroma_pitch * (stored_h // tag) <= planes[0] + 0xc6cc00
    for i, (base, rows) in enumerate(zip(planes, (height, height // tag))):
        col = np.arange(width, dtype=np.uint16)
        row = np.arange(rows, dtype=np.uint16)[:, None]
        # Distinguish the two byte lanes without presuming Cb/Cr order.
        active = (16 + (row * (7 + i) + col * (3 + 2 * i) + (col % 2) * (59 * i)) % 220)
        plane = np.full((rows, pitch), 0xf0 + i, dtype=np.uint8)
        plane[:, x:x + width] = 255 - active if inverted else active
        trace.cpu.mem_write(base, plane.tobytes())


def ports(request):
    """Decode 13 stock words per memory port, in commit order."""
    current, committed = {}, []
    for row in request['mmio']:
        address = row['address'] - IIP
        current[address] = row['value']
        if address == 0x2c:
            channel = current[address]
            base = 0x400 + 0x40 * channel
            words = [current[base + 4 * i] for i in range(13)]
            committed.append(dict(channel=channel, control=words[0], pitches=words[4:6],
                                  extent=[words[8] & 0xffff, words[8] >> 16], planes=words[9:11],
                                  offsets=words[2:4], direction=words[1]))
    return committed


HASHES = {
    'expeed6_iip.c': '163bb5e41f7ac9c82028add10172b061d2070957afaaa9d15a2b9f9ef92e771b',
    'iip_model.c': '66d7c4844ba12ac59b34656c729aae11bb53f262ff8c49187e236c35b06c6541',
    'iip_model.h': 'dad56bf0ef00caff85e759a26a22511a53fcf94e0b8a1419f54461cd0ea897a4',
    'iip_regs.h': 'b8d8ebdea38547116fa74129d47b07c5a54c548b717220aadb14520d0ccc7d8b',
    'expeed6_jpeg.c': 'f92796ae67f14a19fd3b3b4387d32107278f482f7f47e756985d2e2be898c582',
    'jpeg_model.h': 'd8db5e9d363349a7f8fc77eff5eaf81522082eb8ccce8465f8f8fba4c79ac591',
    'jpeg_model.c': '454b74b5c71600cb4e5071adcb66ccf971a9275f5ff0870417b73cce2d3058fa',
    **{f: MODEL_HASHES[f] for f in ('expeed6.c', 'mipu_model.h', 'mipu_regs.h')},
}
BUS = ct.CFUNCTYPE(None, ct.c_void_p, ct.c_uint64, ct.c_void_p, ct.c_size_t)


W8_PATCH = LIVE_PATCH.with_name('iip-663416a2-w8-row.patch')


@lru_cache(maxsize=4)
def _load(phase_y=False, chroma=False, live_row=False, w8_row=False):
    if w8_row and not live_row:
        raise ValueError('W8 row patch requires the live row base')
    if chroma and not phase_y:
        raise ValueError('Compare chroma layouts with the same corrected Y phase')
    sources = {}
    for name, digest in HASHES.items():
        data = (MODEL / name).read_bytes()
        if sha256(data).hexdigest() != digest:
            raise OSError(f'Unexpected model source for {PIN}: {name}')
        sources[name] = data
    core, dev = sources['expeed6.c'], sources['expeed6_iip.c']
    with TemporaryDirectory() as tmp:
        path = Path(tmp)
        if live_row:
            (path / 'expeed6_iip.c').write_bytes(dev)
            subprocess.run(['git', 'apply', '--no-index', '-p2', str(LIVE_PATCH)], cwd=tmp, check=True)
            if w8_row:
                subprocess.run(['git', 'apply', '--no-index', '-p2', str(W8_PATCH)], cwd=tmp, check=True)
            dev = (path / 'expeed6_iip.c').read_bytes()
        pieces = (
            core[core.index(b'#define RTOS_MEM_LO'):core.index(b'bool expeed6_fw_peek')],
            core[core.index(b'bool expeed6_dma_guard_ok'):core.index(b'void mipu_mem_read')],
            dev[dev.index(b'#define IIP_BASE'):dev.index(b'#define TYPE_EXPEED6_IIP')],
            dev[dev.index(b'struct Expeed6IipState {'):dev.index(b'static const MemoryRegionOps')],
        )
        for name in ('iip_model.c', 'iip_model.h', 'iip_regs.h', 'mipu_model.h', 'mipu_regs.h',
                     'jpeg_model.h', 'expeed6_jpeg.c', 'jpeg_model.c'):
            (path / name).write_bytes(sources[name])
        if phase_y:
            # Patch only the temporary source after verifying the complete stock pin.
            subprocess.run(['git', 'apply', '--no-index', '-p2', str(PHASE_PATCH)], cwd=tmp, check=True)
        if chroma:
            subprocess.run(['git', 'apply', '--no-index', '-p2', str(CHROMA_PATCH)], cwd=tmp, check=True)
        jpeg = (path / 'expeed6_jpeg.c').read_bytes()
        encoder = (path / 'jpeg_model.c').read_bytes()
        codec = (
            jpeg[jpeg.index(b'#define JPEGCO_BASE'):jpeg.index(b'#define TYPE_EXPEED6_JPEG')],
            jpeg[jpeg.index(b'struct Expeed6JpegState {'):jpeg.index(b'static void jpegco_decode')],
            jpeg[jpeg.index(b'static uint64_t jpegco_read'):jpeg.index(b'static const MemoryRegionOps')],
        )
        (path / 'movie_iip_upstream.inc').write_bytes(b'\n'.join(pieces))
        (path / 'movie_jpeg_upstream.inc').write_bytes(b'\n'.join(codec))
        (path / 'encoder.c').write_bytes(encoder[:encoder.index(b'int jpeg_model_decode(')])
        local = MODEL / 'libjpeg.62.4.0.dylib'
        jpeg_lib, flags = None, ['-ljpeg']
        if local.is_file():
            if sha256(local.read_bytes()).hexdigest() != JPEG62_SHA256:
                raise OSError('Unsupported local libjpeg ABI; use system headers and -ljpeg instead')
            (path / 'jpeglib.h').write_bytes(Path(__file__).with_name('movie_jpeg62.h').read_bytes())
            jpeg_lib = ct.CDLL(str(local), mode=ct.RTLD_GLOBAL)
            flags = ['-undefined', 'dynamic_lookup']
        libpath = path / 'iip.so'
        subprocess.run(['cc', '-std=c11', '-O2', '-shared', '-fPIC', '-I', tmp,
                        str(Path(__file__).with_name('movie_iip_probe.c')), str(path / 'iip_model.c'),
                        str(path / 'encoder.c'), *flags, '-lm', '-o', str(libpath)], check=True)
        lib = ct.CDLL(str(libpath))
        lib.jpeg_dependency = jpeg_lib
    lib.probe_init.argtypes = [BUS, BUS]
    lib.probe_init.restype = lib.probe_write.restype = None
    lib.probe_write.argtypes = [ct.c_uint32] * 3
    lib.probe_phase_y.argtypes = [ct.c_uint32, ct.POINTER(ct.c_int32)]
    lib.probe_read.argtypes = [ct.c_uint32]
    lib.probe_read.restype = ct.c_uint32
    lib.probe_path.restype = lib.probe_why.restype = ct.c_char_p
    lib.probe_due.restype = ct.c_int64
    for fn in ('probe_due', 'probe_fire', 'probe_level', 'probe_path', 'probe_why'):
        getattr(lib, fn).argtypes = []
    lib.jpeg_write.argtypes = [ct.c_uint32, ct.c_uint32]
    lib.jpeg_read.argtypes = [ct.c_uint32]
    lib.jpeg_read.restype = ct.c_uint32
    lib.jpeg_init.restype = lib.jpeg_write.restype = lib.jpeg_fire.restype = None
    lib.jpeg_due.restype = ct.c_int64
    lib.jpeg_encoded_bytes.restype = ct.c_size_t
    for fn in ('jpeg_init', 'jpeg_due', 'jpeg_irq_level', 'jpeg_fire', 'jpeg_encoded_bytes'):
        getattr(lib, fn).argtypes = []
    return lib


class Device:
    """One explicitly scheduled model instance per replay."""
    def __init__(self, trace, *, phase_y=False, chroma=False, live_row=False, w8_row=False):
        self.trace = trace
        self.phase_y = phase_y
        self.chroma = chroma
        self.lib = _load(phase_y, chroma, live_row, w8_row)
        self.io, self.error, self.denied = [], None, []
        self.callbacks = (BUS(self._read), BUS(self._write))
        self.lib.probe_init(*self.callbacks)
        self.lib.jpeg_init()

    def write(self, address, width, value):
        off = address - IIP
        assert 0 <= off < 0x4100 and off % 4 == 0 and width == 4, (hex(address), width)
        self.lib.probe_write(off, value, width)

    def read(self, address):
        assert IIP <= address < IIP + 0x4100
        return self.lib.probe_read(address - IIP)

    def status(self):
        return tuple(self.read(IIP + offset) for offset in (0x18, 0x1c, 0x20))

    def _read(self, _, address, out, length):
        try:
            self.io.append(('read', address, length))
            ct.memmove(out, bytes(self.trace.cpu.mem_read(address, length)), length)
        except Exception as error:
            self.error = error
            ct.memset(out, 0, length)

    def _write(self, _, address, data, length):
        try:
            if not any(base <= address and address + length <= base + size for base, size in self.targets):
                self.denied.append((address, length))
                raise ValueError(f'write outside submitted chunk: {address:#x} + {length}')
            assert not self.lib.probe_level() and not self.lib.jpeg_irq_level()
            self.io.append(('write', address, length))
            self.trace.cpu.mem_write(address, ct.string_at(data, length))
        except Exception as error:
            self.error = error

    @contextmanager
    def jpeg_bus(self):
        """Forward stock register accesses including W1C to the separate output unit."""
        base = 0x24072000
        self.io.clear()
        self.jpeg_start = None

        def access(cpu, action, addr, width, value, unused):
            assert width == 4 and addr % 4 == 0
            offset = addr - base
            if action == UC_MEM_READ:
                self.trace.put(addr, 'I', self.lib.jpeg_read(offset))
                return
            if offset == 0x404 and value & 0x4000 and not self.lib.jpeg_read(offset) & 0x4000:
                assert self.lib.jpeg_due() < 0 and not self.lib.jpeg_read(0) & 8
                self.io.clear()
                self.jpeg_start = (cpu.reg_read(PC), value)
                self.previous_length = self.lib.jpeg_read(0x20)
                target = self.lib.jpeg_read(0x440)
                assert target in VIEWS, (hex(target), hex(cpu.reg_read(PC)))
                end = (*VIEWS[1:], BACKING + SIZE)[VIEWS.index(target)]
                self.targets = [(target, end - target)]
            self.lib.jpeg_write(offset, value)
            if self.error:
                raise self.error

        cpu = self.trace.cpu
        hook = cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, access, begin=base, end=base + 0xfff)
        try:
            yield
        finally:
            cpu.hook_del(hook)

    def jpeg_complete(self, destination, capacity):
        reg = self.lib.jpeg_read
        due = self.lib.jpeg_due()
        assert self.jpeg_start and due >= 0 and not self.lib.jpeg_irq_level()
        assert self.targets == [(destination, capacity)] and reg(0x440) == destination
        w, h = reg(0x418) & 0xffff, reg(0x41c) & 0xffff
        y, c = reg(0x430), reg(0x434)
        yp, cp = reg(0x410), reg(0x414)
        shift = (reg(0x400) >> 4) & 3
        rows = (h >> shift) << shift
        v = (reg(0) & 7) if self.chroma else 2
        assert v in (1, 2)
        reads = [r for i in range(rows) for r in
                 [('read', y + i * yp, w), ('read', c + (i // v) * cp, w)]]
        assert self.io[:-1] == reads and self.io[-1][:2] == ('write', destination)
        assert not reg(0x480) and reg(0x20) == self.previous_length
        self.lib.jpeg_fire()
        length, status = reg(0x20), reg(0x480)
        assert self.lib.jpeg_irq_level() and status == 0x08001000
        assert length == self.io[-1][2] and 0 < length <= capacity
        data = bytes(self.trace.cpu.mem_read(destination, length))
        encoded = self.lib.jpeg_encoded_bytes()
        limit = reg(0x458) * 512
        assert length == (min(encoded, limit) if limit else encoded)
        truncated = length < encoded
        dimensions = None if truncated else baseline_dimensions(data)
        if truncated:
            assert data.startswith(b'\xff\xd8') and not data.endswith(b'\xff\xd9')
        else:
            assert dimensions == [w >> shift, h >> shift], dimensions
        return dict(start=self.jpeg_start, due_us=due, source=[y, c], pitches=[yp, cp], extent=[w, h],
                    shift=shift, read_rows=[rows, rows], distinct_rows=[rows, (rows + v - 1) // v],
                    length=length, status=status, end=reg(0x2c), jpeg_422=dimensions,
                    encoded_bytes=encoded, limit=limit, truncated=truncated,
                    previous_length=self.previous_length, in_format=reg(0) & 7,
                    sha256=sha256(data).hexdigest())


def baseline_dimensions(data):
    """Check SOI, baseline 4:2:2 frame, quantizers, Huffman tables, scan and exact EOI."""
    assert data[:2] == b'\xff\xd8' and data[-2:] == b'\xff\xd9'
    pos, dims, markers = 2, None, set()
    while pos < len(data) - 2:
        assert data[pos] == 255
        marker = data[pos + 1]
        size = int.from_bytes(data[pos + 2:pos + 4], 'big')
        assert size >= 2 and pos + size + 2 <= len(data) - 2
        fields = data[pos + 4:pos + size + 2]
        markers.add(marker)
        if marker == 0xc0:
            assert fields[0] == 8 and fields[5] == 3 and fields[7::3] == b'\x21\x11\x11'
            dims = [int.from_bytes(fields[i:i + 2], 'big') for i in (3, 1)]
        pos += 2 + size
        if marker == 0xda:
            assert dims and {0xdb, 0xc4} <= markers and fields[0] == 3
            scan = data[pos:-2]
            assert scan and b'\xff' not in scan.replace(b'\xff\x00', b'')
            return dims
    raise AssertionError('missing scan')


def device(trace, *, phase_y=False, chroma=False, live_row=False):
    return Device(trace, phase_y=phase_y, chroma=chroma, live_row=live_row)


def describe(trace, addr, port):
    tag, fmt, yp, cp, w, h, aw, ah, x, y, a, b = trace.unpack(addr, 'BB8H2x2I')
    assert [a, b] == port['planes'] and [yp, cp] == port['pitches']
    assert [x + aw, y + ah] == port['extent'] and tag in (1, 2) and fmt == 0
    return dict(descriptor=addr, tag=tag, format=fmt, stored=[w, h], active=[aw, ah], origin=[x, y],
                **port)


def contract(trace, request, *, chroma=False):
    seq = request['sequence']
    # Addresses of typed objects in this metadata heap, not the pixels.
    large = METADATA[0x2d] + 0x38
    small = METADATA[0xc] + 0x54
    chain = (SLOT + 0x18, large + 0x18, small + 0x30, small + 0x14, small + 0x4c)
    assert request['descriptor'] == chain[seq - 1]
    source, dest = ports(request)
    src = describe(trace, chain[seq - 1], source)
    dst = describe(trace, chain[seq], dest)
    assert (src['channel'], src['direction'], dst['channel'], dst['direction']) == (5, 0, 6, 65536)
    assert dst['pitches'] == [dst['extent'][0]] * 2
    if chroma:
        for port in (src, dst):
            assert port['control'] == {1: 0x09000001, 2: 0x09000201}[port['tag']]
    else:
        assert dst['tag'] == 1
    table, = [row['value'] for row in request['mmio'] if row['address'] == IIP + 0xc90]
    assert word(trace, table) == 0x111c0000
    addr = word(trace, table + 0x58)
    x, y, dx, _, _, dy, size, _ = trace.unpack(addr, 'ii6I')
    scale = dict(address=addr, phase=[x, y], step=[dx, dy], size=[size & 0xffff, size >> 16])
    return src, dst, scale


def axis_bounds(scale, axis, lanes, source, target):
    """Independent sample boxes for these four exact binary-rational scales."""
    ratio, rem = divmod(scale['size'][axis], target)
    assert not rem and ratio in (1, 2)
    span = ratio * lanes
    step = scale['step'][axis] / 65536
    start = scale['phase'][axis] / 65536
    center = (start + (np.arange(target // lanes) * span + (span - 1) / 2) * step) / lanes
    radius = span * step / (2 * lanes)
    limit = source // lanes
    valid = (center >= 0) & (center < limit)
    low = np.floor(center - radius).clip(0, limit).astype(int)
    high = np.ceil(center + radius).clip(0, limit).astype(int)
    return low, np.where(valid, high, low)


def reference(data, src, dst, scale, plane, *, chroma=False):
    """Separable NumPy prefix sums, independent of the C renderer and bus."""
    lanes = 1 + plane
    v = src['tag'] if chroma and plane else lanes
    sw, sh = src['extent']
    dw, dh = dst['extent']
    assert sw * 65536 < 1.5 * scale['size'][0] * scale['step'][0]  # no input prescale
    x0, x1 = axis_bounds(scale, 0, lanes, sw, dw)
    y0, y1 = axis_bounds(scale, 1, v, sh, dh)
    raw = np.frombuffer(data, np.uint8).reshape(sh // v, src['pitches'][plane])
    image = raw[:, :sw].reshape(sh // v, sw // lanes, lanes)
    out = np.full((dh // v, dw // lanes, lanes), 128 if plane else 0, np.uint8)
    for row, (lo, hi) in enumerate(zip(y0, y1)):
        if hi == lo:
            continue
        sums = image[lo:hi].sum(axis=0, dtype=np.int32)
        prefix = np.zeros((len(sums) + 1, lanes), np.int32)
        np.cumsum(sums, axis=0, out=prefix[1:])
        count = (hi - lo) * (x1 - x0)
        valid = count > 0
        n = count[valid, None]
        out[row, valid] = ((prefix[x1[valid]] - prefix[x0[valid]]) + n // 2) // n
    if chroma and plane:
        # The final window resample repeats rows on a coarser input grid.
        # The alternate first output keeps the same (half-height) grid.
        assert dst['tag'] in (1, v)
        if v == 2 and dst['tag'] == 1:
            out = np.repeat(out, 2, axis=0)
    return out.tobytes(), [r for lo, hi in zip(y0, y1) for r in range(lo, hi)]


def complete(trace, request, device):
    """Fire the upstream timer once; compare the bus transactions and every output byte."""
    src, dst, scale = contract(trace, request, chroma=device.chroma)
    if device.phase_y:
        # Keep the actual guest word. Decode independently for the NumPy oracle.
        x, y = scale['phase']
        scale['raw_y'] = y & 0xffffffff
        scale['phase'] = [x, (y + 2**30) % 2**31 - 2**30]
    seq = request['sequence']
    resource = 0x2d if seq == 1 else 0x0c
    base, size = request['ranges'][hex(resource)][0], GEOMETRY[resource][2]
    dw, dh = dst['extent']
    device.targets = [(a, dw * dh) for a in dst['planes']]
    assert all(base <= a and a + n <= base + size for a, n in device.targets)
    assert dst['planes'][0] + dw * dh <= dst['planes'][1]
    read = trace.cpu.mem_read
    before = [read(a, n) for a, n in device.targets]
    div = (1, src['tag'] if device.chroma else 2)
    source = [read(a, pitch * (src['extent'][1] // div[i]))
              for i, (a, pitch) in enumerate(zip(src['planes'], src['pitches']))]
    device.io.clear()
    due = device.lib.probe_due()
    assert due == seq * 1000 and not device.lib.probe_level()
    rc = device.lib.probe_fire()
    if device.error:
        raise device.error
    status = device.status()
    assert device.lib.probe_level() and status == (0, 2, 0)
    why = device.lib.probe_why().decode()
    path = device.lib.probe_path().decode()
    assert path == 'w6<32<4a<2c<(9)w5'
    if rc:
        assert rc == -2 and 'window 5 outside DRAM' in why and src['planes'][0] < 0x80000000
    else:
        assert not why and ('read', scale['address'], 32) in device.io

    expected_bus, planes = [], []
    for i, (addr, size) in enumerate(device.targets):
        after = read(addr, size)
        expected, rows = (b'', []) if rc else reference(source[i], src, dst, scale, i, chroma=device.chroma)
        start, pitch = src['planes'][i], src['pitches'][i]
        expected_bus.extend(('read', start + y * pitch, src['extent'][0]) for y in rows)
        length = len(expected)
        assert after[:length] == expected and after[length:] == before[i][length:], (seq, i)
        planes.append(dict(read_rows=len(rows), distinct_rows=len(set(rows)),
                           read_bytes=len(rows) * src['extent'][0], write_bytes=length,
                           changed_bytes=int(np.count_nonzero(np.frombuffer(after, np.uint8) !=
                                                              np.frombuffer(before[i], np.uint8))),
                           verified_sha256=sha256(expected).hexdigest() if length else None,
                           untouched_active_bytes=size - length))
    for p, (addr, _) in zip(planes, device.targets):
        expected_bus.extend(('write', addr + offset, dw) for offset in range(0, p['write_bytes'], dw))
    payload = [(op, a, n) for op, a, n in device.io if op == 'write' or
               any(a < base + size and a + n > base for base, size in request['ranges'].values())]
    assert payload == expected_bus
    return dict(status='BLOCKED' if rc else 'PASS', channel_status=status, path=path,
                first_missing_transition=why, src=src, dst=dst, scale=scale,
                due_us=due, result=None if rc == -2 else rc, metadata_reads=len(device.io) - len(payload),
                planes=planes, full_tag1_chroma=planes[1]['untouched_active_bytes'] == 0)
