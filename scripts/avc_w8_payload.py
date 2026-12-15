"""Observe the first F12 request and its signed-table inputs, without a peer reply."""

from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
from typing import NamedTuple

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

from analyze_frame_producer import BASE
from trace_card_avc import CAPTURE
from trace_mipu_wait import LR, PC, R0, R1, R2, SP, code_hooks, registers, word
from trace_resource50 import SITES as RESOURCE50


class Sites(NamedTuple):
    envelope: int
    graph_call: int
    prepare: int
    pack: int
    sender: int
    table_load: int
    table_mapped: int
    rows: int
    program_transfer: int
    program_literal: int


SITES = {
    'C1.62': Sites(0xc2372880, 0x10269a0c, 0x102b8084, 0x102b7e46, 0x10244618,
                   0x102ff96c, 0x102ff978, 0xc2372e80, 0x102445de, 0x102446a8),
    'C1.70': Sites(0xc2375500, 0x10269b48, 0x102b8438, 0x102b81fa, 0x10244754,
                   0x103001a4, 0x103001b0, 0xc2375b00, 0x1024471a, 0x102447e4),
}
TABLE_BASE = 0x15e00000
TABLE_OFFSET = 0x11fde0
TABLE = TABLE_BASE + TABLE_OFFSET
BACKING = 0xc7f00000
TABLE_SIZE = 0x168
ENVELOPE_SIZE = 0x5e8
ROWS_SIZE = 0x1500
# Synthetic negative signed byte and halfword, or a marker just past the table.
MARKS = ((0, b'\x81'), (0x90, b'\x23\x81'))
OUTSIDE = ((TABLE_SIZE, b'\x81'),)


