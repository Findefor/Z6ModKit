"""Offline stock DeviceState retry and movie event latch controls, not a boot."""
import argparse
from pathlib import Path
from typing import NamedTuple

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP

from movie_mode2_upper import SITES as UPPER
from trace_avc_profile_state import END, Input, _execute
from trace_display_notice import Notice, Scenario, SITES as DISPLAY


class Sites(NamedTuple):
    row: int
    bind: int
    write_row: int
    retry_slot: int
    start_timer: int
    stop_timer: int
    port: int
    signal: int
    owner_post: int
    vector: int
    event: int
    clock: int
    latch: int
    take5: int
    enter: int
    fence: int
    start: int
    subscriber: int
    after_event: int
    timestamp: int
    check_bit: int
    connect: int
    call: int
    take3: int
    prepare: int
    signal_call: int
    retry: int
    service_veto: int
    builder: int
    side_request: int


SITES = {
    'C1.70': Sites(0xc1819614, 0x102a7bcc, 0x10246f2a, 0xc209892c,
                   0x10248012, 0x10248018, 0x10626742, 0xc181c584,
                   0x10228bb6, 0xc18694b0, 0x104acc6a, 0x106317d4, 0xc201bea0,
                   0x10541d22, 0x10632aba, 0x104ae77a,
                   0x103ec0ca, 0xc1886150, 0x106b07bc, 0x1073a334,
                   0x1053ffcc, 0x10543c1a, 0x10543d10, 0x10541bc8,
                   0x104ad5de, 0x10637316, 0x1042fb79, 0xc181a6fc, 0x106bf32a, 0x1057f840),
    'C1.62': Sites(0xc18193b4, 0x102a7818, 0x10246dee, 0xc2095cec,
                   0x10247ed6, 0x10247edc, 0x10626bd2, 0xc181c324,
                   0x10228b0e, 0xc1869030, 0x106375b2, 0x10633438, 0xc20192c4,
                   0x1053e212, 0x1063471e, 0x104aaf7e,
                   0x103ed7ee, 0xc1885cd0, 0x106b34d8, 0x107377a4,
                   0x1053c4bc, 0x105400a2, 0x10540198, 0x1053e0b8,
                   0x10637f26, 0x1063b83e, 0x1042ec91, 0xc181a49c, 0x106c2046, 0x1057a060),
}


class Boundary(NamedTuple):
    row: int
    channel: int
    mode: int
    slot: tuple
    signals: tuple


def validate(build, rows, calls, outputs):
    """Distinguish a retained connection from an already posted event."""
    s = SITES[build]
    armed = (1, s.retry, DISPLAY[build].channel)
    held = [Boundary(r, 2, 0, armed, ()) for r in (6, 6, 7, 5, 0)]
    released = Boundary(0, 4, 1, (0, 0, 0), ((s.signal, 0x2000),))
    if rows != held + [released, released]:
        raise ValueError('unexpected retry, admission or duplicate wake')
    if calls != [(s.take3+0x9d, 1), (s.take5+0x53, 0), (s.call+5, 0)]:
        raise ValueError('wrong return site or fourth argument')
    if outputs != [(0, 3, 1), (0, 16, 0), (1, 16, 0)]:
        raise ValueError('wrong 3300, fallback input or +44')


class SliceComplete(Exception):
    """Stop the prior harness before its separately invoked output builder."""


