"""Offline stock-master slices for the display-state and effective-profile contrast."""
import hashlib
from typing import NamedTuple

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MODE_THUMB
from unicorn import UC_PROT_EXEC, UC_PROT_READ
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP

from check_w8_selector import BASE, LAYOUT
from check_w8_selector_input import MAP, sites
from compare_hdmi_card import SITES as VIDEO
from run_w8_full_movie import CELLS, MASTERS
from trace_nlog_control import SITES as PICTURE
from trace_profile_readers import DRIVER, SITES_READERS


class Display(NamedTuple):
    init: int
    task: int
    dispatch: int
    matrix: int
    handler: int
    sink_class: int
    schedule: int
    dirty: int
    service: int
    settings: int
    resources: int
    sleep: int
    alloc: int
    send: int
    read_matrix: int
    pointer_sets: int
    stubs: tuple


# Independent Thumb sites, not an image-wide relocation. The final tuple is
# lock/unlock, board setup, task events, low-level pin/clock services, release.
DISPLAY = {
    'C1.70': Display(
        0x104db3b4, 0x10471bd6, 0x104dac72, 0x107a26b4, 0x104dfb4a, 0xc1d01800,
        0x10353c02, 0x1034cec8, 0xc18680d8, 0xc1866cd4,
        0x103a2884, 0x103dec94, 0x1034c1f0, 0x103d651c,
        0x103669fa, 0x11c1afe8,
        (0x1035d1d6, 0x1035d1ba, 0x1035d1c0, 0x103c1a1a, 0x103c1a06,
         0x1037190e, 0x10482c70, 0x1035d374, 0x1035d382, 0x10388a06, 0x10388a08,
         0x103b2936, 0x103b2938, 0x104817be, 0x10481768, 0x10481c0e, 0x10481c4e,
         0x10481a98, 0x1034c23e)),
    'C1.62': Display(
        0x104d7ac4, 0x10470d02, 0x104d7382, 0x1079fb34, 0x104dc25a, 0xc1cfed80,
        0x10352cca, 0x1034bfa4, 0xc1867c60, 0xc186685c,
        0x103a1b58, 0x103dddbc, 0x1034b2cc, 0x103d56ec,
        0x10365f22, 0x11c02658,
        (0x1035c27e, 0x1035c262, 0x1035c268, 0x103c0c7e, 0x103c0c6a,
         0x10371112, 0x10481da0, 0x1035c41c, 0x1035c42a, 0x10387cf2, 0x10387cf4,
         0x103b1bda, 0x103b1bdc, 0x104808ee, 0x10480898, 0x10480d3e, 0x10480d7e,
         0x10480bc8, 0x1034b31a)),
}
RAM, END, REC, MSG, CTL, STACK = 0xc1800000, 0xb000000, 0xb001000, 0xb002000, 0xb003000, 0xb00e000
CFG, CTX, NARROW, OUT = END+0x8000, END+0x7000, END+0x6000, END+0x5200
PIN = 0x2016c010
SIGNAL = 0x4206101e


class Input(NamedTuple):
    samples: tuple = (2, 2, 2, 2)
    bit4: int = 1
    oui: int = 3
    depth: int = 0
    request: int = 1
    movie: bool = True
    failed: bool = False


CASES = {
    'idle': Input(samples=(0, 0, 0, 0)),
    'short': Input(samples=(2, 2, 2)),
    'read_error': Input(failed=True),
    'other_oui': Input(oui=4),
    'no_422': Input(bit4=0),
    'eight_bit': Input(depth=1),
    'still': Input(movie=False),
    'no_request': Input(request=0),
    'eligible': Input(),
}


def blocks(case):
    """Minimal synthetic EDID/CTA-shaped parser inputs; not a certified display."""
    base, ext = bytearray(128), bytearray(128)
    base[:8] = bytes.fromhex('00ffffffffffff00')
    base[18:21] = bytes((1, 4, 0x80))
    base[126] = 1
    ext[:12] = bytes((2, 3, 12, case.bit4 << 4, 0x41, 16, 0x65, case.oui, 12, 0, 16, 0))
    for block in (base, ext):
        block[127] = -sum(block) % 256
    return bytes(base), bytes(ext)


def replay(image, build, case):
    """Compare every case with a new run without memory hooks (same code stops)."""
    result, memory = _execute(image, build, case, True)
    twin, plain = _execute(image, build, case, False)
    assert memory == plain, 'memory observation changes final RAM'

    def visible(item):
        if isinstance(item, list):
            return [visible(x) for x in item]
        if isinstance(item, dict):
            return {k: visible(v) for k, v in item.items() if k not in ('stores', 'loads')}
        return item

    assert visible(result) == visible(twin), 'memory observation changes the path'
    return result


