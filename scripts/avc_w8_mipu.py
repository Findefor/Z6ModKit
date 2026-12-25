"""Stock mode-6 MIPU requests and the pinned model's DRAM and LV paths."""

import ctypes as ct
from functools import lru_cache
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from unicorn import UC_HOOK_MEM_WRITE

from analyze_frame_producer import CFG
from avc_pixel_planes import digest
from avc_producer_config import SB
from check_frontend_model_writer import MODEL, MODEL_HASHES
from movie_iip_model import BUS
from trace_mipu_registration import STATE, activate_irq, bind_worker
from trace_mipu_wait import (
    MIPU, PC, LR, R0, R1, R4, R5, SET, SP, STACK, VIDEO, ensure_page, registers, word,
)

BASE = 0x20380000
W, H, STRIDE = 2012, 1130, 2016
RW, RH, PITCH = W + 8, H + 8, 3040
RAW = tuple(0x94000000 + i * 0x400000 for i in range(4))
FILL = b'\xf1'
# Secondary callback return, list constructor, ch0 START store.
PC_MAP = {'C1.62': (0x102e78ce, 0x102cc806, 0x1036b90c),
          'C1.70': (0x102e7bda, 0x102ccbba, 0x1036c108)}
META = 0x30400000  # upstream metadata, not surface memory


@lru_cache(maxsize=2)
def library(banked=False):
    sources = {}
    with TemporaryDirectory() as tmp:
        path = Path(tmp)
        for name, sha in MODEL_HASHES.items():
            if name == 'expeed6_sif.c':
                continue
            data = (MODEL / name).read_bytes()
            if digest(data) != sha:
                raise ValueError(f'wrong MIPU model: {name}')
            sources[name] = data
            (path / name).write_bytes(data)
        # Reuse the same bus shims and DMA guard; no replacement for FE,
        # job_run, stream_redevelop, planes_out, update or register decoding.
        header = Path(__file__).with_name('movie_iip_probe.c').read_bytes()
        (path / 'w8_bus.inc').write_bytes(header[:header.index(b'static char why')].replace(
            b'#include "iip_model.h"', b'#include "mipu_model.h"'))
        core, unit = sources['expeed6.c'], sources['expeed6_mipu.c']
        (path / 'w8_upstream.inc').write_bytes(b'\n'.join((
            core[core.index(b'#define RTOS_MEM_LO'):core.index(b'bool expeed6_fw_peek')],
            core[core.index(b'bool expeed6_dma_guard_ok'):core.index(b'#define STALL_N')],
            unit[unit.index(b'#define MIPU_BASE'):unit.index(b'#define TYPE_EXPEED6_MIPU')],
            unit[unit.index(b'struct Expeed6MipuState {'):unit.index(b'static const MemoryRegionOps')],
        )))
        dest = path / 'w8.so'
        subprocess.run(['cc', '-shared', '-std=c11', '-O2', '-fPIC', '-I', tmp,
                        Path(__file__).with_name('avc_w8_bank.c' if banked else 'avc_w8_probe.c'),
                        path / 'fe_model.c',
                        path / 'sensor_model.c', path / 'mipu_model.c', '-lm', '-o', dest], check=True)
        lib = ct.CDLL(str(dest))
    u, p = ct.c_uint32, ct.c_void_p
    lib.w8_init.argtypes = [BUS, BUS, p, u, u, u, p, p, p]
    lib.w8_init.restype = lib.w8_write.restype = None
    lib.w8_write.argtypes = [u, u]
    lib.w8_read.argtypes, lib.w8_read.restype = [u], u
    lib.w8_fire.argtypes = [ct.c_int, ct.c_float]
    return lib


