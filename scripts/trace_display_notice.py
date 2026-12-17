"""Offline stock subscriber, not a physical HDMI or live board experiment."""
from typing import NamedTuple

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0

from check_w8_selector import LAYOUT
from check_w8_selector_input import MAP, sites
from trace_avc_profile_state import CTL, DISPLAY, END, Input, _execute


class Sites(NamedTuple):
    callback: int
    controllers: int
    commands: int
    device: int
    flags: int
    channel: int
    queue: int
    bind: int
    init: int
    select: int
    selected: int
    sync: int
    receive: int
    guard: int
    update: int
    poll: int
    check: int
    status: int
    lock: int
    other_lock: int
    status_cell: int


SITES = {
    'C1.70': Sites(0x1042fa24, 0x118b5584, 0x118b5650, 0xc1818be0, 0xc20985f0, 0xc20986a0,
                   0xc209fa58, 0x102017dc, 0x1020d444, 0x1020d4e4, 0x1020d3a4, 0x1020f8e2,
                   0x102050c8, 0x1042faf8, 0x1042f7ca, 0x1029a95c, 0x1029ad16, 0x103f4584,
                   0x10248040, 0x1035c9e2, 0xc23e2bbc),
    'C1.62': Sites(0x1042eb3c, 0x1189cccc, 0x1189cd98, 0xc1818980, 0xc20959b0, 0xc2095a60,
                   0xc209ce18, 0x102017dc, 0x1020d416, 0x1020d4b6, 0x1020d376, 0x1020f89a,
                   0x102050c8, 0x1042ec10, 0x1042e8e2, 0x1029a730, 0x1029aaea, 0x103f5ca8,
                   0x10247f04, 0x1035ba8e, 0xc23dff1c),
}


class Scenario(NamedTuple):
    battery: int = 0
    wake: int = 1
    complete: bool = True
    deliver: bool = True
    case: Input = Input()


CASES = {
    'queued': Scenario(deliver=False),
    'early': Scenario(complete=False),
    'battery': Scenario(battery=1),
    'wake2': Scenario(wake=2),
    'connected': Scenario(),
    'wake3': Scenario(wake=3),
    'depth1': Scenario(case=Input(depth=1)),
    'short': Scenario(case=Input(samples=(2, 2, 2))),
    'no_request': Scenario(case=Input(request=0)),
}


