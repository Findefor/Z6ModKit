"""Static stock Movie → Diffraction compensation audit. No guest or image writes."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from
from typing import NamedTuple

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB


BASE = 0x10020000
ROOT, CHILD = 0xfd, 0x135
PROPERTY = 0xc25


class Stock(NamedTuple):
    digest: str
    pages: int
    page_table: int
    root_header: int
    child_header: int
    root_callbacks: int
    child_callbacks: int
    labels: int
    strings: int
    first_id: int
    stay: int
    lookup: int
    show: int
    navigate: int
    rebuild: int
    replace: int
    active: int
    input: int
    dispatch: int
    text: int
    text_table: int
    mode: int
    cursor: int
    mark: int
    exists: int
    widget: int
    setter: int
    row_index: int
    read: int
    write: int
    refresh: int
    availability: int
    row_map: int
    initialize: int
    guard: int
    gate: int
    gate_table: int
    gate_functions: int
    gate_test: int
    on: int
    off: int
    cancel: int
    open_child: int


# Even virtual PCs, not Thumb pointers. Header addresses are in the initial
# data image; the page records refer to their respective live RAM copies.
STOCK = {
    'C1.70': Stock(
        'bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4',
        0x12457c2c, 0xc201bdd8, 0x123f42e0, 0x123f4820, 0x1096cfe0, 0x1096d5bc,
        0x1109ec88, 0x110a141c, 0x1b2e, 0x435,
        0x10620cce, 0x1063dd8a, 0x1063d9be, 0x1063cfcc, 0x1063d8d2, 0x1063f4c6,
        0x10450dca, 0x10450d9a, 0x10639c5a, 0xc2028884, 0x1063f18e, 0x1063bb9a,
        0x1063de24, 0x106378a2, 0x106378c0, 0x10639420, 0x1063bb6e,
        0x1063f9e8, 0x1063f9f4, 0x10599414, 0x1063dfb8, 0x10963428,
        0x1059cfca, 0x1059d002, 0x1058327c, 0x10c11254, 0x10c10c7c, 0x10585f54,
        0x1059d016, 0x1059d020, 0x1063e0d8, 0x1063e0da),
    'C1.62': Stock(
        'cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b',
        0x1243c74c, 0xc20191fc, 0x123db444, 0x123db984, 0x1096a0f8, 0x1096a6d4,
        0x1109ad98, 0x1109d4e0, 0x1b1c, 0x42c,
        0x1062118e, 0x106422a8, 0x10641eda, 0x106414f0, 0x10641dee, 0x106439de,
        0x1044ff0a, 0x1044feda, 0x1063e182, 0xc2025c98, 0x106436a6, 0x106400be,
        0x10642340, 0x1063bdca, 0x1063bde8, 0x1063d948, 0x10640092,
        0x10643f00, 0x10643f0c, 0x10593be0, 0x106424d4, 0x10960540,
        0x10597796, 0x105977ce, 0x1057da9c, 0x10c0e100, 0x10c0db28, 0x10580774,
        0x105977e2, 0x105977ec, 0x106425f4, 0x106425f6),
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def words(image, address, count=1):
    offset = address - BASE
    require(0 <= offset <= len(image) - 4 * count, f'outside module: {address:#x}')
    return unpack_from(f'<{count}I', image, offset)


def events(image, address, count, stay):
    entries = [words(image, address + 16 * index, 4) for index in range(count)]
    require(entries[-1] == (0x31b, 0, 0, stay), 'event terminator')
    mapping = {key: (callback, predicate, target) for key, callback, predicate, target in entries}
    require(len(mapping) == count, 'duplicate event')
    return mapping


def check_events(mapping, stock, callback, destination, *, first=False):
    """The first Movie row is a separate control: its alternate left event selects the strip."""
    back = stock.stay + 1
    for key in (0x258, 0x27e):
        require(mapping.get(key) == (callback | 1, 0, destination), f'open/confirm {key:#x}')
    require(mapping.get(0x257) == (stock.cancel | 1, 0, back), 'left changes choice')
    require(mapping.get(0x272, (0, 0, 0))[::2] == (stock.cancel | 1, 1 if first else back),
            'alternate left')
    for key in (0x255, 0x256):
        require(mapping.get(key, (0, 0, 0))[2] == stock.stay, 'cursor movement')
    if destination == back:
        require(mapping.get(0x271, (1, 0, 0))[::2] == (0, stock.stay)
                and mapping.get(0x2d0) == (0, 0, back), 'child cancellation')
        require({key for key, item in mapping.items() if item[0] == callback | 1}
                == {0x258, 0x27e}, 'unexpected choice event')


def check_pages(image, stock):
    def page(index):
        return words(image, stock.pages + 44 * index, 11)

    def label(index):
        start, stop = words(image, stock.labels + index * 4, 2)
        require(start < stop <= 0x40000, 'bad English offsets')
        base = stock.strings - BASE
        return image[base + start:base + stop].decode('utf-16le')

    require(not any(page(0)) and page(1)[0] == 0x10002, 'slot or shared container')
    root, child = page(ROOT), page(CHILD)
    for index, record, callbacks in ((ROOT, root, stock.root_callbacks),
                                     (CHILD, child, stock.child_callbacks)):
        require(record[0] == (index << 16 | 2) and record[1] and record[1] == root[1]
                and record[4] == callbacks, 'page identity')
    require(child[10] - root[10] == stock.child_header - stock.root_header == 0x540,
            'header copy layout')
    parent = words(image, stock.root_header, 6)
    option = words(image, stock.child_header, 6)
    require(parent[0] == 0x1003 and parent[5] == 0x8001d and words(image, parent[1]) == (8,)
            and words(image, parent[2]) == (0x50d,) and label(0x50d) == 'MOVIE SHOOTING MENU',
            'Movie root')
    require(option[0] == 0x1008 and option[5] == 0x20002 and words(image, option[1]) == (2,)
            and words(image, option[2]) == (0x6c6,) and label(0x6c6) == 'Diffraction compensation',
            'two-row child')
    require(words(image, parent[3] + 14 * 28, 7) ==
            (0x6c6, 0xffff, 0xffff, 0, 0x1005, 0xd2, stock.first_id), 'Movie row 14')
    require(words(image, parent[3]) == (0x17c,) and label(0x17c) == 'Reset movie shooting menu',
            'first-row control')
    pairs = words(image, stock.row_map, 28)
    require((stock.first_id << 16 | CHILD) in pairs
            and len({pair >> 16 for pair in pairs}) == 28, 'availability map')
    callbacks = words(image, stock.child_callbacks, 5)
    require(callbacks[0] == stock.initialize | 1 and callbacks[3] == stock.guard | 1,
            'child callbacks')
    for index, count, target in ((0, 57, 0xfe), (14, 55, CHILD)):
        address = words(image, parent[4] + index * 4)[0]
        check_events(events(image, address, count, stock.stay), stock, stock.open_child,
                     target, first=index == 0)
    for index, (name, callback) in enumerate((('On', stock.on), ('Off', stock.off))):
        text_id = 0x6c7 + index
        require(label(text_id) == name and words(image, option[3] + index * 28, 7) ==
                (text_id, 0xffff, 0xffff, 1, 0x1000, 0xffff, stock.first_id + 1 + index),
                f'{name} row')
        address = words(image, option[4] + index * 4)[0]
        check_events(events(image, address, 14, stock.stay), stock, callback, stock.stay + 1)
    return dict(root_ram_header=root[10], child_ram_header=child[10],
                root_rows=parent[3], root_maps=parent[4], child_rows=option[3], child_maps=option[4])


def check_code(image, stock):
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

    def expect(pc, *instructions):
        data = image[pc - BASE:pc - BASE + len(instructions) * 4]
        decoded = decoder.disasm_lite(data, pc)
        for expected in instructions:
            insn = next(decoded, None)
            require(insn is not None, f'missing instruction at {pc:#x}')
            addr, _, op, args = insn
            actual = f'{op} {args}'
            require(actual == expected, f'{addr:#x}: {actual}, expected {expected}')

    def literal(pc, address):
        offset = pc - BASE
        insn = next(decoder.disasm_lite(image[offset:offset+4], pc))
        require(insn[2] in ('ldr', 'ldr.w') and '[pc, #' in insn[3], 'literal load')
        displacement = int(insn[3].split('#')[1].rstrip(']'), 0)
        require(words(image, ((pc + 4) & ~3) + displacement) == (address,), 'literal value')

    expect(stock.lookup, 'cmp r0, #7', 'mov r2, r0', 'mov.w r0, #0')
    literal(stock.lookup + 10, stock.page_table)
    expect(stock.lookup + 12, 'ldr.w r0, [r0, r2, lsl #2]', 'add.w r2, r1, r1, lsl #1',
           'add.w r1, r2, r1, lsl #3', 'add.w r0, r0, r1, lsl #2', 'bx lr')
    expect(stock.show, 'push {r4, lr}', f'bl #{stock.navigate:#x}', 'cmp r0, #0')
    expect(stock.navigate + 10, f'bl #{stock.active:#x}')
    expect(stock.replace + 10, f'bl #{stock.lookup:#x}')
    expect(stock.rebuild + 8, 'mov r5, r0', 'str r0, [r4, #0x24]')
    expect(stock.input + 6, f'bl #{stock.active:#x}', 'mov r6, r0', f'movw r5, #{stock.stay:#x}')
    expect(stock.dispatch, 'blx r7')
    expect(stock.cancel, 'bx lr', 'bx lr')
    literal(stock.text + 4, stock.text_table)
    expect(stock.text + 6, 'add.w r6, r1, r1, lsl #1', 'movs r1, #0x33',
           'mov r4, r2', 'add.w r5, r7, r6, lsl #2')
    expect(stock.text + 26, 'ldr r0, [r5, #4]', 'movs r2, #0x32', 'mov r1, r8')
    expect(stock.mode + 2, 'ldrb r0, [r0]', 'bx lr')
    expect(stock.cursor + 4, f'bl #{stock.row_index:#x}')
    expect(stock.cursor + 22, 'strh r0, [r5, #0x18]', 'subs r1, r4, r0', 'strh r1, [r5, #0x16]')
    expect(stock.mark + 10, f'bl #{stock.row_index:#x}')
    expect(stock.exists + 14, 'add.w r1, r3, r1, lsl #5', 'ldr.w r1, [r1, r2, lsl #2]')
    expect(stock.widget + 18, 'add.w r5, r2, r1, lsl #5', 'ldr.w r0, [r5, r4, lsl #2]')
    expect(stock.setter + 4, 'ldr r2, [r0, #0xc]', f'b #{stock.setter-4:#x}')

    availability = words(image, stock.root_callbacks + 12)[0] - 1
    literal(availability, stock.row_map)
    expect(availability + 2, 'movs r2, #0x1c', f'b.w #{stock.availability:#x}')
    expect(stock.availability + 24, 'movs r0, #2', f'bl #{stock.lookup:#x}')
    # A nonzero predicate disables the stock option, not the independent extension.
    guard = stock.guard
    expect(guard + 2, 'movs r4, #1', 'mov r1, r0', 'movs r0, #0x6f',
           f'bl #{stock.gate:#x}', f'cbz r0, #{guard+16:#x}', 'movs r4, #0', 'mov r0, r4')
    literal(stock.gate + 18, stock.gate_table)
    literal(stock.gate + 28, stock.gate_functions)
    predicates, count = words(image, stock.gate_table + 8 * 0x6f, 2)
    require(count == 1 and image[predicates - BASE] == 0x4e
            and words(image, stock.gate_functions + 4 * 0x4e) == (stock.gate_test | 1,),
            'guard predicate')
    test = stock.gate_test
    expect(test + 4, 'movw r0, #0x12c9', f'bl #{stock.read:#x}', 'cmp r0, #1',
           f'bne #{test+42:#x}')
    expect(test + 20, f'cbz r0, #{test+42:#x}')
    expect(test + 26, f'cbz r0, #{test+42:#x}', 'movw r0, #0x168c',
           f'bl #{stock.read:#x}', 'cmp r0, #1', f'bne #{test+42:#x}', 'movs r4, #1', 'mov r0, r4')
    init = stock.initialize
    expect(init + 4, f'movw r0, #{PROPERTY:#x}', f'bl #{stock.read:#x}', f'cbz r0, #{init+20:#x}',
           f'movw r4, #{stock.first_id+1:#x}', f'b #{init+24:#x}', f'movw r4, #{stock.first_id+2:#x}',
           f'bl #{stock.mode:#x}', 'cmp r0, #1', f'beq #{init+40:#x}', 'mov r1, r4',
           'mov r0, r5', f'bl #{stock.cursor:#x}', 'mov r1, r4', 'mov r0, r5',
           'pop.w {r4, r5, r6, lr}', 'movs r2, #1', f'b.w #{stock.mark:#x}')
    for pc, value in ((stock.on, 1), (stock.off, 0)):
        expect(pc, f'movs r1, #{value}', f'movw r0, #{PROPERTY:#x}', f'b.w #{stock.write:#x}')
    refresh = stock.refresh
    expect(refresh, f'movw r1, #{stock.first_id:#x}', 'mov r0, r5', f'bl #{stock.row_index:#x}',
           'mov r4, r0', 'adds r0, r0, #1', f'beq #{refresh+48:#x}',
           f'movw r0, #{PROPERTY:#x}', f'bl #{stock.read:#x}', f'cbz r0, #{refresh+30:#x}',
           'movs r6, #0xd2', f'b #{refresh+32:#x}', 'movs r6, #0xd1',
           'ldr r0, [r5, #0x24]', 'uxth r1, r4', 'movs r2, #0', f'bl #{stock.widget:#x}',
           'mov r1, r6', f'bl #{stock.setter:#x}')


def verify(image, build):
    stock = STOCK[build]
    require(sha256(image).hexdigest() == stock.digest, 'unknown module')
    pages = check_pages(image, stock)
    check_code(image, stock)
    return dict(build=build, base=BASE, scope='static', stock=stock._asdict(),
                pages=pages, return_target=stock.stay + 1, property_id=PROPERTY)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=STOCK)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.master.read_bytes(), args.build), indent=2))


if __name__ == '__main__':
    main()
