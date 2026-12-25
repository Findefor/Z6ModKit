"""Static Thumb checks for the stock AVC order and format paths; no device replay."""
import argparse
import hashlib
from pathlib import Path
import re
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

BASE = 0x10020000
BUILDS = {
    'C1.70': ('bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4',
              0x1091d594, 0x10523e0a, 0x104a42de, 0x104a4cd0, 0x104a46e6,
              0x104be39a, 0x104be748, 0x104bef02, 0x104d9cc4, 0x104d9ae8,
              0x1048856c, 0x105b0bc4, 0x10788fec),
    'C1.62': ('cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b',
              0x1091aa14, 0x105204ae, 0x104a340e, 0x104a3e00, 0x104a3816,
              0x104ba8de, 0x104bac8c, 0x104bb446, 0x104d63d4, 0x104d61f8,
              0x1048769c, 0x105a6fec, 0x10786484),
}


def require(actual, expected, label):
    if actual != expected:
        raise ValueError(f'{label}: got {actual!r}, expected {expected!r}')


def direct_calls(image, targets):
    """Scan all halfword-aligned Thumb BL candidates, including data coincidences."""
    calls = {target: [] for target in targets}
    for hit in re.finditer(rb'(?=.[\xf0-\xf7].[\xd0-\xff])', image, re.S):
        offset = hit.start()
        if offset % 2:
            continue
        first, second = struct.unpack_from('<HH', image, offset)
        if second & 0xd000 != 0xd000:
            continue
        sign = first >> 10 & 1
        high = (second >> 13 & 1) ^ sign ^ 1
        low = (second >> 11 & 1) ^ sign ^ 1
        displacement = (high << 23) | (low << 22) | ((first & 1023) << 12) | ((second & 2047) << 1)
        pc = BASE + offset
        target = pc + 4 + displacement - (sign << 24)
        if target in calls:
            calls[target].append(pc)
    return calls


