"""Isolate the original bank-9 listener. Model only the SET call boundary."""
from pathlib import Path
import argparse
import json
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_PROT_READ, UC_PROT_EXEC
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR,
                               UC_ARM_REG_PC)

from check_nikon_supply import LOAD, verify_master, require

# Thumb entry, event SET, base of event group.
SITES = {'C1.70': (0x10263d4c, 0x1035d374, 0xc18647d8),
         'C1.62': (0x10263c10, 0x1035c41c, 0xc1864360)}
STOP = 0x30000000
STACK = 0x31001000


def listen(data, build, bits, initial):
    entry, notify, cell = SITES[build]
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    page = entry & ~0xfff
    cpu.mem_map(page, 8192, UC_PROT_READ | UC_PROT_EXEC)
    cpu.mem_write(page, data[page-LOAD:page-LOAD+8192])
    cpu.mem_map(notify & ~0xfff, 4096, UC_PROT_READ | UC_PROT_EXEC)
    cpu.mem_map(cell & ~0xfff, 4096)
    cpu.mem_map(STACK-4096, 4096)
    cpu.mem_map(STOP, 4096)
    cpu.mem_write(cell+0x74, struct.pack('<I', initial))
    for reg, value in ((UC_ARM_REG_R0, 0x42193081), (UC_ARM_REG_R1, bits),
                       (UC_ARM_REG_LR, STOP | 1), (UC_ARM_REG_SP, STACK)):
        cpu.reg_write(reg, value)
    posts = []

    def boundary(uc, pc, size, user_data):
        posts.append([uc.reg_read(UC_ARM_REG_R0)-cell, uc.reg_read(UC_ARM_REG_R1)])
        uc.reg_write(UC_ARM_REG_R0, 1)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, boundary, begin=notify, end=notify)
    cpu.emu_start(entry | 1, STOP, count=256)
    require(cpu.reg_read(UC_ARM_REG_PC) == STOP and cpu.reg_read(UC_ARM_REG_SP) == STACK,
            'listener did not return')
    flag, count = [int.from_bytes(cpu.mem_read(cell+off, 4), 'little') for off in (0x74, 0x8c)]
    return dict(bits=bits, initial=initial, flag=flag, count=count, posts=posts)


def prediction(bits, initial):
    # Only for the four low-bit contrasts on the observed 0x2a background.
    require(bits in (0x2a, 0x2b, 0x2e, 0x2f) and initial in (0, 1), 'unexpected fixture')
    posts = [[0, 0x2000000], [0, 0x40000000], [0x2c, 2], [0, 0x800000], [0x2c, 0x20]]
    return dict(bits=bits, initial=initial, flag=initial | ((bits >> 2) & 1),
                count=bits & 1, posts=posts if bits & 1 else [])


def verify(data, build):
    verify_master(data, build)
    result = []
    for initial in (0, 1):
        for bits in (0x2a, 0x2b, 0x2e, 0x2f):
            obs = listen(data, build, bits, initial)
            require(obs == prediction(bits, initial), 'different listener transition: '+str(obs))
            result.append(obs)
    return dict(build=build, listener=result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('master', type=Path)
    parser.add_argument('--build', choices=SITES, required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.master.read_bytes(), args.build), indent=2))
