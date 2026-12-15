"""Local file callbacks for the original movie writer, not a host muxer."""

import errno
import os
import tempfile
from hashlib import sha256
from pathlib import Path
from typing import NamedTuple

from unicorn.arm_const import UC_ARM_REG_CPSR as CPSR

from check_movie_jpeg_consumer import FileTasks
from movie_mux_worker import FS_TCB, MovieMuxWorker
from trace_avc_service import TCB
from trace_card_avc import MUTEX_CREATE, prepare_mutex_pool, source_probe
from trace_card_wait import enter, select_task
from trace_iip_completion import parked_wait, wait_state
from trace_mipu_wait import (LR, PC, R0, R1, R2, R3, SP, WAIT, code_hooks, ensure_page,
                             registers, return_from_service, word)


class FileRegistration(NamedTuple):
    initialize: int
    mutex: int
    adapters: int
    platform_callbacks: int
    workspace_size: int
    workspace_set: int


SITES = {
    'C1.62': FileRegistration(0x105a6d78, 0x105a6bf0, 0xc1f2ab18, 0xc1f382e0, 0x10491938, 0x10491998),
    'C1.70': FileRegistration(0x105b0950, 0x105b07c8, 0xc1f2d598, 0xc1f3ad60, 0x10492808, 0x10492868),
}
BUFFER_WORKER = {
    'C1.62': (0x1076093e, 0xc1f2b7a0, 0x10760934),
    'C1.70': (0x107634a6, 0xc1f2e220, 0x1076349c),
}
CALLBACKS = 0x20095000
BUFFER_TCB = 0x20096000
BUFFER_STACK = 0x20098000
DRAIN_GROUP = 0xc1811578
ADAPTER_LOCK = 0xc181169c
OPENER_CALLBACKS = TCB + 0x304
GUEST_HANDLE = 0x31
MAX_FILE_BYTES = 64 << 20
GUEST_NAME = b'A:/DCIM/TEST.MOV\0'