class Request(Notice):
    def __init__(self, build, no_edge):
        super().__init__(build, Scenario(case=Input(samples=(0,)*4)) if no_edge else Scenario())
        self.s = SITES[build]
        self.no_edge = no_edge
        self.calls = []
        self.connects = []
        self.retries = []
        self.verdicts = []
        self.outputs = []
        self.store_sites = []
        self.side_calls = []

    def install(self, cpu, run, word, changes, watch):
        super().install(cpu, run, word, changes, watch)
        s, d = self.s, self.d
        self.cpu = cpu
        self.flags = []
        self.edges = []

        def observe(uc, pc, _width, _data):
            a, b = (uc.reg_read(UC_ARM_REG_R0+i) for i in range(2))
            if pc in (s.builder+0x8e, s.builder+0x94):
                self.store_sites.append(pc)
                return
            if pc == s.builder:
                assert uc.reg_read(UC_ARM_REG_LR) == s.builder+0x1e1
                return
            if pc == s.enter:
                assert self.regs()[:3] == (1, 1, 0)
                caller = self.word(uc.reg_read(UC_ARM_REG_SP)+0x24)
                self.calls.append((caller, self.regs()[3]))
                return
            if pc == s.retry-1:
                assert a == d.channel
                self.retries.append(word(s.row+0x108))
                return
            if pc == s.retry+0x19:
                self.verdicts.append(a)
                return
            if pc == s.connect:
                self.connects.append(uc.reg_read(UC_ARM_REG_LR))
                return
            if pc == s.event:
                self.edges.append(a)
                return
            if pc == s.side_request:
                self.side_calls.append(self.regs())
            if pc == s.port:
                assert (a, b) == (8, 1)
            if pc in (s.start_timer, s.stop_timer):
                assert a == s.retry_slot+0x24
            uc.reg_write(UC_ARM_REG_R0, 0)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

        for pc in (s.builder, s.enter, s.event, s.connect, s.start_timer, s.stop_timer, s.port,
                   s.clock, s.fence, s.timestamp, s.side_request, s.retry-1, s.retry+0x19,
                   s.builder+0x8e, s.builder+0x94):
            cpu.hook_add(UC_HOOK_CODE, observe, begin=pc, end=pc)
        # Bind just this row and populate its service with the CRT getter.
        run(s.bind, s.row, d.device)
        self.put(d.device+0x154, s.row)
        self.put(0xc1811e50, 1)
        self.put(0xc1811e60, 0x503)
        self.put(0xc1811e94, run(word(0xc1811e90) & ~1))
        self.put(s.signal, s.signal-4)
        self.app = word(0xc1811e94)
        # Select the existing CRT dispatch entry, uncontended resource count.
        cpu.mem_write(self.app+0x6c, bytes([1]))
        self.put(self.app-0x654, 0xffffffff)
        run(s.prepare, stop=s.prepare+6)
        assert word(s.signal+0x44) == s.event+1 and word(d.device+0xe8) == 0x10204e3d
        self.put(s.vector+12, word(d.device+0xe8))
        self.put(s.subscriber, word(s.signal+0x44))

        def flag(uc, pc, _width, _data):
            self.flags.append((uc.reg_read(UC_ARM_REG_R0+4), uc.reg_read(UC_ARM_REG_R0+5)))
        cpu.hook_add(UC_HOOK_CODE, flag, begin=s.signal_call, end=s.signal_call)
        run(s.start, s.vector, stop=s.after_event)
        assert self.edges == [0x0410003c] and word(s.latch+12) == 1
        self.consume(movie=True)
        assert word(s.latch+12) == 0

    def put(self, addr, value):
        self.cpu.mem_write(addr, value.to_bytes(4, 'little'))

    def state(self, value):
        self.run(self.s.write_row, self.s.row, value, stop=self.s.write_row+14)

    def snapshot(self):
        slot = self.s.retry_slot
        return Boundary(self.word(self.s.row+0x108), self.word(self.d.channel+0x21, 1),
                        self.word(self.mode), tuple(self.word(slot+p) for p in (0, 4, 8)),
                        tuple(self.flags))

    def regs(self):
        return tuple(self.cpu.reg_read(UC_ARM_REG_R0+i) for i in range(4))

    def consume(self, movie):
        # Only the RTOS wake is joined by hand; do not call the builder.
        s = self.s
        assert self.flags == [(s.signal, 0x80 if movie else 0x2000)]
        entry = s.check_bit-0x42 if movie else s.check_bit
        cursor = len(self.log)
        self.run(entry, regs={4: self.flags.pop()[1]}, stop=s.builder+0x98)
        mode = self.word(self.mode)
        events = self.log[cursor:]
        assert ['choice', mode, mode] in events
        assert [r for r in events if r[0] == 'second'] == [['second', 0]]*mode
        (fallback,) = [r[1] for r in events if r[0] == 'fallback']
        output = self.word(self.cpu.reg_read(UC_ARM_REG_R0+4)+0x44, 1)
        assert self.store_sites == [s.builder+(0x8e if output else 0x94)]
        self.store_sites.clear()
        self.outputs.append((mode, fallback, output))

    def movie(self):
        s, u = self.s, UPPER[self.build]
        before = self.snapshot()
        payload = END+0x4600
        start, stop = 0x0410003c, 0x0410003f

        def latch():
            return self.word(s.latch+12), self.word(s.latch+20)

        def owner(value, end):
            self.cpu.mem_write(self.d.status_cell, bytes([5]))
            self.put(payload, value)
            self.run(u.owner_receives, 0x0416001b, payload, stop=s.owner_post)
            handler, argument, size = self.regs()[:3]
            assert (handler, argument, size) == (u.owner_stage6+1, payload, 1)
            # One-byte owner queue hand-off. Optional +18 callback is absent.
            self.run(handler & ~1, argument, stop=end)

        assert latch() == (0, 0)
        owner(1, u.stage6_api)
        assert not self.flags and self.edges == [start] and latch() == (0, 0)
        assert self.word(self.d.status_cell, 1) == 5
        owner(0, s.after_event)
        assert self.edges == [start, stop] and latch() == (0, 1)
        assert self.word(self.d.status_cell, 1) == 6
        self.consume(movie=True)
        assert latch() == (0, 0)
        # Empty and wrong-mode reads both fall through, the latter consumes.
        self.run(s.take5, regs={5: 5}, stop=s.take5+0x62)
        owner(0, s.after_event)
        assert latch() == (0, 1) and self.flags == [(s.signal, 0x80)]
        self.run(s.take5, regs={5: 4}, stop=s.take5+0x62)
        self.flags.clear()
        assert latch() == (0, 0) and self.snapshot() == before and not self.connects

    def connection(self):
        s = self.s
        self.run(s.check_bit, regs={4: 0x80}, stop=s.check_bit+14)
        assert not self.connects
        # Independently exercise the *later* worker-side repost condition.
        assert self.word(self.app+0xd7, 1) == 0
        self.cpu.mem_write(self.app+0xd7, bytes([1]))
        mask = self.flags.pop()[1]
        self.run(s.check_bit, regs={4: mask}, stop=s.check_bit+14)
        assert self.flags == [(s.signal, mask)]
        self.cpu.mem_write(self.app+0xd7, bytes([0]))
        self.consume(movie=False)
        assert self.connects == [s.check_bit+15]*2

    def deliver(self):
        d = self.d
        self.state(6)
        if self.no_edge:
            self.movie()
            assert not self.pending and self.word(self.mode) == 0
            assert not any(r[0] in ('report', 'submit') for r in self.log)
            assert not self.side_calls
            raise SliceComplete([], self.calls, self.outputs)
        (ptr, packet), = self.pending
        self.pending.clear()
        assert packet[4:] == [0x2c, 0, 0]
        assert [self.word(ptr+4*i) for i in range(7)] == packet
        self.handler_input = ptr
        self.run(d.receive, ptr)
        rows = [self.snapshot()]
        self.movie()
        # Test states, not a reconstruction of wall time or task scheduling.
        cmd = END+0x4500
        self.put(cmd+16, 0x45)
        for state in (6, 7, 5):
            self.state(state)
            self.run(d.receive, cmd)
            rows.append(self.snapshot())
        assert not any(r[0] == 'check' for r in self.log)
        self.state(0)
        assert self.word(self.s.service_veto) == 0
        for veto in (1, 0, 0):
            self.put(self.s.service_veto, veto)
            self.run(d.receive, cmd)
            rows.append(self.snapshot())
        assert not self.pending and self.retries == [6, 7, 5, 0, 0]
        assert self.verdicts == [0, 0, 0, 0, 0, 1]
        assert [r[1] for r in self.log if r[0] == 'admit'] == [0, 1]
        assert [r[1:] for r in self.log if r[0] == 'submit'] == [[0x3300, 1, 1]]
        assert [r[1:] for r in self.log if r[0] == 'report'] == [[0x42061200, 1]]
        self.cpu.mem_write(self.d.status_cell, bytes([0]))
        self.connection()
        assert self.side_calls == [(16, 1, 0, 0)]
        raise SliceComplete(rows, self.calls, self.outputs)


def replay(image, build):
    def trial(no_edge):
        req = Request(build, no_edge)
        try:
            _execute(image, build, req.scenario.case, False, notice=req)
        except SliceComplete as result:
            return result.args
        raise AssertionError('missing slice boundary')

    rows, calls, outputs = trial(False)
    validate(build, rows, calls, outputs)
    assert trial(True) == ([], calls[:2], [(0, 3, 1)]*2)
    return rows, calls, outputs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    states, origins, records = replay(args.master.read_bytes(), args.build)
    print(args.build, 'PASS: row/channel/3300', [r[:3] for r in states],
          'START, STOP, connect:', [(hex(pc), arg) for pc, arg in origins],
          '3300/fallback/+44:', records)