# Constant within each Bayer cell. The two axes have independent marks;
# the letters and simulated gain distinguish the two scene inputs.
def scene(variant):
    glyph = {'A': (14, 17, 17, 31, 17, 17, 17), 'B': (30, 17, 17, 30, 17, 17, 30)}[variant]
    y, x = np.indices((RH // 2, RW // 2))
    cells = 32 + (x // 8 + 5 * (y // 8)) % 176
    cells[:32, :] = 40 + (x[:32, :] * 3 + y[:32, :] * 11) % 176
    cells[:, :32] = 40 + (x[:, :32] * 5 + y[:, :32] * 17) % 176
    cells[:3, :] = 64 + y[:3, :] * 8
    cells[:, :3] = 128 + x[:, :3] * 16
    cells[72:472, 282:682] = 20
    for r, mask in enumerate(glyph):
        for c in range(5):
            if mask & (16 >> c):
                cells[104+r*48:152+r*48, 362+c*48:410+c*48] = 236
    return (cells * 64).astype('<u2').repeat(2, 0).repeat(2, 1)


def raw14(variant):
    assert variant in ('A', 'B')
    data = scene(variant)
    return data if variant == 'A' else (data + 1008) // 2


def luminance(variant, x=4, y=4, *, width=W, height=H):
    # Unit site gains, identity primary, linear tone and Y=R.
    raw = raw14(variant)[y:y + height, x:x + width].astype(np.uint32)
    return ((255 * raw + 8192) // 16384).astype(np.uint8)


def target(variant):
    return luminance(variant)[:1080, :1920].tobytes()


def packed(variant):
    return pack12(raw14(variant))


def pack12(raw):
    """Independent expected bytes for the upstream 12-bit fixture."""
    data = raw // 4
    left, right = data[:, ::2], data[:, 1::2]
    rows = np.zeros((RH, PITCH), np.uint8)
    triples = rows[:, :RW*3//2].reshape(RH, -1, 3)
    triples[..., 0] = left
    triples[..., 1] = (left >> 8) | (right << 4)
    triples[..., 2] = right >> 4
    return rows.tobytes()


class Mipu:
    banked = False

    def __init__(self, r, *, raw_addresses=RAW, slots=None, shape=(W, H, STRIDE)):
        self.r, self.t, self.owner = r, r.t, r.src['owner']
        self.reg, self.m = r.reg, MIPU[r.build]
        self.peer_stop, self.pool_init, self.go = PC_MAP[r.build]
        self.writes, self.io, self.error = [], [], None
        self.status_at_write, self.refill_checks = [], 0
        self.raw_addresses = raw_addresses
        self.width, self.height, self.stride = shape
        slots = self.owner.slots if slots is None else slots
        self.pairs = [s['planes'] for s in slots]
        self.raw = scene('A')
        self.generations = []
        self.crop = {'zero_x': (0, 4), 'zero_y': (4, 0)}.get(r.case, (4, 4))
        self.callbacks = (BUS(self.read), BUS(self.write))
        self.lib = library(self.banked)
        knots = np.cumsum([0] + [1 << i for i, n in enumerate((8, 4, 4, 12, 8, 24, 16, 16, 112))
                                for _ in range(n)])
        tone = np.minimum(knots * 2, 32768).astype('<u2')
        gain = np.full(257, 4096, '<u2')
        assert len(tone) == 205 and knots[-1] == 32768
        self.lib.w8_init(*self.callbacks, self.raw.ctypes.data, RW, RH, PITCH,
                         (ct.c_uint32 * 4)(*raw_addresses), tone.ctypes.data, gain.ctypes.data)
        r.dev.lib.probe_peer.argtypes = [ct.c_void_p]
        r.dev.lib.probe_peer.restype = None
        r.dev.lib.probe_peer(self.lib.w8_peer)
        cpu = self.t.cpu
        for base in raw_addresses:
            assert (base & 4095) + RH * PITCH <= 0x400000
            cpu.mem_map(base & ~4095, 0x400000)
        for (y, c), slot in zip(self.pairs, slots):
            lo, hi = y & ~4095, (c + self.stride * (self.height // 2) + 4095) & ~4095
            assert c == y + self.stride * self.height and hi <= y + slot['span'][1]
            cpu.mem_map(lo, hi - lo)
            cpu.mem_write(lo, FILL * (hi - lo))
        for bank in (BASE, BASE + 0x40000):
            for page in range(bank, bank + 0x6000, 4096):
                ensure_page(self.t, page)
            cpu.hook_add(UC_HOOK_MEM_WRITE, self.store, begin=bank, end=bank+0x5fff)

    def store(self, cpu, action, addr, width, value, unused):
        assert width == 4 and addr % 4 == 0
        self.writes.append((cpu.reg_read(PC), addr - BASE, value))
        self.lib.w8_write(addr - BASE, value)

    def read(self, _, address, out, length):
        try:
            assert self.raw_addresses[0] <= address < self.raw_addresses[0] + RH * PITCH and length == PITCH
            self.io.append(('R', address, length))
            ct.memmove(out, bytes(self.t.cpu.mem_read(address, length)), length)
        except Exception as error:
            self.error = error
            ct.memset(out, 0, length)

    def write(self, _, address, data, length):
        try:
            if not self.io:
                self.status_at_write.append(self.lib.w8_read(0x24))
            if address in self.raw_addresses:
                assert length == RH * PITCH
            else:
                assert length == self.width and any(base <= address < base + rows * self.stride and
                    (address - base) % self.stride == 0
                    for pair in self.pairs for base, rows in zip(pair, (self.height, self.height // 2)))
            self.io.append(('W', address, length))
            self.t.cpu.mem_write(address, ct.string_at(data, length))
        except Exception as error:
            self.error = error

    def receive(self, task, stack):
        t, cpu = self.t, self.t.cpu
        queue, packet = registers(cpu, R0, R1)
        cpu.reg_write(SP, stack)
        cpu.reg_write(R0, task)
        t.advance(self.reg.task_receive, self.reg.os_receive, thumb=True)
        assert cpu.reg_read(R0) == queue
        t.put(cpu.reg_read(R1), 'I', packet)
        return cpu.reg_read(LR)

    def configure(self, frame, arg, *, return_to_mailbox=False):
        t, cpu, reg = self.t, self.t.cpu, self.reg
        self.task = bind_worker(t, reg, self.m, 0)
        peer = bind_worker(t, reg, self.m, 1)
        activate_irq(t, self.m, 0)
        req = reg.configuration
        cpu.mem_map(META, 0x4000)
        # A zero calibration page for the bounded serializer lookup at
        # 0xE0D40, not a sensor read or an inferred camera calibration.
        for addr in (req, req + 0x390, 0xe0d40, 0x0428700c):
            ensure_page(t, addr)
        # A powered board and storage for the three platform services.
        # Run the actual device initialization, including the peer handshake.
        t.put(0x0428700c, 'I', 1)
        for i, index in enumerate((0xe8, 0x156, 0x152)):
            t.put(word(t, reg.device_lookup + 8) + index*4, 'I', META + 0x2000 + i*256)
        t.run(t.s.clear + 0x4e, self.task + 0x14c, META + 0x3000)
        event = word(t, self.task + 0x14c)
        assert event and not self.r.flags.bits(event)
        # Upstream raw queue and orthogonal output #0. Neither is W8.
        t.put(frame + 0x64, 'I', 1)
        t.put(frame + 0x12c, 'I', META)
        with self.owner.services():
            t.run(self.pool_init, META, 2, 8)
            for i, base in enumerate(self.raw_addresses):
                obj = META + 0x1000 + i * 0x100
                t.put(obj + 0x24, 'BB7HI', 2, 0, PITCH, RW, RH, RW, RH, 0, 0, base)
                for lane in (0x90, 0xb0):
                    t.run(self.owner.surface.list_push, META + lane, obj)
        for i in range(2):
            obj = META + 0x1800 + 0x100*i
            t.put(obj + 4, 'I', obj + 0x80)
            t.put(obj + 0x80, 'I', 0x9b000000 + i*0x400000)
            t.run(VIDEO[self.r.build].input_surface, obj, CFG, 0x1f)
            t.put(self.owner.static + 0x88 + i*4, 'I', obj)
        self.isp_inputs(CFG + 0x93c)
        pending = self.owner.members(0x70)
        assert pending == self.owner.members(0x90) and len(pending) == 4
        with self.owner.services():
            t.run(reg.caller - 22, stop=reg.caller - 12, regs=((R4, frame), (SB, arg)))
        assert cpu.reg_read(R0) == 1 and word(t, req + 4) == 4
        assert t.unpack(req + 8, '4I') == tuple(META + 0x1000 + i*0x100 for i in range(4))
        assert self.owner.members(0x90) == pending and not self.owner.members(0x70)
        self.copies = []
        for i, obj in enumerate(pending):
            dest = req + 0x1ac + i * 0x68
            assert cpu.mem_read(dest, 0x68) == cpu.mem_read(obj, 0x68)
            self.copies.append(dict(record=dest, object=obj, planes=t.unpack(dest+0x2c, '2I')))
        # Serializer and task send, including the native conversion of the
        # first W8 descriptor's active height, width and crop.
        original = req + 0x1ac + 0x26
        assert t.unpack(original, '2H') == (4, 4)
        if self.crop != (4, 4):
            # Counterfactual request metadata only. Never change the object
            # or the IIP subscriber's copy, nor the output memory or MMIO.
            t.put(original, '2H', *self.crop)
        t.advance(reg.caller - 12, reg.os_send, thumb=True)
        packet = cpu.reg_read(R1)
        assert t.unpack(packet + 0x10, '3I') == (0x42190802, reg.request_base + 0x2c, req)
        self.config_packet = t.unpack(packet, '7I')
        lr = self.receive(self.task, STACK)
        if return_to_mailbox:
            t.advance(lr, reg.os_receive, thumb=True)
            self.peer_event = None
            assert not self.io
        else:
            t.advance(lr, reg.os_send, thumb=True)
            state = cpu.context_save()
            assert word(t, cpu.reg_read(R1) + 0x10) == 0x42190810
            lr = self.receive(peer, STACK - 0x1000)
            t.advance(lr, self.peer_stop, thumb=True)
            assert self.r.flags.bits(event) == 2
            self.peer_event = event
            cpu.context_restore(state)
            t.advance(cpu.reg_read(LR), self.m.image_event, thumb=True)
            assert cpu.reg_read(R0) == 0x42190802
        assert not self.r.flags.bits(event) and word(t, STATE + 0x20) == 1
        self.check_configuration()
        self.registers = [row for row in self.writes if row[1] in (
            0x48, 0xa0, 0x300, 0x30c, 0x310, 0x314, 0x318, 0x31c, 0x400, 0x40c,
            0x488, 0x48c, 0x490, 0x494, 0x498, 0x49c, 0x4a0, 0x4a4, 0x4c8)]

    def isp_inputs(self, isp):
        t = self.t
        for off in (0x184, 0x18a, 0x190, 0x196):
            t.put(isp + off, 'H', 256)
        t.put(isp + 0x2b8, '9H', 1024, 0, 0, 0, 1024, 0, 0, 0, 1024)
        t.put(isp + 0x2cc, 'H', 512)
        t.put(isp + 0x352, 'H', 256)

    def check_configuration(self):
        read = self.lib.w8_read
        assert read(0x48) == (RW << 16 | RH)
        self.check_isp(read)
        for i, row in enumerate(self.copies):
            assert (read(0x488+4*i), read(0x498+4*i)) == row['planes']
            assert read(0x310+4*i) == self.raw_addresses[i]
        assert read(0xa0) == 3 and read(0x300) == 2 and read(0x30c) == PITCH
        x, y = self.crop
        assert read(0x400) == (y << 16 | self.height) and read(0x40c) == (self.width << 16 | x)
        assert read(0x4c8) == self.stride
        assert not any(off == 8 and val & 1 for _, off, val in self.writes)

    def check_isp(self, read):
        assert [read(off) for off in (0x708, 0x70c, 0xb00, 0xb64, 0xbac)] == [
            0x01000100, 0x01000100, 1024, 512, 256]

    def start(self):
        t, cpu = self.t, self.t.cpu
        assert cpu.reg_read(PC) == self.reg.caller + 0x1f0
        t.advance(cpu.reg_read(PC), self.reg.os_send, thumb=True)
        packet = cpu.reg_read(R1)
        assert t.unpack(packet + 8, '5I') == (packet, self.m.image_event | 1, 0x42190803, 0, 0)
        self.start_packet = t.unpack(packet, '7I')
        self.resume_sender()
        lr = self.receive(self.task, STACK)
        t.advance(lr, self.go + 2, thumb=True)
        assert self.writes[-2:] == [(self.go - 12, 0x10, 1), (self.go, 8, 1)]
        assert self.lib.w8_fire(1, 1) == 1
        assert self.lib.w8_generation() == 1 and not self.error
        self.job = dict(traffic=self.check_bus('job'), surfaces=self.surfaces('A', first_only=True))
        assert self.status_at_write == [0]

    def resume_sender(self):
        """The original #26 control stops the sender at OS send."""

    def check_bus(self, stage, *, expected_raw=None):
        """Check every transaction, not just first addresses or surface hashes."""
        width, height, stride = self.width, self.height, self.stride
        y, c = self.pairs[0]
        rows = [('R', self.raw_addresses[0] + (i + self.crop[1]) * PITCH, PITCH) for i in range(height)]
        expected = []
        if stage in ('job', 'change'):
            expected.extend(('W', addr, RH * PITCH) for addr in self.raw_addresses)
        if stage == 'job':
            for i in range(height // 2):
                expected.extend(rows[2*i:2*i+2])
                expected.extend([('W', y + 2*i*stride, width), ('W', y + (2*i+1)*stride, width),
                                 ('W', c + i*stride, width)])
        if stage in ('job', 'change'):
            expected.extend(rows)  # model's separate retained LV develop
            raw = expected_raw if expected_raw is not None else packed('B' if stage == 'change' else 'A')
            assert all(self.t.cpu.mem_read(addr, len(raw)) == raw for addr in self.raw_addresses)
        if stage in ('first', 'change'):
            for y, c in self.pairs:
                for i in range(height):
                    expected.append(('W', y + i*stride, width))
                    if i < height // 2:
                        expected.append(('W', c + i*stride, width))
        assert self.io == expected, (stage, len(self.io), len(expected))
        return dict(stage=stage, reads=sum(op == 'R' for op, *_ in expected),
                    writes=sum(op == 'W' for op, *_ in expected),
                    sha256=digest(repr(expected).encode('ascii')))

    def surfaces(self, variant, *, first_only=False):
        width, height, stride = self.width, self.height, self.stride
        expected = luminance(variant, *self.crop, width=width, height=height).tobytes()
        results = []
        for i, (ya, ca) in enumerate(self.pairs):
            hashes = []
            for base, rows, payload in ((ya, height, expected), (ca, height//2, b'\x80' * (width*height//2))):
                data = self.t.cpu.mem_read(base, stride * rows)
                plane = np.frombuffer(data, np.uint8).reshape(rows, stride)
                active = plane[:, :width].tobytes()
                assert active == (FILL * len(payload) if first_only and i else payload)
                assert plane[:, width:].tobytes() == FILL * ((stride-width) * rows)
                hashes.append(digest(active))
            results.append(dict(pair=(ya, ca), y=hashes[0], c=hashes[1]))
        return results

    def tick(self, n):
        t, r = self.t, self.r
        self.io.clear()
        if n == 61:
            self.raw[:] = scene('B')
        # The unchanged-key control presents scene B too, but the upstream
        # FE cache does not include scene pixels in its key.
        change = n >= 61 and r.case != 'same_key'
        stage = 'first' if n == 1 else 'change' if n == 61 and change else 'steady'
        assert self.lib.w8_fire(0, 0.5 if change else 1) == 1
        if self.error:
            raise self.error
        traffic = self.check_bus(stage)
        generation = self.lib.w8_generation()
        assert generation == 1 + change
        status, sets = self.notify(n)
        if n in (1, 60, 61, 120):
            variant = 'B' if change else 'A'
            self.generations.append(dict(n=n, generation=generation, gain=0.5 if change else 1,
                scene=digest(self.raw.tobytes()), raw=digest(packed(variant)), status=status,
                counter=n, sets=sets, traffic=traffic, surfaces=self.surfaces(variant),
                before_avc_frames=r.avc.frames, before_iip_peer_hits=self.lib.w8_hits()))

    def notify(self, n):
        t, r = self.t, self.r
        status = self.lib.w8_read(0x24)
        assert status == 0x1000
        before = len(r.flags.calls)
        t.put(BASE + 0x24, 'I', status)
        t.on_irq_stack(self.m.irq[0])
        sets = [(args[0], args[1]) for _, op, args, _ in r.flags.calls[before:] if op == SET]
        assert self.lib.w8_read(0x24) == 0 and word(t, self.m.counter) == n
        assert (r.group, 0x400000) in sets and not word(t, self.reg.handler_context + 0x8c)
        if n % 4 == 0:
            # Inspect the actual two-instruction MIPU refill predicate.
            # Do not drain +70 on the separate IIP bank event.
            gate = 0x10269e98 if r.build == 'C1.62' else 0x10269fd4
            context = t.cpu.context_save()
            t.run(gate, stop=gate + 0x32, regs=((R5, self.owner.static),))
            assert t.cpu.reg_read(R0) == 0
            self.refill_checks += 1
            t.cpu.context_restore(context)
        return status, sets

    def report(self):
        assert self.refill_checks == 30
        assert [pc for pc, off, val in self.writes if off == 8 and val & 1] == [self.go]
        return dict(copies=self.copies, config_packet=self.config_packet,
                    peer_42190810_ack_handle=self.peer_event, registers_pc_offset_value=self.registers,
                    start_packet=self.start_packet, go_store=self.go, crop=self.crop,
                    raw_shape=(RW, RH, PITCH), w8_shape=(self.width, self.height, self.stride),
                    job=self.job, observations=self.generations, successful_lv_queries=self.lib.w8_hits(),
                    status_at_first_write_per_nonempty_callback=self.status_at_write)