class DiskTasks(FileTasks):
    """Provide model memory and a real, single-file I/O endpoint before OPEN."""

    def __init__(self, service, build, rows, path, fail=False, *, split=True):
        super().__init__(service, build, rows, 'main')
        self.path = Path(path)
        self.fail = fail
        self.fd = None
        self.media_fd = None
        self.prefix = None
        self.failed = False
        t = service.trace
        self.registration = sites = SITES[build]
        self.slot = word(t, 0xc1811550) + 0x478
        ensure_page(t, CALLBACKS)
        self._prepare_buffer_worker()
        t.cpu.mem_write(CALLBACKS, b'\x70\x47' * 8)  # Thumb BX LR for model callbacks only.
        # +8 is a read operation, unused in this recording replay.
        operations = {0: self._open, 1: self._close, 3: self._write, 4: self._seek}
        if split:
            operations[5] = self._split
        self.callbacks = {CALLBACKS + 2 * i: fn for i, fn in operations.items()}
        self.pointers = tuple((CALLBACKS + 2 * i) | 1 if i in operations else 0 for i in range(6))
        # Initialize the original adapter layer. The writer copies the
        # platform callback table from its own OPEN argument at +4.
        with source_probe(t):
            t.run(sites.mutex)
            t.run(sites.initialize)
            assert all(t.unpack(sites.adapters, '6I'))
            assert not any(t.unpack(sites.platform_callbacks, '6I'))
        t.put(OPENER_CALLBACKS, '6I', *self.pointers)
        for index, base, mapped in ((4, 0x93000000, 0x1000), (5, 0xa0000000, 0)):
            with source_probe(t):
                t.run(sites.workspace_size, index - 1, 0, 0, 2)
                capacity = t.cpu.reg_read(R0)
                assert capacity > mapped and capacity % 0x400 == 0
                t.cpu.mem_map(base + mapped, ((capacity + 0xfff) & ~0xfff) - mapped)
                t.run(sites.workspace_set, index - 1, base, capacity)
            rows.append(dict(event='file workspace', index=index, address=base, capacity=capacity,
                             query=sites.workspace_size, assignment=sites.workspace_set))

    def _prepare_buffer_worker(self):
        service = self.service
        t, flags, wait = service.trace, service.flags, service.wait
        before, current = t.cpu.context_save(), word(t, wait.current)
        ctor, task, handler = BUFFER_WORKER[self.build]
        for address in (task, BUFFER_TCB, BUFFER_STACK - 1):
            ensure_page(t, address)
        if MUTEX_CREATE not in flags.services:
            prepare_mutex_pool(t, flags, self.build, 3, CALLBACKS + 0x100)
        t.native_mutex_fields.update((DRAIN_GROUP - 8, DRAIN_GROUP - 4, ADAPTER_LOCK))
        with source_probe(t), code_hooks(t, {service.s.task_start: return_from_service}):
            t.run(ctor)
        # Give the native pending-list constructor one node for each of the
        # eleven registered transfer buffers. Only the RAM allocation is modeled.
        reserve, allocate = {
            'C1.62': (0x1034af68, 0x1034b2cc),
            'C1.70': (0x1034be8c, 0x1034c1f0),
        }[self.build]
        queue, nodes = self.descriptors - 0x20, CALLBACKS + 0x200

        def allocate_nodes(cpu, pc, width, unused):
            assert registers(cpu, R0, R1) == (11 * 12, 0)
            cpu.reg_write(R0, nodes)
            return_from_service(cpu, pc, width, unused)

        with code_hooks(t, {allocate: allocate_nodes}):
            t.run(reserve, queue, 11)
        assert t.cpu.reg_read(R0) == 1 and t.unpack(queue + 8, '3I') == (0, 11, nodes)
        assert t.unpack(task + 0x24, '2I') == (handler | 1, 1)
        self.buffer_handle = word(t, task + 0x20)
        assert word(t, DRAIN_GROUP) != 0
        t.put(BUFFER_TCB + 0x2b, 'B', 1)
        select_task(t, wait, BUFFER_TCB)
        enter(t, service.s.task_loop, wait.parked, BUFFER_STACK, (task,))
        self._park_buffer()
        t.cpu.context_restore(before)
        select_task(t, wait, current)

    def _park_buffer(self):
        service = self.service
        t, wait = service.trace, service.wait
        self.buffer_wait = parked_wait(t, service.flags, self.buffer_handle, 1, 0x21, task=BUFFER_TCB)
        self.buffer_context = t.cpu.context_save()
        t.on_irq_stack(wait.unlock, wait.lock, thumb=False)

    def open(self):
        result = MovieMuxWorker.open(self)
        t = self.service.trace
        table = self.registration.platform_callbacks
        assert t.unpack(table, '6I') == self.pointers
        self.rows.append(dict(event='file opening', slot=self.slot, callbacks=self.pointers,
                              handle=word(t, self.slot), container=word(t, self.slot + 0x2c), **result))
        return result

    def run_ready(self):
        with code_hooks(self.service.trace, self.callbacks):
            MovieMuxWorker.run_ready(self)

    def run_fs(self):
        cache, copy, fill = {'C1.62': (0x1034aebc, 0x1054cbe4, 0x1054cc34),
                             'C1.70': (0x1034bde0, 0x105507a8, 0x105507f8)}[self.build]
        with code_hooks(self.service.trace, {**self.callbacks, cache: return_from_service,
                                            copy: self._dma_copy, fill: self._dma_fill}):
            self._run_file_workers()

    def _run_file_workers(self):
        service = self.service
        t, flags, wait = service.trace, service.flags, service.wait
        assert wait_state(t, flags, self.fs_wait)['state'] == 1
        context = self.fs_context
        for _ in range(32):
            select_task(t, wait, FS_TCB)
            t.cpu.context_restore(context)
            t.cpu.ctl_flush_tb()
            t.cpu.emu_start(wait.restore_wait, wait.parked, count=2_000_000)
            assert t.cpu.reg_read(PC) == wait.parked, (
                f'file task did not park (PC={t.cpu.reg_read(PC):#x}, '
                f'LR={t.cpu.reg_read(LR):#x}, CPSR={t.cpu.reg_read(CPSR):#x})')
            while t.unpack(FS_TCB + 0x2b, 'B') == (1,):
                # Immediately satisfied waits still use the original epilogue.
                assert flags.calls[-1][1] == WAIT
                t.advance(wait.parked, wait.parked + 4)
                t.advance(wait.parked + 4, wait.parked)
            _, action, args, _ = flags.calls[-1]
            handle, mask, mode, _ = args
            assert action == WAIT
            if (handle, mask, mode) == (self.fs_handle, 0xff003f, 0x21):
                self.park_fs()
                return
            assert (handle, mask, mode) == (word(t, DRAIN_GROUP), 1, 1)
            self._row('FS waits for drain', group=handle, mask=mask)
            drain = parked_wait(t, flags, handle, mask, mode, task=FS_TCB)
            context = t.cpu.context_save()
            t.on_irq_stack(wait.unlock, wait.lock, thumb=False)
            for _ in range(24):
                if wait_state(t, flags, drain)['state'] == 1:
                    break
                assert wait_state(t, flags, self.buffer_wait)['state'] == 1
                self._row('buffer worker ready', handler=BUFFER_WORKER[self.build][2],
                          group=self.buffer_handle, bits=word(t, self.buffer_wait['pattern_output']))
                select_task(t, wait, BUFFER_TCB)
                t.cpu.context_restore(self.buffer_context)
                t.advance(wait.restore_wait, wait.parked)
                while t.unpack(BUFFER_TCB + 0x2b, 'B') == (1,):
                    assert flags.calls[-1][1] == WAIT
                    t.advance(wait.parked, wait.parked + 4)
                    t.advance(wait.parked + 4, wait.parked)
                self._park_buffer()
            else:
                raise AssertionError('file buffers did not drain')
        raise AssertionError('file task did not return to its dispatch wait')

    def _dma_copy(self, cpu, pc, width, unused):
        dst, src, count = registers(cpu, R0, R1, R2)
        if count > 0x1000:
            cpu.mem_write(dst, bytes(cpu.mem_read(src, count)))
            self.rows.append(dict(event='modeled DMA copy', pc=pc, dst=dst, src=src, length=count))
            cpu.reg_write(R0, 1)
            return_from_service(cpu, pc, width, unused)

    def _dma_fill(self, cpu, pc, width, unused):
        value, dst, count = registers(cpu, R0, R1, R2)
        if count > 0x1000:
            assert 0 <= value < 256
            cpu.mem_write(dst, bytes([value]) * count)
            self.rows.append(dict(event='modeled DMA fill', pc=pc, dst=dst, value=value, length=count))
            cpu.reg_write(R0, 1)
            return_from_service(cpu, pc, width, unused)

    def _record(self, cpu, pc, event, result, **fields):
        caller = cpu.reg_read(LR) & ~1
        self._row(event, pc=pc, return_pc=caller, result=result, **fields)
        cpu.reg_write(R0, result & 0xffffffff)

    def _row(self, event, **fields):
        self.rows.append(dict(event=event, **fields))

    @property
    def extent(self):
        return 'media' if self.prefix is None else 'prefix'

    def _split(self, cpu, pc, width, unused):
        # The guest changes its backing descriptor, but not its movie handle.
        # The new file receives a header extent through ordinary guest writes.
        fd = self._check_handle(cpu)
        assert self.prefix is None
        position = os.lseek(fd, 0, os.SEEK_CUR)
        size = os.fstat(fd).st_size
        fields = dict(handle=GUEST_HANDLE, position=position, extent='media')
        try:
            self._fsync(fd, 'switch', fields)
            prefix_fd, prefix = tempfile.mkstemp(prefix='.movie-prefix-', dir=self.path.parent)
        except OSError as error:
            self._record(cpu, pc, 'split', -1, errno=error.errno, **fields)
        else:
            self.media_fd, self.fd = fd, prefix_fd
            self.prefix = Path(prefix)
            self._record(cpu, pc, 'split', GUEST_HANDLE, media_bytes=size, prefix_position=0, **fields)

    def _fsync(self, fd, boundary, fields):
        # Extra host durability check; the guest only requests buffer drain.
        fields = dict(fields, position=os.lseek(fd, 0, os.SEEK_CUR))
        try:
            os.fsync(fd)
        except OSError as error:
            self._row('flush', result=-1, errno=error.errno, boundary=boundary, host_only=True, **fields)
            raise
        self._row('flush', result=0, boundary=boundary, host_only=True, **fields)

    def _join(self, fd):
        # Native FS links the closed head extent to the old media extent.
        # Reproduce that byte layout without interpreting either extent.
        prefix = os.fstat(fd).st_size
        media = os.fstat(self.media_fd).st_size
        alignment = word(self.service.trace, self.slot + 0x50)
        assert alignment > 0 and prefix % alignment == 0
        assert prefix + media <= MAX_FILE_BYTES
        os.lseek(self.media_fd, 0, os.SEEK_SET)
        os.lseek(fd, prefix, os.SEEK_SET)
        copied = 0
        while copied < media:
            data = os.read(self.media_fd, min(1 << 20, media - copied))
            if not data:
                raise OSError(errno.EIO, 'media extent ended before its recorded size')
            remaining = memoryview(data)
            while remaining:
                n = os.write(fd, remaining)
                if n == 0:
                    raise OSError(errno.EIO, 'zero-length extent write')
                remaining = remaining[n:]
                copied += n
        self._row('extent join', handle=GUEST_HANDLE, position=prefix, requested=media, actual=copied,
                  alignment=alignment)

    def _open(self, cpu, pc, width, unused):
        addr, mode = registers(cpu, R0, R1)
        assert self.fd is None and mode == 1
        assert bytes(cpu.mem_read(addr, len(GUEST_NAME))) == GUEST_NAME
        try:
            self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        except OSError as error:
            self._record(cpu, pc, 'open', -1, guest_ptr=addr, mode=mode, errno=error.errno)
        else:
            self._record(cpu, pc, 'open', GUEST_HANDLE, guest_ptr=addr, mode=mode, position=0,
                         name=GUEST_NAME[:-1].decode(), handle=GUEST_HANDLE)

    def _check_handle(self, cpu):
        assert self.fd is not None and cpu.reg_read(R0) == GUEST_HANDLE
        return self.fd

    def _close(self, cpu, pc, width, unused):
        fd = self._check_handle(cpu)
        position = os.lseek(fd, 0, os.SEEK_CUR)
        fields = dict(handle=GUEST_HANDLE, position=position, extent=self.extent)
        try:
            if self.prefix is not None:
                self._join(fd)
                self._fsync(fd, 'close', fields)
                os.close(self.media_fd)
                self.media_fd = None
            os.close(fd)
            self.fd = None
            if self.prefix is not None:
                self.prefix.replace(self.path)
                self.prefix = None
        except OSError as error:
            self._record(cpu, pc, 'close', -1, errno=error.errno, **fields)
        else:
            self._record(cpu, pc, 'close', 0, **fields)

    def _write(self, cpu, pc, width, unused):
        fd = self._check_handle(cpu)
        _, addr, length, output = registers(cpu, R0, R1, R2, R3)
        position = os.lseek(fd, 0, os.SEEK_CUR)
        assert position + length <= MAX_FILE_BYTES, f'replay file exceeds {MAX_FILE_BYTES} bytes'
        data = bytes(cpu.mem_read(addr, length))
        fields = dict(handle=GUEST_HANDLE, position=position, requested=length, guest_ptr=addr,
                      sha256=sha256(data).hexdigest(), extent=self.extent)
        t = self.service.trace
        try:
            if self.fail and not self.failed:
                self.failed = True
                fields['fault'] = 'host read-only fd'
                fault_fd = os.open(self.path, os.O_RDONLY)
                try:
                    actual = os.write(fault_fd, data)
                finally:
                    os.close(fault_fd)
            else:
                actual = os.write(fd, data)
        except OSError as error:
            t.put(output, 'I', 0)
            self._record(cpu, pc, 'write', -1, actual=0, errno=error.errno, **fields)
        else:
            t.put(output, 'I', actual)
            self._record(cpu, pc, 'write', 0 if actual == length else -1, actual=actual, **fields)

    def _seek(self, cpu, pc, width, unused):
        fd = self._check_handle(cpu)
        _, _, low, high = registers(cpu, R0, R1, R2, R3)
        whence = word(self.service.trace, cpu.reg_read(SP))
        old = os.lseek(fd, 0, os.SEEK_CUR)
        target = int.from_bytes((low | high << 32).to_bytes(8, 'little'), 'little', signed=True)
        assert whence in (os.SEEK_SET, os.SEEK_CUR, os.SEEK_END)
        base = {os.SEEK_SET: 0, os.SEEK_CUR: old, os.SEEK_END: os.fstat(fd).st_size}[whence]
        assert base + target <= MAX_FILE_BYTES, f'replay file exceeds {MAX_FILE_BYTES} bytes'
        try:
            position = os.lseek(fd, target, whence)
        except OSError as error:
            self._record(cpu, pc, 'seek', -1, handle=GUEST_HANDLE, before=old, requested=target,
                         whence=whence, errno=error.errno)
        else:
            self._record(cpu, pc, 'seek', 0, handle=GUEST_HANDLE, before=old, requested=target,
                         whence=whence, position=position, extent=self.extent)

    def cleanup(self):
        """Close a host fd left open by an interrupted emulation, not a guest close."""
        for fd in (self.fd, self.media_fd):
            if fd is not None:
                os.close(fd)
        self.fd = self.media_fd = None
        if self.prefix is not None:
            self.prefix.unlink(missing_ok=True)
            self.prefix = None
