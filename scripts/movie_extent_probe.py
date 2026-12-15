"""Isolated lower-FS regression. Synthetic volume, descriptors and cache; no MOV or I/O hooks."""
from struct import pack

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import UC_ARM_REG_LR as LR, UC_ARM_REG_PC as PC, UC_ARM_REG_R0 as R0, UC_ARM_REG_SP as SP

from analyze_frame_producer import BASE

SITES = {
    # Low switch, low close, return after join, mounted, volume, slot table.
    'C1.62': (0x104690dc, 0x104682fa, 0x10468334, 0xc18aae84, 0xc2b2cb40, 0xc2b31540),
    'C1.70': (0x10469fb0, 0x104691ce, 0x10469208, 0xc18ad904, 0xc2b2f800, 0xc2b34200),
}


def extent_probe(data, build, alignment):
    """Run original switch, lookup, FAT edit and size update; stop before directory commit."""
    switch, close, joined, mounted, volume, slots = SITES[build]
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    ram, cache, fat = 0x20000000, 0x20002000, 0x20002400
    old, new = slots + 0x1a8, slots + 2 * 0x1a8
    for page in {pos & ~4095 for pos in (mounted, volume, volume + 0x110, slots, new + 0x1a7)}:
        cpu.mem_map(page, 4096)
    cpu.mem_map(ram, 0x6000)
    cpu.mem_map(0x10350000, 0x140000)
    cpu.mem_write(0x10350000, data[0x10350000 - BASE:0x10490000 - BASE])

    def put(addr, fmt, *values):
        cpu.mem_write(addr, pack('<' + fmt, *values))

    def get(addr, size=4):
        return int.from_bytes(cpu.mem_read(addr, size), 'little')

    def run(pc, fd, end=ram):
        cpu.reg_write(R0, fd)
        cpu.reg_write(SP, ram + 0x6000)
        cpu.reg_write(LR, ram | 1)
        cpu.emu_start(pc | 1, end, count=5000)
        assert cpu.reg_read(PC) == end
        return cpu.reg_read(R0)

    put(slots, 'H', 1)  # unrelated slot zero occupied; switch from 1 to 2
    put(mounted, 'I', 1)
    put(mounted + 0x20, 'I', ram)
    put(volume + 0x28, 'BB', 9, 7)  # 512-byte sectors; 128 FAT words per sector
    put(volume + 0x38, 'BBB', 1, 0, 3)
    put(volume + 0x3e, 'H', 128)
    put(volume + 0x48, 'I', 256)
    put(volume + 0x68, 'I', 100)
    put(volume + 0x110, 'I', cache)
    put(cache + 0xc, 'I', fat)
    assert alignment == 256 << 9
    result = []
    for size, tail in ((131072, 19), (131073, 20), (131073, 1)):
        put(old, 'HB', 1, 2)
        put(old + 0x38, 'QQ', 177777, 177777)
        put(old + 0x50, 'II', 51, 52)
        put(new, 'H', 0)
        put(cache + 4, 'H', 0)
        put(fat + tail * 4, 'I', 0xffffffff)
        assert run(switch, 1) == 2
        assert (get(old, 2), get(new, 2), get(new + 4)) == (0x81, 0x101, 1)
        assert not any(cpu.mem_read(new + 0x38, 0x24))
        assert run(close, 1) == 0x80002002  # old descriptor no longer closable
        put(new + 0x38, 'Q', size)
        put(new + 0x50, 'II', 19, tail)
        status = run(close, 2, joined)
        observed = (status, get(fat + tail * 4), get(new + 0x38, 8), get(cache + 4, 2))
        expected = ((0, 51, ((size + 131071) // 131072) * 131072 + 177777, 2) if tail >= 2
                    else (0x88000108, 0xffffffff, size, 0))
        assert observed == expected and not get(old, 2), (observed, expected)
        result.append(dict(prefix=size, tail=tail, status=status, next_cluster=observed[1],
                           joined_bytes=observed[2], dirty=observed[3]))
    return dict(switch=switch, close=close, stop_pc=joined, alignment=alignment,
                media_bytes=177777, media_head=51, cases=result)
