"""Read-only Thumb landmarks for the two pinned NEF services. No execution."""
import argparse
from hashlib import sha256
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from run_w8_full_movie import MASTERS


BASE = 0x10020000
# Independent entry points: handler, IRQ, worker, queue RAM, post helper, codes.
SITES = {
    'C1.70': (0x103B79E8, 0x103B2424, 0x103D64D4, 0xC1D52D34, 0x1038786E, 0x119C64AC),
    'C1.62': (0x103B6C8C, 0x103B16C8, 0x103D56A4, 0xC1D502B4, 0x10386B5A, 0x119ADB64),
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def tables(image, start):
    """Check all 15 LE words in each table, including the two unused symbols."""
    codes = struct.unpack_from('<15I', image, start - BASE)
    lengths = struct.unpack_from('<15I', image, start - BASE + 0xF0)
    require(lengths == (5, 5, 4, 3, 3, 2, 3, 3, 4, 5, 6, 7, 7, 0, 0), 'lengths')
    # Canonical 14-bit left alignment in increasing code order.
    next_code = 0
    for symbol in (5, 4, 6, 3, 7, 2, 8, 1, 9, 0, 10, 11, 12):
        require(codes[symbol] == next_code, f'code {symbol}')
        next_code += 1 << (14 - lengths[symbol])
    require(next_code == 1 << 14 and codes[-2:] == (0, 0), 'code space')
    for words in (codes, lengths):
        require(image.count(struct.pack('<15I', *words)) == 1, 'ambiguous table')


def check(image, build):
    require(sha256(image).hexdigest() == MASTERS[build], 'wrong EG master')
    h, irq, worker, queue, enqueue, codes = SITES[build]
    tables(image, codes)
    thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    thumb.detail = True

    def sequence(pc, *expected):
        """Decode at instruction boundaries. Resolve PC-relative literal loads."""
        start = pc - BASE
        insns = list(thumb.disasm(image[start:start + 4*len(expected)], pc, len(expected)))
        require(len(insns) == len(expected), f'{pc:08X}: incomplete sequence')
        for ins, want in zip(insns, expected):
            actual = f'{ins.mnemonic} {ins.op_str}'
            if ins.mnemonic == 'ldr' and '[pc,' in ins.op_str:
                literal = ((ins.address + 4) & ~3) + ins.operands[1].mem.disp
                value, = struct.unpack_from('<I', image, literal - BASE)
                actual = f'ldr {ins.reg_name(ins.operands[0].reg)}, ={value:#x}'
            require(actual == want, f'{ins.address:08X}: {actual}, expected {want}')

    # Task registration, posting the request by reference, and worker dispatch.
    sequence(h + 0xF2, f'ldr r1, ={h+1:#x}', 'mov r2, r0', f'ldr r0, ={queue:#x}',
             f'b.w #{enqueue-0x3e:#x}')
    sequence(h + 0x1D8, 'mov r1, r0', f'ldr r0, ={queue:#x}', f'b.w #{enqueue:#x}')
    sequence(enqueue + 0x14, f'bl #{worker+0x48:#x}')
    sequence(worker + 0x48, 'adds r0, #0x20', 'str r1, [r1, #8]')
    sequence(worker + 0x36, 'str r6, [r4, #0x24]')
    sequence(worker + 0x18, 'ldr r1, [r4, #0x24]', 'ldr r0, [sp]', 'blx r1')

    # Blocking wrapper: confirm semaphore pair; delay wrapper is a Thumb
    # tail-call through an ARM interworking thunk, not the counter itself.
    take, delay, thunk = {
        'C1.70': (0x1035D1D6, 0x103DEC94, 0x101045A0),
        'C1.62': (0x1035C27E, 0x103DDDBC, 0x1010456C),
    }[build]
    sequence(h + 0x1EE, 'ldr r0, =0xc180963c', 'movs r4, #0', 'adds r0, #0x14',
             f'bl #{take:#x}', f'cbz r0, #{h+0x236:#x}', 'mov r0, r5', f'bl #{h+0x1d8:#x}')
    sequence(h + 0x22C, 'ldr r0, =0xc180963c', 'adds r0, #0x14', f'bl #{take-0x1c:#x}')
    sequence(delay, f'b.w #{thunk:#x}')
    sequence(thunk, 'bx pc')
    require(struct.unpack_from('<I', image, thunk+0x24-BASE)[0] == 0x80520100, 'delay SVC ID')

    # The other two opcodes route to different adapters, not this descriptor.
    adapt = h - 0x19E
    sequence(h + 8, 'ldr r1, =0x42192c22')
    sequence(h + 0x4E, 'ldr r1, =0x42192c22', 'adds r1, #0x20', 'cmp r0, r1',
             f'bne #{h+0x8e:#x}', 'ldr r0, [r6, #0x14]')
    sequence(h + 0x66, f'bl #{h-0x74:#x}')
    sequence(h - 0x58, 'ldr r0, =0xbde6d3bf', 'ldrd r5, r1, [r4, #0x20]',
             'orr.w r5, r5, r6', 'adds r0, r1, r0', f'beq #{h-0x40:#x}', 'cmp r0, #1',
             f'beq #{h-0x38:#x}', 'cmp r0, #3', f'bne #{h-0x2a:#x}', f'b #{h-0x30:#x}')
    sequence(h - 0x3E, f'bl #{h-0x10a:#x}')
    sequence(h - 0x36, f'bl #{adapt:#x}')
    sequence(h - 0x2E, f'bl #{h-0x1fe:#x}')
    sequence(adapt, 'ldr r1, =0xc180963c', 'movs r2, #0', 'ldr r1, [r1, #0xc]')
    sequence(adapt + 0x44, 'ldr r3, [r1, #0x30]', f'cbz r3, #{adapt+0x6c:#x}')
    sequence(adapt + 0x54, 'ldrb.w r3, [r1, #0x34]', 'strb.w r3, [r0, #0x31]',
             'ldrb.w r3, [r1, #0x38]', 'strb.w r3, [r0, #0x32]', f'b #{adapt+0x7a:#x}')
    sequence(adapt + 0x6C, 'str r2, [r0, #0x24]', 'str r2, [r0, #0x28]',
             'str r2, [r0, #0x2c]', 'strb.w r2, [r0, #0x31]', 'strb.w r2, [r0, #0x32]')

    sequence(adapt + 0x7C, 'ldr r2, [r1, #0x40]', 'str r2, [r0, #0x38]',
             'ldrh.w r2, [r1, #0x44]', 'strh r2, [r0, #0x3c]', 'ldr r2, [r1, #0x48]',
             'str r2, [r0, #0x40]', 'ldrh.w r1, [r1, #0x4c]', 'strh.w r1, [r0, #0x44]')

    # Device configuration, option stores, interrupt mask and start.
    driver = irq + 0x1EA
    sequence(h - 0x16, f'bl #{driver:#x}')
    sequence(h - 0xE, f'bl #{irq+0x444:#x}')
    sequence(h - 8, f'bl #{irq+0x1cc:#x}')
    sequence(driver + 0x19C, 'ldr r2, [r1, #0x20]', 'mov r0, r3',
             'bfi r0, r2, #0, #0x1d', 'ldr r2, =0x2020402c', 'adds r2, #0xa8',
             'str r0, [r2]')
    sequence(driver + 0x1DC, 'bfi r0, r2, #0, #4', 'ldr r2, =0x20204194',
             'subs r2, #0xc', 'str r0, [r2]')
    sequence(driver + 0x1EA, 'bfi r0, r2, #0, #8', 'ldr r2, =0x20204194',
             'subs r2, #8', 'str r0, [r2]')
    sequence(driver + 0x202, 'ldr r2, =0x20204400', 'ldr r0, [r1, #8]', 'str r0, [r2]')
    sequence(driver + 0x23A, 'ldr r2, =0x20204400', 'adds r2, r2, #4', 'str r0, [r2]',
             'ldr r2, =0x20204400', 'ldr r0, [r1, #0x10]', 'adds r2, #0x20', 'str r0, [r2]',
             'ldrh r1, [r1, #0x14]', 'ldr r0, [sp, #0x14]', 'bfi r0, r1, #0, #0x10',
             'adds r1, r2, #4', 'str r0, [r1]')
    sequence(irq + 0x1D8, 'ldr r1, =0x2020402c', 'subs r1, #0x24', 'ldr r0, [r1]',
             'orr r0, r0, #1', 'str r0, [r1]')

    # GIC 121, byte counter, completion bit, task results and user callback.
    sequence(irq + 0x7A, f'ldr r1, ={irq+1:#x}', 'movs r0, #0x79')
    sequence(irq + 0x38, 'ldr r1, =0x20204194', 'adds r1, r1, #4', 'ldr r1, [r1]',
             'str r1, [r0, #8]')
    sequence(h + 0x1CC, f'ldr r1, ={h+0xfd:#x}', f'b.w #{driver-4:#x}')
    sequence(h + 0x134, 'lsls r0, r5, #0x17', f'b #{h+0x164:#x}')
    sequence(h + 0x164, f'bpl #{h+0x16e:#x}', f'ldr r0, ={queue:#x}', 'movs r1, #1')
    sequence(h + 0x70, f'bl #{h-0x2b4:#x}', f'cbz r0, #{h+0x7c:#x}',
             'ldr r5, =0x42192c22', 'subs r5, #0x20', f'b #{h+0x80:#x}',
             'ldr r5, =0x42192c22', 'subs r5, #0x10')
    sequence(h + 0x84, 'str r1, [r0, #0x58]', 'ldr r1, [r4, #0x1c]',
             'str r1, [r0, #0x5c]', 'adds r0, #0x60', f'b #{h+0xc4:#x}')
    sequence(h + 0xC4, f'bl #{h+0x352:#x}')
    sequence(h + 0x364, f'bl #{irq+0x49c:#x}')
    sequence(h + 0xCE, 'ldr r2, [r6, #0xc]', 'cmp r2, #0', f'beq #{h+0xda:#x}',
             'ldr r1, [r6, #0x18]', 'mov r0, r5', 'blx r2')
    return (f'{build} static PASS queue={queue:08X} handler={h:08X} driver={driver:08X} '
            f'irq={irq:08X} codes={codes:08X} lengths={codes+0xf0:08X}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    print(check(args.master.read_bytes(), args.build))
