"""Exercise the stock HDMI first-block boundary, not a simultaneous recording.

Baseline: b07f9469bc64d0ab92126c3760d50a9f463cfefd, display/profile slices
and C1.70 HPD-only board trace. Here DDC byte responses, IRQ 0x84 scheduling,
event set/clear/wait, setup services and report delivery are modeled by the
host. Mask 16 never becomes ready; the original caller ignores its result.
The mask-2 wait returns ready only on a signal from the native callback.
This is not a DDC electrical model, successful link, or full-board boot.
"""
import argparse
import hashlib
import json
from pathlib import Path
from typing import NamedTuple

from analyze_frame_producer import BUILDS
from check_w8_selector import LAYOUT
from check_w8_selector_input import MAP, sites as builder_sites
from fw_inspect import BASE
from run_w8_full_movie import CELLS
from trace_nlog_control import SITES as PICTURE

from unicorn import (Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_MODE_THUMB,
                     UC_PROT_EXEC, UC_PROT_READ)
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP

RAM, END, MSG, CTL, STACK = 0xc1800000, 0xb000000, 0xb002000, 0xb003000, 0xb00e000
PIN, COMMAND, IRQ_PENDING, IRQ_STATUS = 0x2016c010, 0x2017f810, 0x201605c0, 0x20160414
REPORT, NOTICE = 0x4206101e, 0x42061200
FORMAT_REQUEST = ((0x161e, 1), (0x1620, 4), (0x1624, 0))


class Sites(NamedTuple):
    init: int
    monitor: int
    dispatch: int
    handler: int
    sink_class: int
    resources: int
    sleep: int
    alloc: int
    send: int
    irq_init: int
    irq_register: int
    irq: int
    wait: int
    signal: int
    clear: int
    after_wait: int
    completion: int
    parser: tuple
    schedule: int
    dirty: int
    service: int
    settings: int
    stubs: tuple


SITES = {
    'C1.70': Sites(
        0x104db3b4, 0x10471bd6, 0x104dac72, 0x104dfb4a, 0xc1d01800,
        0x103a2884, 0x103dec94, 0x1034c1f0, 0x103d651c,
        0x10481a50, 0x103a2922, 0x10481968, 0x1035d3be, 0x1035d374, 0x1035d37a,
        0x10471ac8, 0x10471cd2, (0x10483690, 0x104836b8),
        0x10353c02, 0x1034cec8, 0xc18680d8, 0xc1866cd4,
        (0x1035d1d6, 0x1035d1ba, 0x1035d1c0, 0x103c1a1a, 0x103c1a06,
         0x1037190e, 0x1035d382, 0x10388a06, 0x10388a08, 0x103b2936, 0x103b2938,
         0x104817be, 0x10481768, 0x10481c0e, 0x10481c4e, 0x1034c23e,
         0x1035d32a, 0x103a286e)),
    'C1.62': Sites(
        0x104d7ac4, 0x10470d02, 0x104d7382, 0x104dc25a, 0xc1cfed80,
        0x103a1b58, 0x103dddbc, 0x1034b2cc, 0x103d56ec,
        0x10480b80, 0x103a1bf6, 0x10480a98, 0x1035c466, 0x1035c41c, 0x1035c422,
        0x10470bf4, 0x10470dfe, (0x104827c0, 0x104827e8),
        0x10352cca, 0x1034bfa4, 0xc1867c60, 0xc186685c,
        (0x1035c27e, 0x1035c262, 0x1035c268, 0x103c0c7e, 0x103c0c6a,
         0x10371112, 0x1035c42a, 0x10387cf2, 0x10387cf4, 0x103b1bda, 0x103b1bdc,
         0x104808ee, 0x10480898, 0x10480d3e, 0x10480d7e, 0x1034b31a,
         0x1035c3d2, 0x103a1b42)),
}


class Input(NamedTuple):
    high_samples: int = 4
    maximum_bytes: int = 256
    irq_status: int = 2
    cta_422: bool = True
    deliver_report: bool = True
    depth: int = 0
    request: int = 0


CASES = {
    'response': Input(),
    'no_irq': Input(maximum_bytes=0),
    'partial': Input(maximum_bytes=120),
    'no_extension': Input(maximum_bytes=128),
    'controller_error': Input(irq_status=1),
    'three_samples': Input(high_samples=3),
    'other_class': Input(cta_422=False),
    'queued': Input(deliver_report=False),
    'nlog': Input(request=1),
    'eight_bit': Input(depth=1),
}


