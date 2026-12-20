"""Replay the original ordinary RGB copy for controlled serialized +0x52 bytes.

Start at the native producer with serialized +0x08=Off. Stop after the RGB
flags, before other tables. Call the original RGB chooser separately on the
producer output to confirm destination mapping, not native request binding.
No preset conversion, movie generation, or active hardware bank is inferred.
"""
import argparse
import json
from pathlib import Path

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R5, UC_ARM_REG_R7

from analyze_frame_producer import BASE, BUILDS, CTX, JOB, RAM, Trace, load_master
from check_tone_bank_pixels import MIPU, ORDINARY, RGB, SITES, digest


PRODUCER = {'C1.70': 0x1036235e, 'C1.62': 0x10361886}
OUTPUT = RAM + 0xa000
OUTPUT_OFFSETS = (0x798, 0x934, 0xad0, 0xc6c, 0xe08, 0xfa4)
FLAGS = 0x39e9
SAMPLES = 205
PAYLOAD = SAMPLES * 2
WINDOW = PAYLOAD + 2
OUTPUT_POISON = b'\xa5' * 0x4000
MIPU_POISON = b'\xa5' * 0x6000
CASES = (('0', 0), ('1', 1), ('2', 2), ('3', 3), ('4', 4), ('5', 5),
         ('6', 6), ('fe', 254), ('ff', 255), ('adjacent', 0))


def expected_bank1_index(value):
    return min((value + 1) & 0xff, 6)


def replay_case(trace, image, build, value, *, adjacent=False):
    cpu = trace.cpu
    producer = PRODUCER[build]
    chooser, store_pc, rom, *_ = SITES[build]
    trace.put(CTX + 0x18, 'I', OUTPUT)
    trace.put(CTX + 0x28, 'I', JOB)
    trace.put(JOB + 8, 'B', 0)  # ordinary branch, not the HDMI N-Log reference
    trace.put(JOB + 0x51, '3B', 0x5a if adjacent else 0, value, 0xa5 if adjacent else 0)
    cpu.mem_write(OUTPUT, OUTPUT_POISON)
    cpu.mem_write(MIPU, MIPU_POISON)
    addresses, stores = [], []

    def first_source(cpu, pc, width, unused):
        if cpu.reg_read(UC_ARM_REG_R5) == 0:
            addresses.append(cpu.reg_read(UC_ARM_REG_R7))

    def observe(cpu, access, addr, size, value, unused):
        stores.append((cpu.reg_read(UC_ARM_REG_PC), addr, size))

    hooks = [cpu.hook_add(UC_HOOK_CODE, first_source, begin=producer + off, end=producer + off)
             for off in (0x1a4, 0x20a)]
    hooks.append(cpu.hook_add(UC_HOOK_MEM_WRITE, observe, begin=OUTPUT, end=OUTPUT + len(OUTPUT_POISON) - 1))
    try:
        trace.run(producer, CTX, stop=producer + 0x254)
    finally:
        for hook in hooks:
            cpu.hook_del(hook)
    index = expected_bank1_index(value)
    assert addresses == [rom, rom + index * PAYLOAD], (build, value, addresses)
    expected = bytearray(OUTPUT_POISON)
    windows = []
    for i, offset in enumerate(OUTPUT_OFFSETS):
        address = addresses[i % 2]
        window = image[address - BASE:address - BASE + PAYLOAD] + bytes(2)
        windows.append(window)
        expected[offset:offset + WINDOW] = window
    expected[FLAGS:FLAGS + 6] = b'\x01' * 6
    assert cpu.mem_read(OUTPUT, len(expected)) == expected
    assert sorted((addr, n) for _, addr, n in stores) == sorted(
        [(OUTPUT + off + k, 4) for off in OUTPUT_OFFSETS for k in range(0, WINDOW, 4)] +
        [(OUTPUT + FLAGS + i, 1) for i in range(6)])

    stores.clear()
    hook = cpu.hook_add(UC_HOOK_MEM_WRITE, observe, begin=MIPU, end=MIPU + 0x5fff)
    try:
        for i, offset in enumerate(OUTPUT_OFFSETS):
            channel, bank = divmod(i, 2)
            trace.run(chooser, CTX, bank, channel, OUTPUT + offset)
    finally:
        cpu.hook_del(hook)
    assert stores == [(store_pc, MIPU + off + k, 4) for off in RGB for k in range(0, WINDOW, 4)]
    expected_mmio = bytearray(MIPU_POISON)
    for off, window in zip(RGB, windows):
        expected_mmio[off:off + WINDOW] = window
    assert cpu.mem_read(MIPU, len(expected_mmio)) == expected_mmio
    return windows[0], windows[1], addresses