class Payload:
    """Track the pre-SEND publication; an explicit marker control only changes table bytes."""

    def __init__(self, replay, *, marked=False):
        self.t, self.s, self.post = replay.t, SITES[replay.build], replay.route.post
        self.capture, self.resource = CAPTURE[replay.build], RESOURCE50[replay.build]
        self.marked = marked
        self.writes, self.loads, self.stores = [], [], []
        self.command_writes = []
        self.launch = []
        self.visits = {}
        self.record = None

    def __enter__(self):
        s = self.s
        self.stack = ExitStack()
        sites = dict.fromkeys((s.graph_call, s.prepare, s.pack, s.sender, s.program_transfer,
                               s.table_load+4, self.resource.setter_store), self._entry)
        command = dict.fromkeys((s.sender+0x28, s.sender+0x2c, s.sender+0x30), self._write_command)
        self.stack.enter_context(code_hooks(self.t, {
            **sites, **command, s.table_load: self._table_base, s.table_mapped: self._table_mapped,
            self.post: self._posted,
        }))
        cpu = self.t.cpu
        for kind, observer, begin, length in (
            (UC_HOOK_MEM_WRITE, self._write, s.envelope, ENVELOPE_SIZE),
            (UC_HOOK_MEM_READ, self._read_table, TABLE, TABLE_SIZE + 1),
            (UC_HOOK_MEM_WRITE, self._write_row, s.rows, ROWS_SIZE),
            (UC_HOOK_MEM_WRITE, self._write_launch, 0x24060014, 4),
        ):
            hook = cpu.hook_add(kind, observer, begin=begin, end=begin + length - 1)
            self.stack.callback(cpu.hook_del, hook)
        return self

    def __exit__(self, *exc):
        return self.stack.__exit__(*exc)

    def report(self):
        return self.record

    def _entry(self, cpu, pc, width, unused):
        self.visits.setdefault(pc, registers(cpu, R0, R1, R2, LR))

    def _table_base(self, cpu, pc, width, unused):
        if self.record is None:
            self.table_source = cpu.reg_read(R0) + 0x14
            assert self.table_source == self.capture.field and word(self.t, self.table_source) == BACKING

    def _table_mapped(self, cpu, pc, width, unused):
        if self.record is not None:
            return
        assert self.visits[self.s.table_load+4][0] == BACKING + TABLE_OFFSET
        assert cpu.reg_read(R0) == TABLE
        self.table_cache_length = cpu.reg_read(R1)
        self.marks = OUTSIDE if self.marked == 'outside' else MARKS if self.marked is True else ()
        assert not any(cpu.mem_read(TABLE, TABLE_SIZE + 1))
        for offset, marker in self.marks:
            cpu.mem_write(TABLE + offset, marker)

    def _write(self, cpu, kind, address, width, value, unused):
        if self.record is None:
            self.writes.append((cpu.reg_read(PC), address, width))

    def _write_command(self, cpu, pc, width, unused):
        if self.record is not None:
            return
        offset, size, reg = {0x28: (4, 4, R1), 0x2c: (8, 4, R1), 0x30: (0, 1, R0)}[pc-self.s.sender]
        self.command_writes.append((pc, cpu.reg_read(SP)+offset, size, cpu.reg_read(reg)))

    def _write_launch(self, cpu, kind, address, width, value, unused):
        if self.record is None:
            self.launch.append((cpu.reg_read(PC), address, width, value))

    def _read_table(self, cpu, kind, address, width, value, unused):
        if self.record is None:
            raw = cpu.mem_read(address, width)
            self.loads.append((cpu.reg_read(PC), address, width, int.from_bytes(raw, 'little', signed=True)))

    def _write_row(self, cpu, kind, address, width, value, unused):
        if self.record is None:
            self.stores.append((cpu.reg_read(PC), address, width, value & 0xffffffff))

    def _program(self, cpu):
        transfer = self.s.program_transfer
        size_cell, start, destination, launch_value = self.t.unpack(self.s.program_literal, '4I')
        size = word(self.t, size_cell)
        assert size_cell == start + size and destination == 0x80300000 and size == 0x27800
        assert [x[1:] for x in self.launch] == [(0x24060014, 4, launch_value)]
        return dict(transfer=transfer, start=start, offset=start-BASE, launch=self.launch,
                    destination=destination, size=size, sha256=sha256(cpu.mem_read(start, size)).hexdigest(),
                    transfer_seen=transfer in self.visits)

    def _rows(self):
        s = self.s
        # Six groups, 21 rows of ten int32 slots: this path updates the first
        # two slots in each group. The other eight slots are not table reads.
        expected = []
        for source_index in range(12):
            group, slot = divmod(source_index, 2)
            for row in range(21):
                address = s.rows + group*0x380 + row*0x28 + slot*4
                width = 1 if row < 12 else 2
                offset = 12*row + source_index if width == 1 else 0x90 + 24*(row-12) + 2*source_index
                expected.append((TABLE + offset, width, address))
        assert len(self.loads) == len(self.stores) == len(expected)
        changed = []
        for load, store, (source, width, dest) in zip(self.loads, self.stores, expected):
            assert load[1:3] == (source, width) and store[1:3] == (dest, 4)
            assert load[3] & 0xffffffff == store[3] == word(self.t, dest)
            if load[3]:
                changed.append((source, dest, load[0], store[0]))
        assert [addr - TABLE for addr, *_ in changed] == [off for off, _ in self.marks if off < TABLE_SIZE]
        return changed

    def _posted(self, cpu, pc, width, unused):
        if self.record is not None:
            return
        t, s = self.t, self.s
        base = s.envelope + 12
        envelope, _, _, _ = self.visits[s.sender]
        assert envelope == s.envelope + 4
        assert word(t, envelope-4) == 1 and t.unpack(envelope, 'B')[0] == 0
        assert word(t, envelope+4) == base
        port, command_buf = registers(cpu, R0, R1)
        assert t.unpack(command_buf, '3I') == (2, 0, base)
        assert [(a-command_buf, n, v) for _, a, n, v in self.command_writes] == [
            (4, 4, 0), (8, 4, base), (0, 1, 2)]
        source, full, _, caller = self.visits[s.prepare]
        pack_source, second_pass, target, _ = self.visits[s.pack]
        descriptor, _, frame, extra = t.unpack(source, '4I')
        assert caller & ~1 == s.graph_call+4
        assert self.visits[s.graph_call][:2] == (source, full)
        assert full == 1 and not second_pass and target == base and source == pack_source
        assert word(t, frame) == 12 and word(t, frame+0x68) == descriptor
        rows = t.unpack(base+0x50c, '21I')
        assert rows == tuple(s.rows+i*0x28 for i in range(21))
        changed = self._rows()
        writes = [(p, addr-base, size) for p, addr, size in self.writes if addr >= base]
        assert not any(offset == 8 for _, offset, _ in writes)
        resource_row = word(t, self.capture.table_literal) + 0x50*0x1c
        assert t.unpack(resource_row, '7I') == (0x50, 0, BACKING, 0x168000, 0, 0x20, 0)
        assert self.visits[self.resource.setter_store][0] == BACKING
        backing = cpu.mem_read(BACKING + TABLE_OFFSET, TABLE_SIZE+1)
        assert not any(backing)  # this bench does not alias the two mapped ranges
        self.record = dict(
            post=pc, port=port, command_buffer=command_buf, sender=s.sender,
            command_stores=[(p, a, n) for p, a, n, _ in self.command_writes],
            envelope=s.envelope, envelope_stores=[(p, addr, n) for p, addr, n in self.writes if addr < base],
            call=s.graph_call, prepare=s.prepare, pack=s.pack, pack_source=source, frame=frame,
            raw_descriptor=descriptor, config=word(t, frame+0x144), extra=extra,
            payload=dict(address=base, size=ENVELOPE_SIZE-12, reuse_status_load=s.prepare+0x5c,
                         status_slot=base+8, store_count=len(writes), store_sites=len({p for p, _, _ in writes}),
                         write_end=max(offset+size for _, offset, size in writes),
                         sha256=sha256(cpu.mem_read(base, ENVELOPE_SIZE-12)).hexdigest(),
                         parameter_row=word(t, base), inline_parameters=word(t, base+4),
                         rows_pointer_array=base+0x50c, first_row=rows[0], row_count=len(rows)),
            table=dict(resource=resource_row, resource_setter=self.resource.setter_store, source_cell=self.table_source,
                       backing=BACKING, backing_address=BACKING+TABLE_OFFSET, alias_base=TABLE_BASE,
                       offset=TABLE_OFFSET, address=TABLE,
                       size=TABLE_SIZE, cache_size=self.table_cache_length,
                       sha256=sha256(cpu.mem_read(TABLE, TABLE_SIZE)).hexdigest(),
                       reads=len(self.loads), widths=sorted(Counter(x[2] for x in self.loads).items()),
                       first=self.loads[0][:3], last=self.loads[-1][:3],
                       rows_span=ROWS_SIZE, rows_sha256=sha256(cpu.mem_read(s.rows, ROWS_SIZE)).hexdigest(),
                       markers=[TABLE+offset for offset, _ in self.marks], changed=changed),
            program=self._program(cpu))
