"""Verify the five stock Thumb ADR instructions used as IMU/MOVFS search leads."""
import argparse
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from capstone.arm_const import ARM_INS_ADR, ARM_OP_IMM

from analyze_frame_producer import BASE, load_master

# Addresses are runtime instruction PCs. Each expected string includes the complete
# C string up to its terminator. The pair is specific to these two EG masters.
SITES = (
    (0x10291840, 0x10291A6C, b'm_iBVR_inf = %d\n'),
    (0x104DEB50, 0x104E2440, b'MOVFSEV1'),
    (0x10535DD2, 0x1053988E, b'MOVFSF1'),
    (0x10767FD8, 0x1076AB40, b'CCaptureCameraControl_StartMovieRecInCard : fail Result %xh'),
    (0x1076806A, 0x1076ABD2, b'CCaptureCameraControl_EndMovieRec : fail Result %xh'),
)


def verify(image, build):
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    decoder.detail = True
    for old_pc, new_pc, label in SITES:
        pc = old_pc if build == 'C1.62' else new_pc
        instruction = next(decoder.disasm(image[pc-BASE:pc-BASE+2], pc), None)
        if (instruction is None or instruction.id != ARM_INS_ADR or
                instruction.operands[-1].type != ARM_OP_IMM):
            raise ValueError(f'{pc:#x}: expected a Thumb ADR')
        target = ((pc + 4) & ~3) + instruction.operands[-1].imm
        offset = target - BASE
        if offset < 0 or image[offset:offset+len(label)+1] != label + b'\x00':
            raise ValueError(f'{pc:#x}: unexpected string at {target:#x}')
        print(f'{build}: {pc:#010x} -> {target:#010x} {label.decode().strip()}')
    print(f'{build} PASS: five static references')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=('C1.62', 'C1.70'))
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    verify(load_master(args.master, args.build), args.build)
