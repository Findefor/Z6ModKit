"""Run the pinned qemu-expeed H.264 MMIO/timer core against Unicorn RAM offline."""

import ctypes as ct
import hashlib
from contextlib import contextmanager
from pathlib import Path
import subprocess
import sys
import tempfile
import weakref

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

MODEL_SOURCE = 'https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_h264.c'
MODEL_SHA256 = '2bc03759342dda93cb8a76b722826ebbc44c2b14f91f6176d3c760420db0d4d1'
BASE, SIZE = 0x24070000, 0x1000
FRAME_NS = 33_367_000
_DMA = ct.CFUNCTYPE(ct.c_int, ct.c_int, ct.c_uint64, ct.c_void_p, ct.c_size_t)


class ModelError(RuntimeError):
    """The offline model could not safely execute an operation."""


def _bind(lib):
    handle, word = ct.c_void_p, ct.c_uint32
    signatures = {
        'new': (handle, _DMA, ct.c_int64, ct.c_bool, ct.c_bool),
        'free': (None, handle),
        'read': (word, handle, word, ct.c_uint),
        'write': (None, handle, word, word, ct.c_uint),
        'fire': (ct.c_bool, handle),
        'inputs': (None, handle, ct.POINTER(word)),
        'irq': (ct.c_bool, handle),
        'boundary_pending': (ct.c_bool, handle),
        'command_seen': (ct.c_bool, handle),
        'now': (ct.c_int64, handle),
        'deadline': (ct.c_int64, handle),
    }
    for name in ('status', 'frames', 'bank_off', 'bank_b', 'ring_off', 'ring_b'):
        signatures[name] = (word, handle)
    for name, (result, *args) in signatures.items():
        func = getattr(lib, 'probe_' + name)
        func.restype, func.argtypes = result, args


@contextmanager
def library(source_path):
    """Compile an unchanged source span from a local copy with full-file SHA check."""
    source = Path(source_path).read_bytes()
    actual = hashlib.sha256(source).hexdigest()
    if actual != MODEL_SHA256:
        raise ModelError(f'H.264 source SHA-256 mismatch: expected {MODEL_SHA256}, got {actual}')
    start = source.index(b'#define H264_BASE')
    end = source.index(b'static const MemoryRegionOps expeed6_h264_ops')
    with tempfile.TemporaryDirectory(prefix='z6-avc-model-') as tmp:
        directory = Path(tmp)
        (directory / 'h264-core.inc').write_bytes(source[start:end])
        path = directory / ('avc.dylib' if sys.platform == 'darwin' else 'avc.so')
        flag = '-dynamiclib' if sys.platform == 'darwin' else '-shared'
        shim = Path(__file__).with_name('avc_pixel_probe.c')
        subprocess.run(['cc', '-std=gnu11', '-O2', '-fPIC', flag,
                        '-I', tmp, '-o', str(path), str(shim)], check=True)
        lib = ct.CDLL(str(path))
        _bind(lib)
        yield lib


def _field(name):
    return property(lambda self: getattr(self._lib, 'probe_' + name)(self._handle))


