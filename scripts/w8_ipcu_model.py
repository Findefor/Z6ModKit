"""Run the pinned qemu-expeed signalling-only IPCU peer offline."""

from contextlib import contextmanager
import ctypes as ct
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import weakref

DSP_SHA256 = '36b7a49636ca4e9c6cf5047bd4c25d19f6ac58c6823f0257764d962b054eb6bb'
BASE, SIZE = 0x24061000, 0x1000
_MAX_NS = (1 << 63) - 1
_REPLY_DELAY_NS = 50_000


@contextmanager
def library(path):
    """Compile the unchanged GPL IPCU core once from a verified local copy."""
    source = Path(path).read_bytes()
    actual = hashlib.sha256(source).hexdigest()
    if actual != DSP_SHA256:
        raise ValueError(f'IPCU source SHA-256 mismatch: expected {DSP_SHA256}, got {actual}')
    start = source.index(b'#define IPCU_SIZE')
    end = source.index(b'static const MemoryRegionOps ipcu_ops')
    with tempfile.TemporaryDirectory(prefix='z6-ipcu-model-') as tmp:
        directory = Path(tmp)
        (directory / 'dsp-core.inc').write_bytes(source[start:end])
        library_path = directory / ('ipcu.dylib' if sys.platform == 'darwin' else 'ipcu.so')
        flag = '-dynamiclib' if sys.platform == 'darwin' else '-shared'
        shim = Path(__file__).with_name('w8_ipcu_probe.c')
        subprocess.run(['cc', '-std=gnu11', '-O2', '-fPIC', flag,
                        '-I', tmp, '-o', str(library_path), str(shim)], check=True)
        lib = ct.CDLL(str(library_path))
        _bind(lib)
        yield lib


def _bind(lib):
    handle, word, ns = ct.c_void_p, ct.c_uint32, ct.c_int64
    for name, result, args in (
        ('new', handle, ()),
        ('free', None, (handle,)),
        ('read', word, (handle, word)),
        ('write', None, (handle, word, word)),
        ('irq', ct.c_int, (handle,)),
        ('now', ns, (handle,)),
        ('deadline', ns, (handle,)),
        ('advance', None, (handle, ns)),
        ('fire', None, (handle, ct.c_bool)),
    ):
        func = getattr(lib, 'probe_' + name)
        func.restype, func.argtypes = result, args


class Peer:
    """Fresh IPCU state for one run with aligned 32-bit MMIO and explicit timing."""

    def __init__(self, lib):
        self._lib = lib
        self._handle = lib.probe_new()
        if self._handle is None:
            raise MemoryError('Unable to allocate IPCU peer')
        weakref.finalize(self, lib.probe_free, self._handle)

    @property
    def irq(self):
        levels = self._lib.probe_irq(self._handle)
        return levels & 1, (levels >> 1) & 1

    @property
    def now(self):
        return self._lib.probe_now(self._handle)

    @property
    def deadline(self):
        value = self._lib.probe_deadline(self._handle)
        return None if value < 0 else value

    @staticmethod
    def _check_offset(off):
        if type(off) is not int or not 0 <= off <= SIZE - 4 or off % 4:
            raise ValueError(f'Invalid 32-bit IPCU offset: {off!r}')

    def read(self, off):
        self._check_offset(off)
        return self._lib.probe_read(self._handle, off)

    def write(self, off, val):
        self._check_offset(off)
        if type(val) is not int or not 0 <= val < 1 << 32:
            raise ValueError(f'Invalid 32-bit IPCU word: {val!r}')
        # Only an enabled mailbox SEND can arm the upstream timer.
        if 0x100 <= off < 0x500 and off % 0x80 == 8 and val & 1:
            if self.now > _MAX_NS - _REPLY_DELAY_NS:
                raise ValueError('IPCU SEND deadline would overflow the virtual clock')
        self._lib.probe_write(self._handle, off, val)

    def advance(self, ns):
        """Move by a nonnegative delta without crossing or firing a deadline."""
        if type(ns) is not int or not 0 <= ns <= _MAX_NS - self.now:
            raise ValueError(f'Invalid IPCU nanosecond delta: {ns!r}')
        target = self.now + ns
        deadline = self.deadline
        if deadline is not None and target > deadline:
            raise ValueError('Cannot cross a pending IPCU deadline without fire()')
        self._lib.probe_advance(self._handle, target)

    def fire(self, *, ack_only=False):
        """Consume a pending timer at its deadline; ACK-only aborts after IRQ0."""
        if type(ack_only) is not bool:
            raise ValueError('ack_only must be a bool')
        if self.deadline is None:
            raise RuntimeError('IPCU timer is not armed')
        self._lib.probe_fire(self._handle, ack_only)
