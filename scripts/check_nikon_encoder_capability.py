"""Offline stock EG lower OPEN through the first AVC driver wait. No coded output."""
import argparse
from hashlib import sha256
from pathlib import Path
from struct import pack

from unicorn import UC_HOOK_MEM_WRITE

from analyze_frame_input import AVC_MMIO, HANDLES, NATIVE_ENCODER, prepare_native_encoder
from analyze_frame_producer import BUILDS
from trace_avc_service import prepare_service
from trace_card_avc import prepare_encoder
from trace_iip_completion import completion_fixture
from trace_mipu_wait import PC, R0, R1, R2, R3, RAM, code_hooks, ensure_page, registers, word

# PC of the row copy, ROM base, config constructor and register writer.
SITES = {
    'C1.70': (0x10523e22, 0x1091d594, 0x104be39a, 0x104be748),
    'C1.62': (0x105204c6, 0x1091aa14, 0x104ba8de, 0x104bac8c),
}
ARGUMENT = RAM + 0xa7000
FORMAT = {0xe30: 100, 0xe48: 0x400, 0xe68: 0x3701, 0xe6c: 0x101}


def check_writes(stores, expected):
    """Require one store per field, without collapsing transient or repeated writes."""
    for offset, value in expected.items():
        seen = [v for k, v in stores if k == offset]
        if seen != [value]:
            raise ValueError(f'{offset:#x}: expected {value:#x}, observed {seen}')


def check_controls(base, tag, wide, width):
    check_writes(base, {**FORMAT, 0x480: 0x40000000 | width})
    if tag != base:
        raise ValueError('descriptor tag changed the ordered stores')
    if wide != [(k, 0x40000000 | (2 * width) if k == 0x480 else v) for k, v in base]:
        raise ValueError('double pitch did not change exactly +480')


def replay(data, build, mode, *, tag=2, scale=1):
    native = NATIVE_ENCODER[build]
    copy, table, constructor, writer = SITES[build]
    with completion_fixture(data, build, event_capacity=24) as (t, flags, *_):
        ring = prepare_encoder(t, build, create_flags=False)
        ctx = prepare_native_encoder(t, build)['encoder_context']
        ensure_page(t, 0x93000000)
        t.run(native.buffers, 4, 0x93000000, 0x1000)
        service = prepare_service(t, flags, build, ring)
        rows, calls, descriptors, stores = [], [], [], []

        def observe(cpu, pc, width, unused):
            a, b, c, d = registers(cpu, R0, R1, R2, R3)
            if pc == copy:
                assert c == 32 and (b - table) % 32 == 0
                rows.append(((b - table) // 32, t.unpack(b, 'HHIIIHHIII')))
            elif pc == native.builder:
                assert c == 3
                descriptors.extend(t.unpack(d + i * 12, '3I') for i in range(c))
            else:
                calls.append((pc, a))

        def store(cpu, access, addr, width, value, unused):
            assert width == 4 and cpu.reg_read(PC) == native.register_store
            stores.append((addr - AVC_MMIO, value))

        with code_hooks(t, dict.fromkeys((copy, constructor), observe)):
            service.open_session(native, mode)
        (index, row), = rows
        w, h, rate, ticks, _, order, group, peak, mean, split = row
        family, key, quality = mode
        assert (w, h) == ((3840, 2160), (1920, 1080), (1280, 720))[family]
        fps = (0, 1, 2, 3, 4, 5, 6, 5, 6, 5)[key]
        assert (rate, ticks) == ((60000, 1001), (50000, 1000), (30000, 1001), (25000, 1000),
                                 (24000, 1001), (120000, 1001), (100000, 1000))[fps]
        assert t.unpack(ctx + 0xc, 'BBHH') == (family, fps, order, group)
        assert split == int(family == 0 and key < 2)
        assert order == (3 if family == 2 or family == 1 and key < 5 else 1)
        cfg = word(t, HANDLES + 0x2c)
        gop = 1 if split else group
        assert t.unpack(cfg + 8, 'B') == (order - 1,)
        assert t.unpack(cfg + 0x70, 'IIBB') == (0, 1, 0, 0)
        rates = (mean >> (10 + split), peak >> (10 + split))
        assert t.unpack(cfg + 0x18, 'II') == rates

        pitch = w * scale
        planes = [(0x50000000 + i * 0x2000000, 0x51000000 + i * 0x2000000) for i in range(6)]
        ensure_page(t, ARGUMENT)
        hook = t.cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=AVC_MMIO, end=AVC_MMIO + 0xfff)
        try:
            with code_hooks(t, dict.fromkeys((native.builder, writer), observe)):
                for n, pair in enumerate(planes, 1):
                    packet = pack('<8H3I', tag, pitch, pitch, pitch, (h + 31) & ~31, w, h, 0, 0, *pair)
                    t.cpu.mem_write(ARGUMENT + 16, packet)
                    t.put(ARGUMENT, '3I', ARGUMENT + 16, 1, 0)
                    t.run(t.s.submit, ARGUMENT)
                    turn = service.turn(dict(ordinal=n, crop=0, planes=pair,
                                             packet_hex=(packet + bytes(4)).hex()))
                    assert bool(turn['driver_wait']) == bool(stores) == (n == 6)
        finally:
            t.cpu.hook_del(hook)
        assert calls == [(constructor, gop), (writer, cfg)]
        ordered = [planes[i] for i in ((2, 0, 1, 5, 3, 4) if order == 3 else range(6))]
        assert descriptors == [(pitch * h * 3 // 2, y, c) for y, c in ordered]
        assert [v for k, v in stores if k == 0x43c] == [v for pair in ordered for v in pair]
        level = 61 if split else 51 if family == 0 or key >= 5 else (
            (50, 42)[quality] if family == 1 and key < 2 else 41)
        timing = split or fps == 5
        expected = {**FORMAT, 0xe00: 0x8000 | w, 0xe04: h, 0x480: 0x40000000 | pitch,
                    0xe0c: (rate // (2 if split else 1)) // ticks, 0xe34: level,
                    0xe10: (order - 1) << 12 | gop, 0xe14: gop,
                    0xe38: 0x8000 if h == 1080 else 0, 0xe44: 4 if h == 1080 else 0,
                    0xe74: 7 if timing else 3}
        for offset, value in zip((0xa80, 0xa88, 0xe78, 0xe80),
                                 (*rates, ticks if timing else 0, 2 * rate if timing else 0)):
            expected[offset], expected[offset + 4] = value & 0xffff, value >> 16
        check_writes(stores, expected)
        return index, row, stores


def run(path, build):
    if not __debug__:
        raise RuntimeError("run without -O: assertions are evidence checks")
    data = path.read_bytes()
    if sha256(data).hexdigest() != BUILDS[build][0]:
        raise ValueError('expected the exact extracted EG master for ' + build)
    seen = []
    for family, count in enumerate((5, 10, 2)):
        for key in range(count):
            for quality in (0, 1):
                mode = family, key, quality
                index, row, stores = replay(data, build, mode)
                seen.append(index)
                regs = dict(stores)
                print(index, mode, row[:4], row[7:9], 'level', regs[0xe34],
                      'E0C', regs[0xe0c], 'E10', hex(regs[0xe10]), 'stores', len(stores))
                if key == 2 and quality == 0:
                    check_controls(stores, replay(data, build, mode, tag=1)[2],
                                   replay(data, build, mode, scale=2)[2], row[0])
    assert seen == [*range(24), *range(28, 34), *range(24, 28)]
    print(build, 'PASS: 34 rows, four contrasts. First wait only; no codec response.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    run(args.master, args.build)