def edid(cta_422):
    """Two checksum-balanced synthetic blocks; CTA VIC 34 is an input, not a wire mode."""
    base, extension = bytearray(128), bytearray(128)
    base[:8] = bytes.fromhex('00ffffffffffff00')
    base[18:21] = bytes((1, 4, 0x80))
    base[126] = 1
    extension[:12] = bytes((2, 3, 12, 0x10 if cta_422 else 0, 0x41, 34, 0x65, 3, 12, 0, 16, 0))
    for block in (base, extension):
        block[127] = -sum(block) % 256
    return bytes(base + extension)


class Replay:
    def __init__(self, build, image, case, *, cpu=None):
        if hashlib.sha256(image).hexdigest() != BUILDS[build][0]:
            raise ValueError(f'{build}: wrong EG master')
        s = self.s = SITES[build]
        self.case = case
        self.build = build
        self.profile, self.changed, self.rule_inputs = [], [], []
        self.source = builder_sites(build)
        self.payload = edid(case.cta_422)
        self.samples = [2] * case.high_samples
        self.commands, self.bursts, self.callbacks, self.waits, self.blocks = [], [], [], [], []
        self.parsed, self.pending, self.reports, self.notices = [], [], [], []
        self.timeline = []
        self.events, self.irqs = {}, {}
        self.waiting = False
        standalone = cpu is None
        self.cpu = cpu if cpu is not None else Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        cpu = self.cpu
        self.hooks = []
        if standalone:
            size = (len(image) + 4095) & ~4095
            cpu.mem_map(BASE, size)
            cpu.mem_write(BASE, image)
            cpu.mem_protect(BASE, size, UC_PROT_READ | UC_PROT_EXEC)
        else:
            assert hashlib.sha256(cpu.mem_read(BASE, len(image))).hexdigest() == BUILDS[build][0]
        # Leave the separately initialized card-template scatter region alone.
        self.map_gaps(RAM, (self.word(0x10034024) & ~4095) - RAM)
        cpu.mem_map(END, 0x10000)
        for page in (PIN, COMMAND, IRQ_PENDING):
            self.map_gaps(page & ~4095, 4096)
        src, dst, length, copy = (self.word(0x10034000 + off) for off in (0, 4, 8, 12))
        assert dst == RAM and copy == 0x1002006c
        if standalone:
            cpu.mem_write(dst, image[src - BASE:src - BASE + length])
        else:
            # Use after the caller has executed the initial scatter copy.
            assert self.word(0xc1808084) == MAP[build][-1]
        self.obj = self.word(0xc1808084)
        self.driver = self.word(s.irq + 0x20c) + 0x1c
        assert self.driver == 0xc18012a8
        for pc in (*s.stubs, s.resources, s.sleep, s.alloc, s.send, s.irq_register, s.wait,
                   s.signal, s.clear, s.after_wait, s.completion, *s.parser, END + 4,
                   END + 8, 0x10100ee0, LAYOUT[build][2], self.source['profile'], 0x101005dc):
            self.hooks.append(cpu.hook_add(UC_HOOK_CODE, self.hook, begin=pc, end=pc))
        self.hooks.append(cpu.hook_add(UC_HOOK_MEM_WRITE, self.command, begin=COMMAND, end=COMMAND))

    def map_gaps(self, address, length):
        end = address + length
        for low, high, _ in sorted(self.cpu.mem_regions()):
            if address >= end or low >= end:
                break
            if high >= address:
                if low > address:
                    self.cpu.mem_map(address, low - address)
                address = high + 1
        if address < end:
            self.cpu.mem_map(address, end - address)

    def detach(self):
        """Remove this slice's hooks before running another workload on the CPU."""
        for hook in self.hooks:
            self.cpu.hook_del(hook)
        self.hooks.clear()

    def word(self, address, width=4):
        return int.from_bytes(self.cpu.mem_read(address, width), 'little')

    def put(self, address, value, width=4):
        self.cpu.mem_write(address, value.to_bytes(width, 'little'))

    def reg(self, index):
        return self.cpu.reg_read(UC_ARM_REG_R0 + index)

    def reply(self, value):
        self.cpu.reg_write(UC_ARM_REG_R0, value)
        self.cpu.reg_write(UC_ARM_REG_PC, self.cpu.reg_read(UC_ARM_REG_LR))

    def command(self, _cpu, _access, _address, width, value, _):
        assert width == 1
        if value == 4:
            self.commands.append([self.word(0x2017f800, 1), self.word(0x2017f804, 1)])

    def hook(self, cpu, pc, _width, _):
        s = self.s
        a, b = self.reg(0), self.reg(1)
        if pc == s.wait:
            if b == 2 and not self.waiting:
                self.waiting = True
                cpu.emu_stop()
                return
            self.waiting = False
            result = self.events.get(a, 0) & b
            output = self.reg(2)
            if output:
                self.put(output, result)
            self.waits.append([b, self.reg(3), result])
            self.reply(int(bool(result)))
        elif pc == s.signal:
            self.events[a] = self.events.get(a, 0) | b
            self.reply(1)
        elif pc == s.clear:
            self.events[a] = self.events.get(a, 0) & ~b
            self.reply(1)
        elif pc == s.irq_register:
            self.irqs[a] = b
            self.reply(1)
        elif pc == s.completion:
            self.callbacks.append(b)
            self.timeline.append('callback')
        elif pc == s.after_wait:
            self.blocks.append([a, self.word(0xc1808034)])
            self.timeline.append('block_check')
        elif pc in s.parser:
            self.parsed.append(hashlib.sha256(cpu.mem_read(a, 128)).hexdigest())
            self.timeline.append('parser')
        elif pc == s.resources:
            self.reply(CTL + 0x400)
        elif pc == s.sleep:
            assert a == 20
            if not self.samples:
                cpu.reg_write(UC_ARM_REG_PC, END | 1)
            else:
                self.put(PIN, self.samples.pop(0), 1)
                self.reply(1)
        elif pc == s.alloc:
            assert a == 28 and not self.pending
            self.reply(MSG)
        elif pc == s.send:
            assert b == MSG and self.word(MSG + 16) == REPORT
            payload = self.word(MSG + 20)
            self.reports.append([self.word(MSG + 16), self.word(payload), self.word(payload + 12)])
            self.pending.append(b)
            self.timeline.append('report')
            self.reply(1)
        elif pc == LAYOUT[self.build][2]:
            self.rule_inputs.append([self.word(b + 4*i) for i in range(6)])
        elif pc == self.source['profile']:
            self.profile.append([b, self.word(self.cell(0x1688))])
        elif pc == 0x101005dc:
            for i in range(self.reg(2)):
                key = self.word(a + i*4)
                if key in (0x16a5, 0x1688, 0x16bf):
                    self.changed.append([key, self.word(b + i*4)])
        elif pc in (END + 8, 0x10100ee0):
            self.reply(1)
        elif pc == END + 4:
            self.notices.append([a, b])
            self.timeline.append('notice')
            self.reply(1)
        else:
            assert pc in s.stubs
            self.reply(1)

    def run(self, pc, *args, stack=STACK, monitor=False, stop=END, regs=None):
        cpu = self.cpu
        cpu.reg_write(UC_ARM_REG_SP, stack)
        cpu.reg_write(UC_ARM_REG_LR, END | 1)
        for i, value in {**dict(enumerate(args)), **(regs or {})}.items():
            cpu.reg_write(UC_ARM_REG_R0 + i, value)
        while True:
            cpu.emu_start(pc | 1, stop, count=7000000)
            reached = cpu.reg_read(UC_ARM_REG_PC)
            if reached == stop:
                return self.reg(0)
            assert monitor and self.waiting and reached == self.s.wait, (hex(pc), hex(reached))
            self.deliver_irqs()
            pc = reached

    def deliver_irqs(self):
        """Take responses only to observed commands; keep the blocked CPU context."""
        irq = self.irqs[0x84]
        assert irq == self.s.irq | 1
        saved = self.cpu.context_save()
        callback_count = len(self.callbacks)
        while len(self.bursts) < len(self.commands) and len(self.bursts) * 8 < self.case.maximum_bytes:
            index = len(self.bursts) * 8
            device, offset = self.commands[len(self.bursts)]
            assert (device, offset) == (0x50, index)
            self.put(IRQ_PENDING, 4, 1)
            self.put(IRQ_STATUS, self.case.irq_status, 1)
            for i, byte in enumerate(self.payload[offset:offset + 8]):
                self.put(0x2017f880 + 4 * i, byte, 1)
            self.run(irq & ~1, stack=STACK-0x2000)
            self.bursts.append(index)
            if len(self.callbacks) != callback_count:
                break
        self.cpu.context_restore(saved)

    def cell(self, key):
        _, _, _, _, _, _, _, pages, descs, _, _ = LAYOUT[self.build]
        table = pages + 28 * (key >> 8)
        row = descs + 16 * (self.word(table + 12, 2) + (key & 255))
        assert self.word(table + 14, 2) > (key & 255)
        assert self.word(row) == 7 and self.word(row + 4) == 4
        return self.word(row + 8)

    def prepare_output(self):
        """Stock defaults, supplied settings and prerequisite inputs before polling."""
        s = self.s
        self.run(0x1010107a)
        self.run(0x10101d10)
        self.put(s.service + 12, CTL + 0x200)
        self.put(s.settings + 40, CTL + 0x200)
        self.put(s.settings + 0x5c, CTL + 0x600)  # two modeled zero halfwords
        self.put(CTL + 0x200, END + 9)
        self.put(CTL + 0x204, END + 9)
        self.put(MAP[self.build][3], 2, 1)  # prerequisite device status
        self.put(self.cell(0x126d), self.case.depth)
        self.put(self.cell(0x126e), self.case.request)
        self.put(s.service + 20, 7)  # three prerequisite flags present
        self.run(s.schedule, CTL + 0x100)
        key4, movie, _ = CELLS[int(self.build == 'C1.62')]
        assert not self.word(self.cell(0x1688)) and self.profile == [[0, 0]]
        self.put(CTL + 0x800, 4)  # host movie-mode stimulus, not the physical lever path
        self.put(CTL + 0x804, 1)
        self.run(0x101005dc, CTL + 0x800, CTL + 0x804, 1, 1)
        self.run(s.dirty, 1, CTL + 0x800)
        self.run(s.schedule, CTL + 0x100)
        assert self.word(movie) == self.word(key4) == 1

    def apply_format_request(self, request=FORMAT_REQUEST):
        # Host supplies menu-format inputs to the stock batch service;
        # neither the snapshot nor a frame rectangle is set on the host.
        if not 1 <= len(request) <= 8 or len(dict(request)) != len(request):
            raise ValueError('invalid property batch')
        for i, (key, value) in enumerate(request):
            self.put(CTL + 0x900 + 4*i, key)
            self.put(CTL + 0x920 + 4*i, value)
        self.run(0x101005dc, CTL + 0x900, CTL + 0x920, len(request), 1)
        self.run(self.s.dirty, len(request), CTL + 0x900)
        self.run(self.s.schedule, CTL + 0x100)
        assert all(self.word(self.cell(key)) == value for key, value in request)

    def output_state(self):
        """Explicit host join: run the original builder fragment and scheduler."""
        self.changed.clear()
        self.profile.clear()
        self.rule_inputs.clear()
        source = self.source
        record = END + 0x1000
        self.run(source['choice'] - 4, regs={4: record, 5: 3}, stop=source['stored'] + 4)
        self.run(source['update'], record)
        self.run(self.s.schedule, CTL + 0x100)
        return dict(saved=[self.word(self.cell(k)) for k in (0x126d, 0x126e)],
                    live=[self.word(self.cell(k)) for k in (0x16a5, 0x1688, 0x16bf)],
                    state_3300=self.word(MAP[self.build][6]), record=self.word(record + 0x44, 1),
                    writes=self.changed[:], dispatch=self.profile[:], rule_inputs=self.rule_inputs[:])

    def snapshot(self, address):
        """Run the stock property snapshot on this CPU, not a joined video task."""
        return self.run(PICTURE[self.build].bulk_read - 4, address)

    def snapshot_report(self, address):
        assert self.snapshot(address) == 1
        pointer = self.word(address + 0x544)
        name = bytes(self.cpu.mem_read(pointer + 3, 20)).split(b'\0', 1)[0].decode('ascii') if pointer else None
        return dict(flags=self.word(address + 0xac), format=list(self.cpu.mem_read(address + 0x4d4, 3)),
                    depth_tone=list(self.cpu.mem_read(address + 0x46c, 4)),
                    rectangle=list(self.cpu.mem_read(address + 0xec, 8)),
                    preset_id=self.word(address + 0x540, 2), preset_pointer=pointer, preset_name=name)

    def replay(self):
        s = self.s
        self.run(s.init)
        assert self.word(self.obj + 0x2d4, 1) == 2
        self.run(s.handler + 0xbe, END + 5)
        # Host supplies the board resource to the original binder. The driver
        # callback and scheduler IRQ registration are then written by firmware.
        self.run(s.monitor + 0x16e, self.driver)
        self.run(s.monitor + 0x120)
        self.run(s.irq_init)
        self.run(s.monitor + 0x15c, CTL + 0x400)
        self.run(s.monitor + 0x162, 1)
        assert self.word(self.driver + 4) == s.completion | 1
        assert [self.word(0xc180804c), self.word(0xc1808050)] == [20, 3]
        self.prepare_output()
        self.run(s.monitor, monitor=True)
        if self.case.deliver_report:
            for ptr in self.pending:
                self.run(s.dispatch, ptr)
        output = self.output_state()
        self.timeline.append('output_state')
        self.apply_format_request()
        snapshot = self.snapshot_report(END + 0x8000)
        self.timeline.append('snapshot')
        return dict(commands=self.commands, bursts=self.bursts, callback=self.callbacks,
                    waits=self.waits, block_checks=self.blocks, parsed=self.parsed,
                    report=self.reports, notice=self.notices, sink=self.word(s.sink_class, 1),
                    state=self.word(self.obj + 0x2d4, 1), output=output, snapshot=snapshot,
                    timeline=self.timeline[:])