class Notice:
    def __init__(self, build, scenario):
        self.build, self.scenario = build, scenario
        self.d = SITES[build]
        self.queue = self.d.queue
        self.pending, self.log, self.stores, self.reads = [], [], [], []
        self.changed = []

    def post(self, ptr):
        packet = [self.word(ptr+4*i) for i in range(7)]
        assert packet[:4] == [0]*4 and packet[5:] == [0, 0]
        self.pending.append((ptr, packet))
        self.log.append(['post', ptr, packet[4]])

    def install(self, cpu, run, word, changes, watch):
        d, build = self.d, self.build
        self.run, self.word = run, word
        self.mode, obj = MAP[build][6], MAP[build][-1]
        self.live = LAYOUT[build][-1]
        self.source = sites(build)
        register = DISPLAY[build].handler+0xbe
        getter = word(d.controllers+4*12+8)
        entry = run(getter & ~1)
        self.handler = word(entry) & ~1
        assert bytes(cpu.mem_read(word(entry+28+24), 5)) == b'HDMI\0'
        assert word(entry+28) == 5 and word(entry+32) == d.guard+1
        for cmd in (1, 5, 0x11, 0x47, 0x4a, 0x2c, 0x2d):
            row = d.commands+cmd*28
            assert word(row) == cmd
            ids = bytes(cpu.mem_read(row+8, 16)).split(b'\x11')[0]
            if cmd in (1, 5):
                assert 4 in ids
            else:
                assert ids == bytes([4 if cmd in (0x2c, 0x2d) else 1])
        locks = {d.lock, d.lock-4, d.other_lock, d.other_lock+4}

        def reg(i):
            return cpu.reg_read(UC_ARM_REG_R0+i)

        def hook(uc, pc, _width, _data):
            if pc in locks:
                uc.reg_write(UC_ARM_REG_R0, 1)
                uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
            elif pc == register:
                self.log.append(['register', reg(0), word(obj+0x2d0), word(obj+0x2d4, 1)])
            elif pc == d.callback:
                assert reg(0) == 0x42061200 and reg(1) == word(obj+0x2d4, 1)
                changes.append(reg(1))
                self.log.append(['report', reg(0), reg(1)])
            elif pc == self.handler:
                assert reg(0) == self.handler_input
                self.log.append(['handler', word(reg(0)+16), word(reg(0)+20)])
            elif pc == d.guard:
                self.log.append(['guard', word(d.flags+4, 1), word(d.flags+6, 1),
                                 word(d.flags+8), word(d.channel+0x40), word(obj+1, 1)])
            elif pc == d.update+0x18:
                assert reg(4) == d.channel+4
                self.log.append(['transition', word(reg(4)+0x1d, 1), reg(5)])
            elif pc == d.check:
                self.log.append(['check', reg(0)])
            elif pc == d.poll+0x1c:
                self.log.append(['service', word(0xc1811e50), reg(0)])
            elif pc == d.check+0x26:
                self.log.append(['admit', reg(0)])
            elif pc == 0x10100640:
                if reg(0) == 0x3300:
                    self.log.append(['submit', reg(0), reg(1), reg(2)])
            elif pc == 0x10100632 and word(reg(0)) == 0x3300:
                ptr = reg(0)
                assert word(ptr+0x1000) == 1
                self.changed.append(ptr)
                self.log.append(['packet', ptr, word(ptr), word(ptr+0x800)])
            elif pc == d.status:
                self.log.append(['status', word(d.status_cell, 1)])
            elif pc == self.source['choice']:
                self.log.append(['choice', reg(0), word(self.mode)])
            elif pc == self.source['choice']+6:
                self.log.append(['second', reg(0)])
            elif pc == self.source['lookup']:
                self.log.append(['fallback', reg(0)])
            elif pc == self.source['choice']+8:
                self.log.append(['direct'])
            elif pc == self.source['choice']-4:
                self.log.append(['builder'])

        def store(uc, _kind, address, width, value, _data):
            assert address == self.mode and width == 4
            self.stores.append([uc.reg_read(UC_ARM_REG_PC), word(address), value])

        def read(uc, _kind, address, width, _value, _data):
            assert address == d.status_cell and width == 1
            self.reads.append([uc.reg_read(UC_ARM_REG_PC), address, word(address, 1)])

        choice = self.source['choice']
        for pc in locks | {register, d.callback, self.handler, d.guard, d.update+0x18, d.check,
                           d.check+0x26, d.poll+0x1c,
                           0x10100640, 0x10100632, d.status, choice-4, choice, choice+6, choice+8,
                           self.source['lookup']}:
            cpu.hook_add(UC_HOOK_CODE, hook, begin=pc, end=pc)
        if watch:
            cpu.hook_add(UC_HOOK_MEM_READ, read, begin=d.status_cell, end=d.status_cell)
            cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=self.mode, end=self.mode+3)
            # A write here invalidates the zero-initialized second-test premise.
            cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=d.status_cell, end=d.status_cell)

        # Bind the original device and execute its row-zero constructor and
        # reset selection. Stop before entering the selected state's task.
        run(d.bind, stop=d.bind+8)
        assert word(0xc1811e3c) == d.device
        run(d.init, regs={4: d.device}, stop=d.init+8)
        run(d.select, regs={4: d.device}, stop=d.selected)
        assert word(word(d.device+0x154)) == d.device and word(d.device+0x158, 1) == 0
        # Only the DefaultDevice member. End the first broadcast after the
        # channel constructor, before microphone/speaker subscriptions.
        self.handler_input = END+0x4100
        for command in (1, 5):
            cpu.mem_write(self.handler_input, bytes(16)+command.to_bytes(4, 'little')+bytes(8))
            run(self.handler, self.handler_input, stop=self.handler+0x1c if command == 1 else END)
        assert word(obj+0x2d0) == d.callback+1 and not self.pending
        for cmd, value in ((0x47, self.scenario.battery), (0x4a, self.scenario.wake)):
            run(d.sync, cmd, value)
        if self.scenario.complete:
            run(d.sync, 0x11, 0)

    def deliver(self):
        d, word = self.d, self.word
        if self.scenario.deliver:
            while self.pending:
                ptr, packet = self.pending.pop(0)
                assert [word(ptr+4*i) for i in range(7)] == packet
                self.log.append(['receive', ptr, packet[4]])
                self.handler_input = ptr
                self.run(d.receive, ptr)
        # A separate diagnostic pass: forward only the actual 3300 packet
        # seen just before the modeled post-write endpoint. No RTOS consumer.
        for ptr in self.changed:
            target = DISPLAY[self.build]
            assert word(ptr+0x1000) == 1 and word(ptr) == 0x3300
            assert word(ptr+0x800) == word(self.mode)
            self.log.append(['resolve', ptr, word(self.mode), word(self.live[2])])
            self.run(target.dirty, word(ptr+0x1000), ptr)
            self.run(target.schedule, CTL+0x100)
        self.changed.clear()
        self.log.append(['boundary', word(d.channel+0x20, 1), word(d.channel+0x21, 1),
                         word(self.mode), word(self.live[3]), word(self.live[2])])


def execute(image, build, scenario, watch):
    trial = Notice(build, scenario)
    row, memory = _execute(image, build, scenario.case, watch, notice=trial)
    return dict(result=row, timeline=trial.log, stores=trial.stores, reads=trial.reads), memory


def replay(image, build, scenario):
    """Two clean CPUs; keep all instruction probes and remove only memory hooks."""
    observed, memory = execute(image, build, scenario, True)
    plain, other = execute(image, build, scenario, False)
    assert memory == other, 'observation affected the final memory'
    assert observed['timeline'] == plain['timeline']

    def external(row):
        return {k: external(v) if isinstance(v, dict) else v for k, v in row.items()
                if k != 'stores'}

    assert external(observed['result']) == external(plain['result'])
    return observed