def check(build, image):
    (digest, table, copy, publish, setup, batch, constructor, writer, submit,
     builder, store, producer, byte_reader, compare) = BUILDS[build]
    require(hashlib.sha256(image).hexdigest(), digest, 'master SHA-256')

    def read(address, size):
        return image[address - BASE:address - BASE + size]

    def word(address):
        return struct.unpack('<I', read(address, 4))[0]

    def window(address, code):
        expected = bytes.fromhex(code)
        require(read(address, len(expected)), expected, hex(address))

    thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

    def branch(address, target, opcode='bl'):
        instruction = next(thumb.disasm(read(address, 4), address))
        require((instruction.mnemonic, instruction.op_str), (opcode, f'#{target:#x}'), hex(address))

    rows = read(table, 34 * 32)
    require(hashlib.sha256(rows).hexdigest(),
            '139acdf7632ec66ea7657570349d656a1194e261d4c7aec0e701bf44a2b0c6c2', 'ROM table')
    require(word(copy + 0x3e), table, 'table literal')
    window(copy + 0xe, '20220b48 00eb4111 2046')
    window(producer - 0x84, 'f0b589b00c4600260546202101a80096')
    window(producer - 0x6c, '01a9')
    window(producer, 'bdf8141022786180bdf81610a180')
    window(byte_reader, 'bdf810003070bdf812002870')
    window(producer + 0x6e, 'aa49a1f18000')
    window(producer + 0x92, 'a149a0482431')
    branch(producer + 0x74, producer - 0x84)
    branch(producer + 0x98, publish + 0xf1a)
    branch(publish + 0xf1a, publish, 'b.w')
    window(publish + 2, '0c460146894824220c30')
    context = word(publish + 0x22e)
    require(word(setup + 0x22c), context, 'setup context')
    require(word(batch + 0x3fe) - 0x5c, context + 0xc, 'batch context')
    window(setup, '2de9f04fdff824e200228fb013460ef10c0e10461146')
    window(setup + 0x74, 'bef80270bef820a0032f00d10221')
    window(builder + 0x28, '01eb410205eb820300eb8202121dc8cb491c82e8c800a142f2d3')
    window(submit - 0xb6, '029805eb450140f2384b00eb810009eb850101eb0a04d0e9026844ea07015846')
    window(submit - 0x92, '314640f23c46')
    for address in (submit - 0x96, submit - 0x8a, submit - 0x7e, submit - 0x76):
        branch(address, store)
    window(batch + 0x8a, 'dc485c38408803281fd030e0')
    window(batch + 0x96, 'bdf83840bdf8400084423dd1bdf8326007eb47030d9a09eb830166434a60'
                          'ddf83cc006eb4606c1f808c0760849f823600968cae91712caf864c06c80d6e7')
    window(batch + 0xd4, '0df11c0898e807000df1100898e888100df11c0888e88810'
                         '0df1040898e8881088e88f10')
    window(batch + 0xf8, '0322214601ab3046')

    # Constructor output goes into handles+2c, then wrapper+0, then writer.
    window(setup + 0xdc, '514f40f2002b543f')
    require(word(setup + 0x224) - 0x54, 0xc1808d50, 'handles')
    window(setup + 0xce, 'cdf800c0cde901704046')
    window(constructor, '2de9ff5f0546')
    window(constructor + 0x1a, '040053d06581c9f311112585')
    window(constructor + 0x80, '019a2272')
    window(constructor + 0x2e0, '1c9804600020')
    window(constructor + 0x2ec, '1c4615460e460746')
    window(setup + 0x132, 'f86a203b5032')
    window(constructor + 0x32a, 'c0e900762060')
    window(submit + 8, '04460068')
    window(constructor + 0x26, '6422a6800125c4f81c904ff6ff7384f8602003ea4101e5630020')
    window(constructor + 0xf8, '606606f00f01a4f868000829a4f86a00a4f86c00a4f86e00'
                               '03d165660422a4f86e20b8f1770fc4e91c0584f8780040f2e93184f87900')
    window(writer + 0x3e, '207a618941ea003140f61060')
    window(writer + 0x8a, '6034')
    window(writer + 0xba, 'a4f1180514f81c3c54e90221207895e8e0109b0343ea413141ea0231'
                          '41eacc2141ea872141ea462141ea0521014340f63060')
    window(writer + 0x128, 'd4e90413227e607ec90302f01f0241ea832141ea421100f01f00014340f64860')
    for address in (writer + 0x4a, writer + 0xec, writer + 0x148):
        branch(address, store)

    calls = direct_calls(image, (copy, constructor, writer, builder, constructor + 0x2e8))
    require(len(calls[copy]), 6, 'ROM reader calls')
    for address in calls[copy]:
        branch(address, copy)
    require(producer - 0x52 in calls[copy], True, 'producer call')
    require(byte_reader - 4 in calls[copy], True, 'byte reader call')
    for target, address in ((constructor, setup + 0xd8), (writer, submit + 0xc),
                            (builder, batch + 0x100), (constructor + 0x2e8, setup + 0x138)):
        require(calls[target], [address], f'BL to {target:#x}')
        branch(address, target)
        require(image.count(struct.pack('<I', target | 1)), 0, 'odd entry literal')

    # MOVW #E48 with any destination. Distinguish the register offset from lookalikes.
    matches = [BASE + match.start() for match in re.finditer(rb'\x40\xf6\x48[\x60-\x6f]', image)
               if match.start() % 2 == 0]
    other = [0x107204d0] if build == 'C1.62' else []
    require(matches, [writer + 0x144, *other, compare], 'MOVW #E48')
    window(compare, '40f64863')
    require(next(thumb.disasm(read(compare + 0x2a, 2), compare + 0x2a)).op_str, 'lr, r3', 'comparison')
    if other:
        branch(0x107204dc, 0x1063d46a)
        branch(0x1063d46a, 0x104862aa, 'b.w')
        require(next(thumb.disasm(read(0x104862d6, 2), 0x104862d6)).op_str, 'r1, r7', 'lookup key')

    orders = [struct.unpack_from('<H', rows, index * 32 + 0x10)[0] for index in range(34)]
    require(orders, [1] * 10 + [3] * 10 + [1] * 4 + [3] * 4 + [1] * 6, 'ROM order')
    # Symbolic words, not pixels: follow the two branch paths through LDM/STM.
    for order in (1, 3):
        stack = list(range(9))
        registers = {}
        start = batch + (0xd4 if order == 3 else 0xf8)
        for ins in thumb.disasm(read(start, batch + 0xf8 - start), start):
            if ins.mnemonic == 'add.w':
                offset = int(ins.op_str.split('#')[1], 0) // 4 - 1
                continue
            names = ins.op_str.split('{')[1].strip('}').split(', ')
            for i, name in enumerate(names, offset):
                if ins.mnemonic == 'ldm.w':
                    registers[name] = stack[i]
                elif ins.mnemonic == 'stm.w':
                    stack[i] = registers[name]
                else:
                    raise ValueError(ins.mnemonic)
        slots = [word // 3 + 1 for word in stack[::3]]
        require(stack, [6, 7, 8, 0, 1, 2, 3, 4, 5] if order == 3 else list(range(9)), 'words')
        require(slots, [3, 1, 2] if order == 3 else [1, 2, 3], 'stack order')
        print(f'{build}: {orders.count(order)} rows, order={order}, cfg+8={2 if order == 3 else 0}, '
              f'per triple={slots}, E48=0x400')
    print(f'{build}: PASS, context={context:#x}, MOVW #E48={list(map(hex, matches))}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    check(args.build, args.master.read_bytes())