class Model:
    """One device instance. Only explicit fire() calls advance the virtual timer.

    MMIO delegates to the original C core. DMA events describe actual I/O in
    the attached CPU's RAM. The optional guard may reject by returning False
    or raising; after a rejected DMA, the model cannot resume. Earlier writes
    are not rolled back. The opt-in shims schedule a sync at each pause
    or suppress encoding until the native 0xc00=0x8000 command is observed.
    """

    status = _field('status')
    frames = _field('frames')
    irq = _field('irq')
    now = _field('now')
    deadline = _field('deadline')
    boundary_pending = _field('boundary_pending')
    command_seen = _field('command_seen')
    bank_off = _field('bank_off')
    bank_b = _field('bank_b')
    ring_off = _field('ring_off')
    ring_b = _field('ring_b')

    def __init__(self, lib, *, frame_ns=FRAME_NS, boundary_sync=False, gate_command=False):
        if type(frame_ns) is not int or not 0 < frame_ns <= (1 << 62):
            raise ValueError('frame_ns must be a positive virtual period in nanoseconds')
        self._lib = lib
        self._cpu = None
        self._failure = None
        self._frame_ns = frame_ns
        self._gate_command = gate_command
        self.events = []
        self.guard = None
        self._callback = _DMA(self._dma)
        self._handle = lib.probe_new(self._callback, frame_ns, boundary_sync, gate_command)
        weakref.finalize(self, lib.probe_free, self._handle)

    @property
    def armed(self):
        return self.deadline >= 0

    @property
    def inputs(self):
        entries = (ct.c_uint32 * 64)()
        self._lib.probe_inputs(self._handle, entries)
        return tuple(entries)

    @staticmethod
    def _check_access(offset, size):
        if size not in (1, 2, 3, 4) or not 0 <= offset <= SIZE - size:
            raise ValueError(f'Unsupported H.264 MMIO access: {offset:#x}, {size} bytes')

    def reg(self, offset):
        self._check_access(offset, 4)
        return self._lib.probe_read(self._handle, offset, 4)

    def _check_ready(self, now):
        if self._failure is not None:
            raise ModelError('Cannot resume H.264 model after a failed DMA') from self._failure
        if now > (1 << 63) - 1 - max(self._frame_ns, 1_000_000):
            raise ModelError('Virtual timer would overflow its signed nanosecond clock')

    def write(self, offset, value, size=4):
        """Issue an explicitly host-supplied MMIO write, e.g. a bench control."""
        self._write('host', offset, value, size)

    def _write(self, origin, offset, value, size):
        self._check_access(offset, size)
        self._check_ready(self.now)
        if not 0 <= value < 1 << (size * 8):
            raise ValueError(f'H.264 MMIO value {value:#x} does not fit {size} bytes')
        was_pending = self.boundary_pending
        self._lib.probe_write(self._handle, offset, value, size)
        self.events.append(dict(kind='mmio', direction='write', origin=origin,
                                offset=offset, size=size, value=value,
                                now=self.now, deadline=self.deadline,
                                status=self.status, irq=self.irq))
        if self.boundary_pending and not was_pending:
            self.events.append(dict(kind='boundary_sync_arm', now=self.now, deadline=self.deadline))

    @contextmanager
    def attach(self, trace):
        """Route CPU accesses to the H.264 page while preserving existing hooks."""
        if self._cpu is not None:
            raise ModelError('H.264 model already attached')
        cpu = trace.cpu
        mapped = any(start <= BASE and end >= BASE + SIZE - 1
                     for start, end, _ in cpu.mem_regions())
        if not mapped:
            cpu.mem_map(BASE, SIZE)
        self._cpu = cpu
        hooks = []

        def load(cpu, access, addr, size, value, unused):
            offset = addr - BASE
            self._check_access(offset, size)
            result = self._lib.probe_read(self._handle, offset, size) & ((1 << (size * 8)) - 1)
            cpu.mem_write(addr, result.to_bytes(size, 'little'))
            self.events.append(dict(kind='mmio', direction='read', origin='cpu',
                                    offset=offset, size=size, value=result, now=self.now))

        def store(cpu, access, addr, size, value, unused):
            self._write('cpu', addr - BASE, value, size)

        try:
            for access, hook in ((UC_HOOK_MEM_READ, load), (UC_HOOK_MEM_WRITE, store)):
                hooks.append(cpu.hook_add(access, hook, begin=BASE, end=BASE + SIZE - 1))
            yield self
        finally:
            for hook in reversed(hooks):
                cpu.hook_del(hook)
            self._cpu = None
            if not mapped:
                cpu.mem_unmap(BASE, SIZE)

    def _dma(self, write, address, data, size):
        direction = 'write' if write else 'read'
        row = dict(direction=direction, address=address, size=size, frame=self.frames, now=self.now)
        try:
            if self._cpu is None:
                raise ModelError('H.264 DMA requires an attached CPU')
            if size <= 0 or address + size > 1 << 32 or (address < BASE + SIZE and address + size > BASE):
                raise ModelError(f'Invalid H.264 DMA {direction} range: {address:#x}+{size:#x}')
            if self.guard is not None and self.guard(direction, address, size) is False:
                raise ModelError(f'H.264 DMA {direction} rejected: {address:#x}+{size:#x}')
            if write:
                payload = ct.string_at(data, size)
                self._cpu.mem_write(address, payload)
            else:
                payload = bytes(self._cpu.mem_read(address, size))
                ct.memmove(data, payload, size)
            self.events.append(dict(kind='dma', sha256=hashlib.sha256(payload).hexdigest(), **row))
            return 1
        except BaseException as exc:
            # ctypes does not propagate callback exceptions. Report them after
            # C returns; the C shim suppresses all later DMA in this operation.
            self._failure = exc
            self.events.append(dict(kind='dma_rejected', error=type(exc).__name__, **row))
            return 0

    def fire(self):
        """Execute the original timer callback at its pending virtual deadline."""
        deadline = self.deadline
        self._check_ready(deadline)
        if not self.armed:
            raise ModelError('H.264 timer is not armed')
        if self._cpu is None:
            raise ModelError('Attach the H.264 model before firing its timer')
        kind = 'boundary_sync_fire' if self.boundary_pending else 'fire'
        row = dict(kind=kind, now=deadline, completed=False,
                   gate_blocked=bool(self._gate_command and not self.command_seen))
        self.events.append(row)
        completed = self._lib.probe_fire(self._handle)
        row.update(completed=completed, status=self.status, irq=self.irq,
                   frames=self.frames, deadline=self.deadline)
        if self._failure is not None:
            raise self._failure
        if not completed:
            raise ModelError('H.264 timer callback did not complete')
        return row
