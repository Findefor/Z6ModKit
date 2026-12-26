"""Finite movie transitions and STOP dispatch gate. Stock Thumb, private master."""
import argparse
from hashlib import sha256
from pathlib import Path
from struct import unpack_from

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_PROT_EXEC, UC_PROT_READ, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP

from check_nikon_cold import require, MASTERS
from trace_avc_profile_state import BASE, RAM, END, STACK

# Table, movie state byte, change routine, mask, set, clear, predicate caller,
# first instruction past the gate and the target of its failure path.
SITES = {
    'C1.70': (0x1190ab98, 0xc23e2bbc, 0x103f59ec, 0xc1869838, 0x1022d376, 0x1022d364,
              0x103e8e84, 0x103e8e8a, 0x103e8f42),
    'C1.62': (0x118f22e0, 0xc23dff1c, 0x103f7080, 0xc18693b8, 0x1022d2a6, 0x1022d294,
              0x103ea5d0, 0x103ea5d6, 0x103ea68e),
}
ALLOWED = ((0, 1, 2), (0, 1, 2), (0, 3), (4, 5), (5,), (6,), (0,))


def replay(image, build):
    require(sha256(image).hexdigest() == MASTERS[build], 'wrong master')
    table, state, update, addr, enable, clear, gate, through, skip = SITES[build]
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    size = (len(image)+4095) & ~4095
    cpu.mem_map(BASE, size)
    cpu.mem_write(BASE, image)
    cpu.mem_protect(BASE, size, UC_PROT_READ | UC_PROT_EXEC)
    cpu.mem_map(RAM, 0x1000000)
    cpu.mem_map(END, 0x10000)

    def boundary(uc, pc, n, data):
        if pc in (through, skip):
            uc.emu_stop()

    cpu.hook_add(UC_HOOK_CODE, boundary)

    def run(pc, arg, dest=END):
        cpu.reg_write(UC_ARM_REG_R0, arg)
        cpu.reg_write(UC_ARM_REG_SP, STACK)
        cpu.reg_write(UC_ARM_REG_LR, END+1)
        cpu.emu_start(pc+1, END, count=128)
        require(cpu.reg_read(UC_ARM_REG_PC) == dest, 'unexpected decision path')
        return cpu.reg_read(UC_ARM_REG_R0)

    for old in range(8):
        for new in range(8):
            cpu.mem_write(state, bytes([old]))
            allowed = old < 7 and new in ALLOWED[old]
            if old < 7 and new < 7:
                require(unpack_from('<I', image, table-BASE+4*(old*7+new))[0] == allowed,
                        'transition table changed')
            require(run(update, new) == allowed and cpu.mem_read(state, 1)[0] == (new if allowed else old),
                    'transition result or store')
    for initial in (0, 1, 0x80, 0x81):
        cpu.mem_write(addr, initial.to_bytes(4, 'little'))
        for fn, expected in ((None, initial), (enable, initial | 128), (clear, initial & ~128)):
            if fn:
                run(fn, 0x80)
            require(int.from_bytes(cpu.mem_read(addr, 4), 'little') == expected and
                    run(gate, 0x55, skip if expected else through) == (expected == 0),
                    'mask mutation or gate path')
    return 'PASS: 49 table pairs + 15 out-of-range controls, 12 scheduler gate paths'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    print(args.build, replay(args.master.read_bytes(), args.build))
