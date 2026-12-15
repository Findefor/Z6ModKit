"""Measure the live IIP consumer's origin using a synthetic W8 coordinate target."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from unicorn import UC_HOOK_MEM_READ

from analyze_frame_producer import BASE, BUILDS, OBJ, load_master
from avc_producer_config import descriptor, prepare_fhd_pool
from avc_producer_stream import GAP, SOURCE, Producer, transfers
from movie_chroma_stock import SITES as ORIGIN
from movie_iip_model import IIP, PIN
from trace_card_avc import ENCODER
from trace_card_wait import CALLER
from trace_iip_completion import completion_fixture
from trace_mipu_wait import LR, PC, R0, R1, R2, R5, R7, VIDEO, code_hooks, registers, return_from_service

PITCH, STORED_WIDTH, STORED_ROWS = 2016, 2012, 1130
WIDTH, ROWS = 1920, 1080
STOCK_CROP = (4, 4)
TILE = 0x30004fe0  # prepare_caller's fixture, not a sensor or pool address


def coordinate_plane(rows, vertical_divisor, x, y):
    """Even bytes mark columns/pairs; odd bytes mark rows on their own grid."""
    plane = np.full((rows, PITCH), 0xf1, dtype=np.uint8)
    plane[:, :STORED_WIDTH:2] = 20 + (np.arange(0, STORED_WIDTH, 2) + x) // vertical_divisor % 211
    plane[:, 1:STORED_WIDTH:2] = 20 + (np.arange(rows)[:, None] + y // vertical_divisor) % 211
    return plane


def expected_view(plane, rows, x, y):
    return plane[y:y + rows, x:x + WIDTH].tobytes()


def origin_arithmetic(trace, build, crop):
    """Independent stock descriptor helpers; not calls on this IIP path."""
    helper = ORIGIN[build]
    offsets = []
    for pc, base in ((helper.y_origin, SOURCE), (helper.c_origin, SOURCE + GAP)):
        trace.run(pc, OBJ + 0x18)
        offsets.append(trace.cpu.reg_read(R0) - base)
    x, y = crop
    assert offsets == [x + PITCH * y, x + PITCH * (y // 2)]
    return dict(pcs=[helper.y_origin, helper.c_origin], byte_deltas=offsets,
                addresses=[SOURCE + offsets[0], SOURCE + GAP + offsets[1]])


def run_crop(data, build, crop, *, target_origin=(0, 0)):
    constructor = VIDEO[build].input_surface
    stores, copies, direct_reads = [], [], []
    stock_target = tuple(coordinate_plane(STORED_ROWS // v, v, 0, 0) for v in (1, 2))

    def origin_store(cpu, pc, width, unused):
        value, table = registers(cpu, R5, R7)
        stores.append((pc, table, value))

    def prepare(trace, version):
        with code_hooks(trace, dict.fromkeys((constructor + 0x268, constructor + 0x26c), origin_store)):
            card = prepare_fhd_pool(trace, version)
        assert trace.unpack(stores[0][1], '2H') == STOCK_CROP
        assert [row[2] for row in stores] == list(STOCK_CROP)
        if crop != STOCK_CROP:
            trace.put(OBJ + 0x26, '2H', *crop)
        assert descriptor(trace, OBJ) == {**card['source_descriptor'], 'crop': crop}
        return card

    with completion_fixture(data, build, prepare_card=prepare) as (t, flags, card, *_):
        arithmetic = origin_arithmetic(t, build, crop)
        service = SimpleNamespace(trace=t, flags=flags, card=card)
        # No AVC codec call or sample; its register array only gates row reuse.
        p = Producer(service, build, SimpleNamespace(inputs=[0] * 64), 'good')
        copy_pc = t.s.copy
        destination = CALLER[build].input_job + 0x18
        copy_targets = [destination + 0x68 * i for i in range(4)]

        def observe_copy(cpu, pc, width, unused):
            dst, src, count, ret = registers(cpu, R0, R1, R2, LR)
            if src == OBJ:
                copies.append(((ret & ~1) - 4, dst, count))

        def observe_crop_read(cpu, access, addr, width, value, unused):
            if any(addr < target + 0x2a and target + 0x26 < addr + width for target in copy_targets):
                direct_reads.append((cpu.reg_read(PC), addr, width))

        hooks = [t.cpu.hook_add(UC_HOOK_MEM_READ, observe_crop_read, begin=a + 0x20, end=a + 0x29)
                 for a in copy_targets]
        locks = dict.fromkeys(ENCODER[build].ring_locks, return_from_service)
        with p.attached(), code_hooks(t, {**locks, copy_pc: observe_copy}):
            for n in range(1, 5):
                p.acquire(n)
            p.batch()
            p.start()
            for v, address in ((1, SOURCE), (2, SOURCE + GAP)):
                target = coordinate_plane(STORED_ROWS // v, v, *target_origin)
                t.cpu.mem_write(address, target.tobytes())
            pair = p.frames[0][4]
            sizes = (WIDTH * ROWS, WIDTH * ROWS // 2)
            p.dev.targets = list(zip(pair, sizes))
            p.irq(p.dev.status())
            p.tick()
            assert [c[1:] for c in copies] == [(a, 0x68) for a in copy_targets]
            assert all(t.unpack(a + 0x26, '2H') == crop for a in copy_targets)
            assert not direct_reads
            for hook in hooks:
                t.cpu.hook_del(hook)
            window = p.ports[0]
            assert window['channel'] == 8 and window['offsets'] == [0, 0]
            assert window['pitches'] == [PITCH, PITCH] and window['planes'] == [0, GAP]
            assert window['extent'] == [STORED_WIDTH, STORED_ROWS]
            assert p.dev.read(IIP + 0x2220) == SOURCE
            assert p.events[-1]['path'] == 'w1<35<48<2d<(10000000)w8' and p.events[-1]['result'] == 0
            lists, bus = [], []
            for op, address, size in p.dev.io:
                if op == 'read' and not SOURCE <= address < SOURCE + 0x800000:
                    lists.append((address, bytes(t.cpu.mem_read(address, size))))
                else:
                    bus.append((op, address, size))
            assert bus == list(transfers(pair))
            grid_list = p.dev.read(IIP + 0x910)
            assert t.unpack(grid_list, 'I') == (0x01220000,)
            assert (grid_list, bytes(t.cpu.mem_read(grid_list, 4))) in lists
            dims, pointer = t.unpack(grid_list + 4 + 0x50, '2I')
            assert (dims, pointer) == (0x10001, TILE)
            assert not any(addr <= pointer < addr + len(buf) for addr, buf in lists)
            grid = dict(list_address=grid_list, dimensions=[1, 1], tile_pointer=pointer,
                        model_fetches_tile=False)
            pixels = [bytes(t.cpu.mem_read(a, size)) for a, size in zip(pair, sizes)]
    # Compare complete planes independently with both the actual model origin and
    # a competing translation. x is in luma pixels/bytes; C y is half-height.
    candidates = ((0, 0), (4, 0), (0, 4), (4, 4))
    matches = [
        [point for point in candidates if payload == expected_view(plane, ROWS // v, point[0], point[1] // v)]
        for v, plane, payload in zip((1, 2), stock_target, pixels)
    ]
    assert matches == [[target_origin], [target_origin]], matches
    sample = [[payload[y * WIDTH + x:y * WIDTH + x + 2].hex()
               for x, y in ((0, 0), (6, 7), (WIDTH - 2, ROWS // v - 1))]
              for v, payload in zip((1, 2), pixels)]
    result = dict(descriptor_crop=crop, native_helper=arithmetic, target_origin=target_origin,
                  matched_y_c_origins=[axis[0] for axis in matches], markers_y_c=sample,
                  y_c_sha256=[sha256(payload).hexdigest() for payload in pixels])
    registers_written = {name: [(pc, IIP + off, value) for pc, off, value in p.mmio if off == register]
                         for name, register in (('x', 0x608), ('y', 0x60c),
                                                ('w8_row_base', 0x2220), ('unit_2d_list', 0x910))}
    native = dict(constructor_pc=constructor, constructor_file_offset=constructor - BASE,
                  crop_store_pcs=[row[0] for row in stores], origin_table=stores[0][1],
                  copy_pc=copy_pc, descriptor_copies=copies,
                  copied_crop_reads=direct_reads, window=window, writes=registers_written,
                  grid=grid, path=p.events[-1]['path'], mmio_writes=len(p.mmio),
                  command_reads=len(lists), first_y_c_reads=[SOURCE, SOURCE + GAP],
                  y_c_read_rows=[ROWS, ROWS // 2])
    return result, native, p.mmio, lists, bus


def inspect_crop(data, build):
    """Check stock and counterfactual W8 fields; return a JSON-serializable audit."""
    digest = sha256(data).hexdigest()
    if digest != BUILDS[build][0]:
        raise ValueError(f'{build}: unsupported master image')
    stock, native, *activity = run_crop(data, build, STOCK_CROP)
    controls = {}
    for case, crop, origin in (
            ('zero_x', (0, 4), (0, 0)), ('zero_y', (4, 0), (0, 0)),
            ('zero_xy', (0, 0), (0, 0)), ('shifted_target', STOCK_CROP, STOCK_CROP)):
        result, program, *observed = run_crop(data, build, crop, target_origin=origin)
        assert observed == activity and program == native, case
        assert (result['y_c_sha256'] != stock['y_c_sha256']) == (case == 'shifted_target')
        controls[case] = result
    assert stock['native_helper']['byte_deltas'] == [0x1f84, 0x0fc4]
    return dict(status='PASS', build=build, load_base=BASE, sha256=digest, model_pin=PIN,
                native=native, stock=stock, controls=controls,
                limit='Synthetic W8, frame+94 and legacy state[0] substitutions, task/tile fixtures. '
                      'No MIPU producer or physical IIP grid replay.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('Assertions must be enabled')
    print(json.dumps(inspect_crop(load_master(args.master, args.build), args.build), indent=2))


if __name__ == '__main__':
    main()