def require_equal(field, actual, expected):
    if actual != expected:
        raise ValueError(f'{field}: {actual!r} != {expected!r}')


def validate(build, name, row):
    """Check observed counterexamples, not evidence of full joint execution."""
    case = CASES[name]
    controls = {
        'no_irq': (1, 0, [[0, 0]]),
        'partial': (16, 15, [[0, 0]]),
        'no_extension': (17, 16, [[1, 1], [0, 1]]),
        'controller_error': (1, 1, [[1, 0]]),
        'three_samples': (0, 0, []),
    }
    commands, bursts, checks = controls.get(name, (32, 32, [[1, 1], [1, 1]]))
    payload = edid(case.cta_422)
    complete = sum(pair == [1, 1] for pair in checks)
    has_report = complete == 2
    delivered = has_report and case.deliver_report
    codes = [0x800000] * complete if name != 'controller_error' else [0x1000000]
    waits = [[mask, limit, result] for success, _status in checks
             for mask, limit, result in ((16, 100, 0), (2, 1000, 2 * success))]
    eligible = delivered and case.cta_422 and case.depth == 0
    live_depth = int(not eligible)
    log = case.request if eligible else 0
    writes = [[0x16a5, 0]] if eligible else []
    if log:
        writes.append([0x1688, 1])
    preset = {'C1.70': 0x119ee338, 'C1.62': 0x119d59e8}
    timeline = []
    for success, status in checks:
        if success:
            timeline.append('callback')
        timeline.append('block_check')
        if success and status:
            timeline.append('parser')
    if has_report:
        timeline.append('report')
    if delivered:
        timeline.append('notice')
    timeline.extend(('output_state', 'snapshot'))
    expected = dict(
        commands=[[0x50, offset] for offset in range(0, 8 * commands, 8)],
        bursts=list(range(0, 8 * bursts, 8)), callback=codes, waits=waits, block_checks=checks,
        parsed=[hashlib.sha256(payload[offset:offset+128]).hexdigest()
                for offset in range(0, 128 * complete, 128)],
        report=[[REPORT, 1, 18]] if has_report else [], notice=[[NOTICE, 1]] if delivered else [],
        sink=(1 if case.cta_422 else 2) if has_report else 0, state=1 if delivered else 2,
        timeline=timeline,
        output=dict(saved=[case.depth, case.request], live=[live_depth, log, 0], state_3300=0,
                    record=live_depth, writes=writes, dispatch=[[2, 1]] if log else [],
                    rule_inputs=[[1, case.request, 0, 0, 0, 0]] if eligible else []),
        snapshot=dict(flags=0, format=[0, 1, 4], depth_tone=[live_depth, 0, log, 0],
                      rectangle=[0]*8, preset_id=log, preset_pointer=preset[build] if log else 0,
                      preset_name='STANDARD' if log else None),
    )
    for field, value in expected.items():
        require_equal(field, row[field], value)


def run_matrix(build, path):
    image = path.read_bytes()
    rows = {}
    for name, case in CASES.items():
        row = Replay(build, image, case).replay()
        validate(build, name, row)
        rows[name] = row
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for version in ('162', '170'):
        parser.add_argument(f'--master-{version}', type=Path, help='extracted stock EG master')
    parser.add_argument('--json', action='store_true', help='include per-case observations')
    args = parser.parse_args()
    if not (args.master_162 or args.master_170):
        parser.error('supply at least one stock EG master')
    if not __debug__:
        parser.error('do not run with -O')
    runs = {}
    for build, path in (('C1.70', args.master_170), ('C1.62', args.master_162)):
        if path is not None:
            runs[build] = run_matrix(build, path)
    if args.json:
        print(json.dumps({build: dict(transport_and_state='PASS', joint='not_tested_here', cases=rows)
                          for build, rows in runs.items()}, sort_keys=True))
    else:
        for build, rows in runs.items():
            print(f'{build}: PASS {len(rows)} transport/output-state controls; '
                  'see check_nikon_wide.py for lower AVC admission')


if __name__ == '__main__':
    main()