def check_controls(rows):
    assert {row['bank0_sha256'] for row in rows.values()} == {ORDINARY}
    assert rows['0'] == rows['adjacent'], 'adjacent bytes must not matter'
    assert rows['1']['bank1_sha256'] != ORDINARY, 'index 2 must change bank 1'
    for name in ('0', '5', '6', 'ff'):
        assert rows[name]['bank1_sha256'] == ORDINARY, name
    assert rows['5']['source_addresses'] == rows['6']['source_addresses'], 'saturation'
    first, second = rows['ff']['source_addresses']
    assert first == second, 'uint8 wrap'


def ordinary_registers(image, build, base, index):
    """Overlay only the native RGB upload windows, not the poisoned register file."""
    assert digest(image) == BUILDS[build][0] and len(base) == len(MIPU_POISON)
    trace = Trace(image, BUILDS[build][1])
    trace.cpu.mem_map(MIPU, 0x6000)
    replay_case(trace, image, build, index)
    result = bytearray(base)
    for off in RGB:
        result[off:off+WINDOW] = trace.cpu.mem_read(MIPU + off, WINDOW)
    return bytes(result)


def run_build(build, master):
    image = load_master(master, build)
    trace = Trace(image, BUILDS[build][1])
    trace.cpu.mem_map(MIPU, 0x6000)
    rows = {}
    for name, value in CASES:
        bank0, bank1, addresses = replay_case(trace, image, build, value, adjacent=name == 'adjacent')
        if name == '0':
            ordinary = bank1
        rows[name] = dict(input=value, bank1_index=expected_bank1_index(value),
                          source_addresses=[hex(a) for a in addresses],
                          bank0_sha256=digest(bank0), bank1_sha256=digest(bank1),
                          bank1_changed_bytes_vs_input_0=sum(a != b for a, b in zip(ordinary, bank1)),
                          bank1_changed_samples_vs_input_0=sum(ordinary[i:i+2] != bank1[i:i+2]
                                                              for i in range(0, PAYLOAD, 2)))
    check_controls(rows)
    producer = PRODUCER[build]
    chooser, store, rom, *_ = SITES[build]
    return dict(status='PASS', master_sha256=BUILDS[build][0], load_base=hex(BASE), cases=rows,
                producer=hex(producer), index_read=hex(producer + 0x1f0), rgb_stop=hex(producer + 0x254),
                rom=hex(rom), upload_chooser=hex(chooser), upload_store=hex(store),
                rgb_windows=[hex(MIPU + off) for off in RGB], stores_per_case=6 * (WINDOW // 4))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    args = parser.parse_args()
    if not __debug__ or not (args.master_170 or args.master_162):
        parser.error('supply at least one pinned EG master and do not use -O')
    report = {build: run_build(build, path)
              for build, path in (('C1.70', args.master_170), ('C1.62', args.master_162)) if path}
    if len(report) == 2:
        for name, _ in CASES:
            latest = report['C1.70']['cases'][name]
            earlier = report['C1.62']['cases'][name]
            assert all(latest[key] == earlier[key] for key in latest if key != 'source_addresses'), name
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
