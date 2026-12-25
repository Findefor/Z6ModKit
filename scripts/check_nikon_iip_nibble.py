"""Static check of FHD job 9 output command +68[7:4], not pixel arithmetic."""
import argparse
import hashlib
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

BASE = 0x10020000
BUILDS = {
    'C1.70': ('bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4',
              0x102ba3de, 0x102bcbd0, 0x102bb45c, 0x103b43f6, 0x103b6308,
              0x103bf776, 0x103c03be, 0x103c05fc),
    'C1.62': ('cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b',
              0x102ba02a, 0x102bc81c, 0x102bb0a8, 0x103b369a, 0x103b55ac,
              0x103be9da, 0x103bf622, 0x103bf860),
}


def require(actual, expected, label):
    if actual != expected:
        raise ValueError(f'{label}: got {actual!r}, expected {expected!r}')


def check(build, image):
    (digest, first, second, dispatch, parse_loop, parser, post_loop,
     driver, submit) = BUILDS[build]
    require(hashlib.sha256(image).hexdigest(), digest, 'master SHA-256')
    thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    thumb.detail = True

    def read(address, size):
        return image[address - BASE:address - BASE + size]

    def word(address):
        return struct.unpack('<I', read(address, 4))[0]

    def instructions(address, size):
        result = list(thumb.disasm(read(address, size), address))
        require(sum(ins.size for ins in result), size, hex(address))
        return result

    def instruction(address, mnemonic, operands):
        ins = next(thumb.disasm(read(address, 4), address))
        require((ins.mnemonic, ins.op_str), (mnemonic, operands), hex(address))

    def branch(address, target, opcode='bl'):
        instruction(address, opcode, f'#{target:#x}')

    # Resolve the original RAM initialization record; do not assume RAM = ROM.
    source, dest, length, copier = struct.unpack('<4I', read(0x10034020, 16))
    require(copier, 0x1002006c, 'copy routine')

    def initial(address, size):
        if not dest <= address <= dest + length - size:
            raise ValueError(f'not in initial RAM image: {address:#x}')
        return read(source + address - dest, size)

    nodes = word(first + 0x3b6)
    require(word(second + 0x41c), nodes, 'shared node table')
    require(word(dispatch + 0xe0), word(second + 0xc78), 'shared job area')
    for table, index, call, target in ((dispatch + 0x26, 9, dispatch + 0xce, first),
                                        (second + 0x8d6, 5, second + 0x964, second)):
        instruction(table - 4, 'tbb', '[pc, r0]')
        require(table + 2 * read(table + index, 1)[0], call - 0x10, 'job 9 dispatch')
        branch(call, target)
    instruction(second + 0x8c2, 'subs', 'r0, r0, #4')
    instruction(first + 0x36, 'movs', 'r2, #0x14')
    instruction(second + 0x32, 'movs', 'r1, #0x14')
    entries = [initial(nodes + 16 * i, 16) for i in range(20)]
    outputs = {e[2]: e for e in entries if e[0] == 10}
    require({k: tuple(e[7:11]) for k, e in outputs.items()},
            {6: (7, 0, 0, 0), 14: (17, 0, 0, 0), 15: (18, 20, 0, 0),
             16: (19, 0, 0, 0)}, 'output links')
    ports = {k: struct.unpack_from('<I', e, 12)[0] for k, e in outputs.items()}
    for node, addr in ports.items():
        record = initial(addr, 0xa0)
        require(tuple(struct.unpack_from('<I', record, o)[0] for o in (0x58, 0x60, 0x68)),
                (255, 255, 0), f'initial node {node}')
        terminal = next(e for e in entries if e[2] == outputs[node][7])
        require(terminal[0], 0, 'terminal type')
        terminal_addr = struct.unpack_from('<I', terminal, 12)[0]
        require(initial(terminal_addr + 0x21, 1), b'\x02', 'initial terminal +21')

    # Both functions derive node 16 from the same base via +D8,+A0,-120,+A0,+A0,+2D8.
    for entry, base, extra, low, high in ((first, 0x3ce, 0x3c2, 0x3c6, 0x266),
                                          (second, 0x434, 0x428, 0x42c, 0x310)):
        start = word(entry + base)
        require(start + 0xd8 + 0xa0 - 0x120 + 0xa0 + 0xa0 + 0x2d8, ports[16], 'node 16')
        require((word(entry + extra), word(entry + low)), (ports[6], ports[15]), 'nodes 6/15')
        # Register provenance: node 16 is computed, not a literal.
        if entry == first:
            instruction(entry + 0x1ce, 'add.w', 'sb, sb, #0xd8')
            instruction(entry + 0x1e8, 'add.w', 'r6, sb, #0xa0')
            instruction(entry + 0x242, 'sub.w', 'r2, r6, #0x120')
            instruction(entry + 0x260, 'add.w', 'lr, r0, #0x2d8')
            instruction(entry + 0x286, 'mov', 'sb, lr')
            instruction(entry + 0x288, 'mov', 'sl, ip')
            instruction(entry + 0x28a, 'add.w', 'fp, r3, #0x458')
        else:
            instruction(entry + 0x270, 'add.w', 'sl, sl, #0xd8')
            instruction(entry + 0x296, 'add.w', 'sb, sl, #0xa0')
            instruction(entry + 0x2ec, 'sub.w', 'r2, sb, #0x120')
            instruction(entry + 0x308, 'add.w', 'ip, r0, #0x2d8')
            instruction(entry + 0x330, 'mov', 'sb, ip')
            instruction(entry + 0x332, 'mov', 'sl, lr')
            instruction(entry + 0x334, 'mov', 'r8, r3')
            instruction(entry + 0x3ce, 'add.w', 'r0, r3, #0x118')
        instruction(entry + high - 0x1c, 'add.w', 'r1, r2, #0xa0')
        instruction(entry + high - (0x14 if entry == first else 0x16), 'add.w', 'r0, r1, #0xa0')
        cmp_site = entry + high + 4
        choose = entry + (0x360 if entry == first else 0x410)
        ins = instructions(cmp_site, choose - cmp_site)
        require([i.address for i in ins if i.update_flags], [cmp_site], 'preserved condition flags')
        require(ins[0].mnemonic, 'cmp', 'flag comparison')
        instruction(entry + high, 'ldr.w', f'{"r3" if entry == first else "r4"}, [r4, #0x7cc]')
        instruction(cmp_site + 4, 'movw', 'r5, #0xfff')
        instruction(cmp_site + 10, 'mov.w', 'r5, #0xff')
        branch(cmp_site + 2, cmp_site + 10, 'beq')
        branch(cmp_site + 8, cmp_site + 14, 'b')
        instruction(choose + 2, 'mov.w', 'r3, #4')
        zero = choose + (8 if entry == first else 0x28)
        branch(choose, zero, 'beq')
        instruction(zero, 'mov.w', 'r3, #0')
        after = zero + 4
        branch(choose + 6, after, 'b')
        route = ('sb', 'sl', 'r8') if entry == first else ('sb', 'r8', 'sl')
        seq = instructions(after, (first + 0x39a if entry == first else second + 0x46e) - after)
        require([i.op_str.split('[')[1].split(',')[0] for i in seq
                 if i.mnemonic == 'str.w' and '#0x68]' in i.op_str], list(route), 'write order')
        require([i.op_str for i in seq if i.mnemonic == 'bfi'],
                ['r5, r3, #4, #4', 'r0, r3, #4, #4', 'r0, r1, #4, #4'] if entry == first
                else ['r4, r3, #4, #4', 'r0, r3, #4, #4', 'r0, r2, #4, #4'], 'field insertion')
        require([i.op_str for i in seq if i.mnemonic == 'lsr.w'],
                ['r3, r5, #4', 'r1, r0, #4'] if entry == first
                else ['r3, r4, #4', 'r2, r0, #4'], 'nibble propagation')
        for reg in route:
            for offset in (0x58, 0x60):
                require(any(i.op_str == f'r5, [{reg}, #{offset:#x}]' for i in ins), True, 'limits')
        limit_base = word(entry + (0x3ca if entry == first else 0x430))
        require(limit_base + 0x458, ports[14], 'node 14')
        reg = 'fp' if entry == first else 'r0'
        for offset in (0x58, 0x60):
            require(any(i.op_str == f'r5, [{reg}, #{offset:#x}]' for i in ins), True, 'node 14 limit')
        print(f'{build}: {entry:#x} writes nodes 16, {15 if entry == first else 6}, '
              f'{6 if entry == first else 15}; node 14 is not a nibble destination')

    # Compare both control paths, using initial words, not synthetic pixel samples.
    for flag in (1, 0):
        value = 4 if flag else 0
        limits = 4095 if flag else 255
        words = {node: struct.unpack('<I', initial(addr + 0x68, 4))[0] for node, addr in ports.items()}
        for node in (16, 15, 6):
            words[node] = (words[node] & ~0xf0) | (value << 4)
        require(words, {6: value << 4, 14: 0, 15: value << 4, 16: value << 4}, 'control')
        print(f'{build}: +7CC={flag}, limits={limits}, +68 words={words}')

    # Links, command pointer and MMIO bank are separate from the record payload.
    table = word(parse_loop + 0x96)
    require(struct.unpack('<II', read(table + 10 * 8, 8)), (10, parser | 1), 'type 0A parser')
    instruction(parse_loop + 0x70, 'ldrb', 'r7, [r0]')
    instruction(parse_loop + 0x88, 'blx', 'r2')
    # The parser briefly rebases the record pointer by +1C; check both bases.
    for ins in instructions(parser, 0x310):
        if not ins.mnemonic.startswith(('ldr', 'str')):
            continue
        if '[r4,' in ins.op_str:
            offset = int(ins.op_str.split('[r4, #')[1].split(']')[0], 0)
            if parser + 0x122 < ins.address <= parser + 0x144:
                offset += 0x1c
            require(offset != 0x68, True, 'direct +68 access')
    instruction(parser + 0x1e, 'ldr', 'r4, [r1, #0xc]')
    instruction(parser + 0xee, 'str.w', 'sl, [r4, #0x6c]')
    instruction(parser + 0x122, 'adds', 'r4, #0x1c')
    instruction(parser + 0x144, 'ldr', 'r2, [r4], #-0x1c')
    instruction(parser + 0x2a2, 'ldrb', 'r0, [r5, #2]')
    instruction(parser + 0x2a4, 'cbz', f'r0, #{parser + 0x304:#x}')
    instruction(parser + 0x2d0, 'movw', 'r8, #0x3fff')
    instruction(parser + 0x2ea, 'str.w', 'r8, [r4, #0x58]')
    instruction(parser + 0x2fa, 'str', 'r2, [r4, #0x60]')
    instruction(parser + 0x304, 'movs', 'r1, #0xa0')
    instruction(parser + 0x306, 'mov', 'r0, r4')
    instruction(post_loop + 0x14, 'ldrb', 'r0, [r1, r0]')
    instruction(post_loop + 0x22, 'blx', 'r2')
    banks = word(submit + 0x1c)
    require((word(post_loop + 0x206), word(driver + 0x25a)), (banks, banks), 'bank table')
    for index in range(0x31, 0x39):
        bank, callback = struct.unpack('<II', read(banks + index * 8, 8))
        require(callback, driver | 1, 'driver')
        require(bank, 0x20100940 + 0x20 * (index - 0x31) + (0x1a0 if index >= 0x37 else 0), 'MMIO bank')
    instruction(driver + 0x28, 'ldr', 'r0, [r4, #0xc]')
    instruction(driver + 0x32, 'ldr', 'r2, [r0, #0x8c]!')
    instruction(driver + 0x4a, 'ldr', 'r1, [r4, #0xc]')
    branch(driver + 0x50, submit, 'b.w')
    instruction(submit + 8, 'ldr.w', 'r0, [r4, r0, lsl #3]')
    instruction(submit + 0xc, 'str', 'r3, [r0, #0x14]')
    instruction(submit + 0xe, 'str', 'r2, [r0, #0x14]')
    instruction(submit + 0x10, 'str', 'r1, [r0, #0x10]')
    terminal = driver - 0x274
    instruction(terminal + 0x20, 'ldrb.w', 'r5, [r1, #0x20]')
    instruction(terminal + 0x24, 'bfi', 'r0, r5, #4, #3')
    instruction(terminal + 0x2a, 'ldrb.w', 'r5, [r1, #0x21]')
    instruction(terminal + 0x2e, 'bfi', 'r0, r5, #8, #4')
    print(f'{build}: PASS, graph {nodes:#x}, type 0A banks {banks:#x}, pointer store {submit+16:#x}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    check(args.build, args.master.read_bytes())