def _execute(image, build, case, watch, *, notice=None):
    """One clean CPU per case. Calls below are host-scheduled, not an RTOS boot."""
    if not __debug__ or hashlib.sha256(image).hexdigest() != MASTERS[build]:
        raise ValueError('enable assertions and supply the matching stock master')
    d, s, p = DISPLAY[build], sites(build), PICTURE[build]
    descriptor, _, rule, _, _, _, _, pages, descs, vector, live = LAYOUT[build]
    _, _, _, status, _, _, mode, depth, _, _, crt, obj = MAP[build]
    key4, movie = CELLS[int(build == 'C1.62')][:2]
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    size = (len(image)+4095) & ~4095
    cpu.mem_map(BASE, size)
    cpu.mem_write(BASE, image)
    cpu.mem_protect(BASE, size, UC_PROT_READ | UC_PROT_EXEC)
    cpu.mem_map(RAM, 0x1600000)
    cpu.mem_map(END, 0x10000)
    cpu.mem_map(PIN & ~4095, 4096)

    def word(address, n=4):
        return int.from_bytes(cpu.mem_read(address, n), 'little')

    def put(address, value, n=4):
        cpu.mem_write(address, value.to_bytes(n, 'little'))

    def words(address, count, n=4):
        return [word(address+i*n, n) for i in range(count)]

    def reg(i):
        return cpu.reg_read(UC_ARM_REG_R0+i)

    def run(pc, *args, stop=END, regs=None):
        cpu.reg_write(UC_ARM_REG_SP, STACK)
        cpu.reg_write(UC_ARM_REG_LR, END | 1)
        for i, value in {**dict(enumerate(args)), **(regs or {})}.items():
            cpu.reg_write(UC_ARM_REG_R0+i, value)
        try:
            cpu.emu_start(pc | 1, stop, count=7000000)
        except Exception as exc:
            raise RuntimeError(f'{build}: {pc:08X} stopped at {cpu.reg_read(UC_ARM_REG_PC):08X}') from exc
        assert cpu.reg_read(UC_ARM_REG_PC) == stop, (build, hex(pc), 'instruction limit')
        return reg(0)

    def cell(key):
        table = pages + 28*(key >> 8)
        row = descs + 16*(word(table+12, 2)+(key & 255))
        assert word(table+14, 2) > (key & 255) and words(row, 2) == [7, 4]
        return word(row+8)

    # First scatter-copy record; other RAM is zero unless specified below.
    src, dst, length, copier = words(0x10034000, 4)
    assert (src, dst, copier) == (BASE+crt, RAM, 0x1002006c)
    cpu.mem_write(RAM, image[crt:crt+length])
    assert word(0xc1808084) == obj
    assert [cell(k) for k in (4, 0x168c, 0x126d, 0x126e, 0x1688)] == [key4, movie, depth, live[1], live[2]]
    assert all(word(d.matrix+448+56*i+44) == d.handler+1 for i in range(8))
    controller = d.task
    edid = blocks(case)
    samples, queue, events, reads, changes = [], [], [], [], []
    vectors, passes, profiles, writes, results = [], [], [], [], []
    later, enqueued = [], []
    # Allocation, scheduling, EDID transport, deallocation and external services
    # only. Never return a gate byte, a table result, a profile or rule output.
    stubbed = {*d.stubs, d.resources, d.sleep, d.alloc, d.send,
               controller-0x186, 0x10100ee0, END+0x100, END+0x104}

    def hook(uc, pc, _width, _data):
        if pc in stubbed:
            answer = 1
            if pc == d.resources:
                answer = CTL+0x400
            elif pc == d.sleep:
                assert reg(0) == 20
                if not samples:
                    uc.reg_write(UC_ARM_REG_PC, END | 1)
                    return
                put(PIN, samples.pop(0), 1)
            elif pc == controller-0x186:
                reads.append(reg(0))
                assert reg(1) == 1 and reg(0) in (0, 1)
                if case.failed:
                    answer = 0
                else:
                    uc.mem_write(reg(2), edid[reg(0)])
            elif pc == d.alloc:
                assert reg(0) == 28 and not queue
                answer = MSG
            elif pc == d.send:
                if notice is not None and reg(0) == notice.queue:
                    notice.post(reg(1))
                else:
                    assert reg(1) == MSG and word(MSG+16) == SIGNAL
                    queue.append(MSG)
            elif pc == END+0x104:
                assert reg(0) == 0x42061200
                changes.append(reg(1))
            uc.reg_write(UC_ARM_REG_R0, answer)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif pc == controller+0xc2:
            assert reg(0) == 1 and reg(2) == word(0xc180801c) == d.init-0x128+1
            events.append([word(reg(1)), word(reg(1)+12)])
        elif pc == d.dispatch+0x86:
            assert reg(0) == MSG and reg(1) == 11 and reg(2) == d.handler+1
        elif pc == d.handler:
            assert reg(0) == MSG and events[-1][0] == word(word(MSG+20))
            enqueued.append(word(MSG+16))
        elif pc == s['table']:
            results.append([reg(0), *words(uc.reg_read(UC_ARM_REG_SP), 4)])
        elif pc == s['decision']:
            later.append(reg(0))
        elif pc == d.dirty:
            assert reg(0) <= 5
            changeset.append(words(reg(1), reg(0)))
        elif pc == d.schedule-0x86:
            passes.append([word(uc.reg_read(UC_ARM_REG_SP)+0x1b4, 1), word(reg(5)+0x38)])
        elif pc == rule:
            assert reg(0) == descriptor and reg(1) == vector
            vectors.append(words(vector, 6))
        elif pc == 0x101005dc:
            assert reg(2) <= 512
            batch = zip(words(reg(0), reg(2)), words(reg(1), reg(2)))
            writes.extend([[k, v] for k, v in batch if k in (0x1688, 0x16a5)])
        elif pc == s['profile']:
            profiles.append([reg(1), word(live[2])])

    changeset, stores, byte_stores = [], [], []

    def store(uc, _access, address, width, value, _data):
        if address == obj+0x2d4:
            assert width == 1
            byte_stores.append([uc.reg_read(UC_ARM_REG_PC), value])
            return
        assert address == live[2] and width == 4
        stores.append([uc.reg_read(UC_ARM_REG_PC), value])

    if watch:
        cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=obj+0x2d4, end=obj+0x2d4)
        cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=live[2], end=live[2]+3)
    observed = {controller+0xc2, d.dispatch+0x86, d.handler, s['table'], s['decision'],
                d.dirty, d.schedule-0x86, rule, 0x101005dc, s['profile']}
    for address in stubbed | observed:
        cpu.hook_add(UC_HOOK_CODE, hook, begin=address, end=address)

    # Original display initialization, registration and monitor setup.
    run(d.init)
    assert (not watch or byte_stores == [[d.init+0x7e, 2]]) and word(obj+0x2d4, 1) == 2
    if notice is None:
        run(d.handler+0xbe, END+0x105)
    else:
        notice.install(cpu, run, word, changes, watch)
    assert not changes
    run(controller+0x120)
    run(controller+0x15c, CTL+0x400)
    run(controller+0x162, 1)
    assert words(0xc180804c, 2) == [20, 3]
    run(0x1010107a)  # free batch packets
    run(0x10101d10)  # stock property defaults
    put(d.service+12, CTL+0x200)
    put(d.settings+40, CTL+0x200)
    put(d.settings+0x5c, CTL+0x600)  # two external zero halfwords
    for off in (0x200, 0x204):
        put(CTL+off, END+0x101)
    put(status, 2, 1)
    put(depth, case.depth)
    put(live[1], case.request)
    put(d.service+20, 7)  # lower three prerequisite flags present
    run(d.schedule, CTL+0x100)
    assert passes == [[0, 27], [1, 515]] and vectors == [[0, case.request, 0, 1, 0, 0]]
    assert [0x1688, 0] in writes and profiles == [[0, 0]]
    assert word(movie) == word(mode) == 0 and word(live[3]) == 1
    if case.movie:
        put(CTL+0x800, 4)
        put(CTL+0x804, 1)
        run(0x101005dc, CTL+0x800, CTL+0x804, 1, 1)
        run(d.dirty, 1, CTL+0x800)
        run(d.schedule, CTL+0x100)
        assert word(movie) == word(key4) == 1 and len(vectors) == 1 and word(live[2]) == 0

    def phase(levels):
        cursor = len(byte_stores)
        for log in (events, reads, changes, results, later, changeset, enqueued, vectors, writes, passes, profiles, stores):
            log.clear()
        samples.extend(levels)
        run(controller)
        assert not samples
        for message in queue:
            run(d.dispatch, message)
        queue.clear()
        assert len(events) == len(enqueued) == len(changes)
        if notice is not None:
            notice.deliver()
        run(s['choice']-4, regs={4: REC, 5: 3}, stop=s['stored']+4)
        run(s['update'], REC)
        run(d.schedule, CTL+0x100)
        assert not watch or byte_stores[cursor:] == [[d.handler-0x44, v] for v in changes]
        return dict(reads=reads[:], events=events[:], codes=enqueued[:], state=word(obj+0x2d4, 1),
                    notice=changes[:], sink=word(d.sink_class, 1), movie=word(movie),
                    lookup=results[:], decision=later[:], record=word(REC+0x44, 1),
                    dirty=changeset[:], work=passes[:], vectors=vectors[:], batch=writes[:], stores=stores[:],
                    live=[word(live[3]), word(cell(0x16a5)), word(live[2])], dispatch=profiles[:])

    def narrow(level):
        # The real 222-key snapshot and lookup use the same CPU and property RAM.
        flag_writes = []

        def observe_flags(uc, _access, _address, _width, value, _data):
            flag_writes.append([uc.reg_read(UC_ARM_REG_PC), value])

        if watch:
            h = cpu.hook_add(UC_HOOK_MEM_WRITE, observe_flags, begin=CFG+0xac, end=CFG+0xac)
        assert run(p.bulk_read-4, CFG) == 1
        if watch:
            cpu.hook_del(h)
            # Later instructions may discard the copied interface flags.
            assert [p.bulk_read+0x2d2, 0] in flag_writes, flag_writes
        mode_id = run(VIDEO[build].mode_selector, CFG)
        reader, caller = SITES_READERS[build], DRIVER[build].narrow_call
        cpu.mem_write(END+0x5000, bytes(0x3000))
        put(CTX+0x144, CFG)
        run(p.profile_convert, CFG+0x4f0, NARROW, NARROW+14)
        run(caller, stop=caller+0x14, regs={6: CTX})
        run(p.first_record, regs={4: NARROW+0x4c, 5: CTX, 8: 0, 9: 1}, stop=p.first_record+0x2c)
        run(reader.narrow_flag, regs={4: NARROW, 5: CTX, 6: STACK+0x1c, 8: 0, 9: 1},
            stop=reader.narrow_flag+0x46)
        put(NARROW+0x52, level, 2)
        put(CTX, NARROW)
        for off in (8, 12, 16, 20):
            put(CTX+off, END+0x5800+off*8)
        put(word(CTX+8), 0x02000200)
        put(CTX+24, OUT)
        put(CTX+40, END+0x5400)
        run(reader.normalize, CTX)
        norm = CTX+0x2c
        assert word(norm+0x20, 1) == word(NARROW+0x57, 1) == word(live[2])
        assert word(norm+0x22, 1) == word(norm+0x2b, 1) == 1
        table = word(d.pointer_sets+12, 4)
        base = word(d.pointer_sets+36, 4)
        assert table-base == 520 and cpu.mem_read(base, 520) == cpu.mem_read(table, 520)
        loads = []

        def observe(uc, _access, address, width, _value, _data):
            loads.append([uc.reg_read(UC_ARM_REG_PC), address, word(address, width)])

        if watch:
            h = cpu.hook_add(UC_HOOK_MEM_READ, observe, begin=base, end=table+519)
        run(reader.process, norm)
        if watch:
            cpu.hook_del(h)
        index, group = word(OUT+3, 1), word(OUT+6, 1)
        pointers = words(norm+0x64, 3)
        assert pointers == words(d.pointer_sets+12*group, 3)
        assert words(norm+0x58, 4, 2) == [512]*4
        assert pointers == [pointers[0]+off for off in (0, 20, 84)]
        assert 84 + 4*(index+1) <= 520
        if watch:
            assert [x[:2] for x in loads] == [[d.read_matrix+i, pointers[2]+4*index+i] for i in (0, 2)]
        return dict(mode=mode_id, flags=word(CFG+0xac), format=list(cpu.mem_read(CFG+0x4d5, 2)),
                    snapshot=[word(CFG+i, 1) for i in (0x46c, 0x46e, 0x2ce5)],
                    preset=word(CFG+0x540, 2), converted=list(cpu.mem_read(NARROW+4, 3)),
                    group=group, level=level, index=index, loads=loads, controls=words(OUT+0x22, 3, 2),
                    digest=hashlib.sha256(cpu.mem_read(pointers[0], 520)).hexdigest())

    row = phase(case.samples)
    if case == CASES['eligible']:
        if notice is None:
            row['parameters'] = [narrow(288), narrow(480)]
        row['repeat'] = phase(case.samples)
        row['off'] = phase((0, 0, 0, 0))
        if notice is None:
            row['off']['parameters'] = [narrow(288), narrow(480)]
    regions = ((RAM, 0x1600000), (END, 0x10000), (PIN & ~4095, 4096))
    return row, [hashlib.sha256(cpu.mem_read(a, n)).digest() for a, n in regions]
